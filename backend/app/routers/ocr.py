from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, Response
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel
from datetime import datetime

from app.auth_dependencies import DB, require_roles
from app.models import AuditLog, Medication, PrescriptionDocument, PrescriptionExtraction, Resident, User, PrescriptionReview, PrescriptionReviewOrder, ResidentAllergy
from app.services import ocr
from app.services.ocr_review import draft_fields, identity_warnings
from app.prescription_schemas import PrescriptionCreate
from app.review_schemas import ApprovalRequest, RejectionRequest, ReviewView
from app.routers.prescriptions import stage_prescription

router = APIRouter(prefix='/api/prescription-documents', tags=['Prescription OCR'])
Doctor = Annotated[User, Depends(require_roles('doctor'))]


class DocumentSummary(BaseModel):
    id: int
    resident_id: int
    resident_name: str
    uploaded_by: int
    created_at: datetime
    status: str


class DocumentDetail(DocumentSummary):
    raw_text: str
    lines: list[dict]
    candidates: list[dict]
    engine_name: str
    review: ReviewView | None = None
    draft_fields: dict[str, str]
    identity_warnings: list[str]


def summary(doc, extraction, resident, review=None):
    return dict(id=doc.id, resident_id=doc.resident_id, resident_name=resident.full_name,
        uploaded_by=doc.uploaded_by, created_at=doc.created_at, status=review.decision if review else extraction.status)


def review_view(db, review):
    if review is None:
        return None
    ids = db.scalars(select(PrescriptionReviewOrder.prescription_id).where(
        PrescriptionReviewOrder.review_id == review.id).order_by(PrescriptionReviewOrder.prescription_id)).all()
    return ReviewView(decision=review.decision, reviewed_by=review.reviewed_by,
                      reviewed_at=review.reviewed_at, notes=review.notes, prescription_ids=list(ids))


def detail(db, doc, extraction, resident):
    review = db.scalar(select(PrescriptionReview).where(PrescriptionReview.document_id == doc.id))
    return summary(doc, extraction, resident, review) | dict(raw_text=extraction.raw_text,
        lines=extraction.lines, candidates=extraction.candidates, engine_name=extraction.engine_name,
        review=review_view(db, review), draft_fields=draft_fields(extraction.raw_text),
        identity_warnings=identity_warnings(extraction.raw_text, resident))


def get_document(db, document_id):
    result = db.execute(select(PrescriptionDocument, PrescriptionExtraction, Resident)
        .join(PrescriptionExtraction, PrescriptionExtraction.document_id == PrescriptionDocument.id)
        .join(Resident, Resident.id == PrescriptionDocument.resident_id)
        .where(PrescriptionDocument.id == document_id)).first()
    if result is None:
        raise HTTPException(404, 'Prescription document not found')
    return result


@router.post('', response_model=DocumentDetail, status_code=201)
def upload(db: DB, doctor: Doctor, resident_id: Annotated[int, Form(gt=0)], file: Annotated[UploadFile, File()]):
    resident = db.get(Resident, resident_id)
    if resident is None:
        raise HTTPException(404, 'Resident not found')
    if not resident.is_active:
        raise HTTPException(409, 'Resident is inactive')
    if not ocr.OCR_SLOTS.acquire(blocking=False):
        raise HTTPException(429, 'OCR engine busy; try again shortly')
    try:
        data = file.file.read(ocr.MAX_BYTES + 1)
        if len(data) > ocr.MAX_BYTES:
            raise HTTPException(413, 'Maximum image size is 8 MiB')
        clean, processed = ocr.prepare_image(data)
        lines = ocr.recognize(processed)
        # Limit per-request work for the academic catalogue.
        medications = db.scalars(select(Medication).where(Medication.is_active == True).order_by(Medication.id).limit(1001)).all()
        if len(medications) > 1000:
            raise HTTPException(409, 'OCR matching supports up to 1000 active catalogue entries')
        candidates = ocr.match_catalogue(lines, medications)
        doc = PrescriptionDocument(resident_id=resident_id, uploaded_by=doctor.id, image_png=clean)
        db.add(doc)
        db.flush()
        extraction = PrescriptionExtraction(document_id=doc.id, status='unverified' if lines else 'no_text',
            raw_text='\n'.join(line['text'] for line in lines), lines=lines, candidates=candidates, engine_name='tesseract-eng')
        db.add(extraction)
        db.add(AuditLog(actor_id=doctor.id, action='prescription_ocr_uploaded', entity_type='prescription_document', entity_id=doc.id))
        db.commit()
        return detail(db, doc, extraction, resident)
    except ocr.InvalidImage as exc:
        raise HTTPException(422, str(exc)) from exc
    except ocr.OCRUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    finally:
        ocr.OCR_SLOTS.release()


@router.get('', response_model=list[DocumentSummary])
def list_documents(db: DB, doctor: Doctor, resident_id: int | None = None,
                   offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    query = select(PrescriptionDocument.id, PrescriptionDocument.resident_id, Resident.full_name.label('resident_name'),
        PrescriptionDocument.uploaded_by, PrescriptionDocument.created_at, func.coalesce(PrescriptionReview.decision, PrescriptionExtraction.status).label("status")).join(
        PrescriptionExtraction, PrescriptionExtraction.document_id == PrescriptionDocument.id).join(
        Resident, Resident.id == PrescriptionDocument.resident_id).outerjoin(
        PrescriptionReview, PrescriptionReview.document_id == PrescriptionDocument.id)
    if resident_id is not None:
        query = query.where(PrescriptionDocument.resident_id == resident_id)
    return [dict(row._mapping) for row in db.execute(query.order_by(PrescriptionDocument.id.desc()).offset(offset).limit(limit))]


@router.get('/{document_id}', response_model=DocumentDetail)
def document_detail(document_id: int, db: DB, doctor: Doctor):
    return detail(db, *get_document(db, document_id))


@router.get('/{document_id}/image')
def document_image(document_id: int, db: DB, doctor: Doctor):
    doc, _, _ = get_document(db, document_id)
    return Response(doc.image_png, media_type='image/png', headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})



def lock_pending_document(db, document_id):
    # Lock the document first: concurrent reviewers serialize here in PostgreSQL.
    doc = db.scalar(select(PrescriptionDocument).where(PrescriptionDocument.id == document_id).with_for_update())
    if doc is None:
        raise HTTPException(404, 'Prescription document not found')
    if db.scalar(select(PrescriptionReview.id).where(PrescriptionReview.document_id == document_id)) is not None:
        raise HTTPException(409, 'Document has already been reviewed')
    return doc


@router.post('/{document_id}/approve', response_model=DocumentDetail)
def approve_document(document_id: int, data: ApprovalRequest, db: DB, doctor: Doctor):
    try:
        doc = lock_pending_document(db, document_id)
        extraction = db.scalar(select(PrescriptionExtraction).where(PrescriptionExtraction.document_id == doc.id))
        if extraction is None or extraction.status != 'unverified':
            raise HTTPException(409, 'No recognized text; reject and upload a clearer image or use manual prescribing')
        resident = db.scalar(select(Resident).where(Resident.id == doc.resident_id).with_for_update())
        if resident is None or not resident.is_active:
            raise HTTPException(409, 'Resident must be active')
        if identity_warnings(extraction.raw_text, resident):
            raise HTTPException(409, "Recognized resident identity conflicts with selected resident. Reject and re-upload correctly, or use verified manual prescribing if OCR is wrong.")
        current_ids = set(db.scalars(select(ResidentAllergy.id).where(ResidentAllergy.resident_id == resident.id)).all())
        if current_ids != set(data.allergy_ids):
            raise HTTPException(409, 'Allergy records changed; reopen the document and review again')
        review = PrescriptionReview(document_id=doc.id, reviewed_by=doctor.id, decision='approved', notes=data.notes)
        db.add(review)
        db.flush()
        # Consistent medication lock ordering avoids deadlocks across multi-order approvals.
        for order in sorted(data.orders, key=lambda item: item.medication_id):
            # Reuse the validated model without parsing time objects a second time.
            payload = order.model_dump(mode='json')
            payload['times'] = [t.strftime('%H:%M') for t in order.times]
            prescription = stage_prescription(PrescriptionCreate(resident_id=doc.resident_id, **payload), db, doctor)
            db.add(PrescriptionReviewOrder(review_id=review.id, prescription_id=prescription.id))
        db.add(AuditLog(actor_id=doctor.id, action='prescription_document_approved', entity_type='prescription_document',
                        entity_id=doc.id, details=f'{len(data.orders)} verified orders; resident, image and allergies confirmed'))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Review could not be saved; no orders were created')
    except HTTPException:
        db.rollback()
        raise
    return detail(db, *get_document(db, document_id))


@router.post('/{document_id}/reject', response_model=DocumentDetail)
def reject_document(document_id: int, data: RejectionRequest, db: DB, doctor: Doctor):
    try:
        doc = lock_pending_document(db, document_id)
        db.add(PrescriptionReview(document_id=doc.id, reviewed_by=doctor.id, decision='rejected', notes=data.reason))
        db.add(AuditLog(actor_id=doctor.id, action='prescription_document_rejected', entity_type='prescription_document',
                        entity_id=doc.id, details=data.reason))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Document has already been reviewed')
    return detail(db, *get_document(db, document_id))
