"""Read-only reports. Dose dates are IST; stock movements use transaction dates."""
import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.auth_dependencies import DB, require_roles
from app.models import AdministrationRecord, InventoryBatch, InventoryTransaction, Medication, Prescription, Resident, ScheduledDose, User
from app.routers.dashboard import counts, summarize
from app.services.scheduling import IST, dose_status, order_issue, utc

router = APIRouter(prefix='/api/reports', tags=['Reports'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]


def bounds(start: date, end: date):
    if end < start or (end - start).days >= 90 or end == date.max:
        raise HTTPException(422, 'Choose an inclusive date range of 1–90 days.')
    return (datetime.combine(start, time.min, IST).astimezone(timezone.utc),
            datetime.combine(end + timedelta(days=1), time.min, IST).astimezone(timezone.utc))


def metrics(c):
    result = summarize(c)
    elapsed = result['eligible'] - c['upcoming']
    return {**result, 'elapsed_eligible': elapsed,
            'recorded_administration_percent': round(100*c['administered']/elapsed, 1) if elapsed else None}


def medication_report(db, start, end, resident_id=None):
    lo, hi = bounds(start, end)
    now = datetime.now(timezone.utc)
    if resident_id is not None and db.get(Resident, resident_id) is None:
        raise HTTPException(404, 'Resident not found')
    caregiver = aliased(User)
    query = (select(ScheduledDose, Prescription, Resident, Medication, AdministrationRecord, caregiver.full_name)
             .join(Prescription, ScheduledDose.prescription_id == Prescription.id)
             .join(Resident, Prescription.resident_id == Resident.id)
             .join(Medication, Prescription.medication_id == Medication.id)
             .outerjoin(AdministrationRecord, AdministrationRecord.scheduled_dose_id == ScheduledDose.id)
             .outerjoin(caregiver, AdministrationRecord.recorded_by == caregiver.id)
             .where(ScheduledDose.scheduled_at >= lo, ScheduledDose.scheduled_at < hi)
             .order_by(ScheduledDose.scheduled_at, ScheduledDose.id))
    if resident_id is not None:
        query = query.where(Resident.id == resident_id)
    totals = counts()
    daily = {(start + timedelta(days=i)).isoformat(): counts() for i in range((end-start).days+1)}
    residents, issues, history = {}, {}, []
    for dose, p, resident, med, record, caregiver_name in db.execute(query):
        if p.id not in issues:
            issues[p.id] = order_issue(db, p)
        status = dose_status(dose, p, record.outcome if record else None, now, issues[p.id])
        instant = utc(dose.scheduled_at).astimezone(IST)
        totals[status] += 1
        daily[instant.date().isoformat()][status] += 1
        group = residents.setdefault(resident.id, {'resident_id': resident.id, 'resident_name': resident.full_name,
                                                     'resident_code': resident.resident_code, 'counts': counts()})
        group['counts'][status] += 1
        history.append({'dose_id': dose.id, 'resident_id': resident.id, 'resident_name': resident.full_name,
                        'resident_code': resident.resident_code, 'medication_id': med.id, 'medication_name': med.name,
                        'strength': med.strength, 'scheduled_ist': instant.isoformat(), 'dose_amount': str(dose.dose_amount),
                        'dose_unit': dose.dose_unit, 'status': status, 'caregiver': caregiver_name,
                        'recorded_ist': utc(record.recorded_at).astimezone(IST).isoformat() if record else None,
                        'notes': record.notes if record else None})
    return {'start': start.isoformat(), 'end': end.isoformat(), 'as_of': now.isoformat(), 'counts': metrics(totals),
            'daily': [{'day': day, **metrics(c)} for day, c in daily.items()],
            'residents': [{**g, 'counts': metrics(g['counts'])} for g in sorted(residents.values(), key=lambda g: (g['resident_name'].casefold(), g['resident_id']))],
            'history': history}


def inventory_report(db, start, end):
    lo, hi = bounds(start, end)
    today = datetime.now(IST).date()
    products = {}
    for m in db.scalars(select(Medication).order_by(Medication.name, Medication.strength, Medication.id)):
        products[m.id] = {'medication_id': m.id, 'name': m.name, 'strength': m.strength, 'form': m.form,
                          'stock_unit': m.stock_unit, 'is_active': m.is_active,
                          **dict.fromkeys(('received','deducted','net_adjustment','available','expired','expiring_soon'), Decimal(0))}
    for b in db.scalars(select(InventoryBatch)):
        row = products[b.medication_id]
        if b.expiry_date <= today:
            row['expired'] += b.quantity
        else:
            row['available'] += b.quantity
            if b.expiry_date <= today + timedelta(days=30):
                row['expiring_soon'] += b.quantity
    query = (select(InventoryTransaction, InventoryBatch.medication_id)
             .join(InventoryBatch, InventoryTransaction.batch_id == InventoryBatch.id)
             .where(InventoryTransaction.created_at >= lo, InventoryTransaction.created_at < hi))
    for tx, mid in db.execute(query):
        row = products[mid]
        if tx.kind == 'receipt':
            row['received'] += tx.quantity_delta
        elif tx.kind == 'administration':
            row['deducted'] -= tx.quantity_delta
        else:
            row['net_adjustment'] += tx.quantity_delta
    return {'start': start.isoformat(), 'end': end.isoformat(), 'stock_as_of': today.isoformat(),
            'products': [{k: str(v) if isinstance(v, Decimal) else v for k,v in row.items()} for row in products.values()]}


@router.get('/medications')
def medications(db: DB, staff: Staff, start: date, end: date, resident_id: Annotated[int | None, Query(gt=0)] = None):
    return medication_report(db, start, end, resident_id)


@router.get('/inventory')
def inventory(db: DB, staff: Staff, start: date, end: date):
    return inventory_report(db, start, end)


def csv_cell(value):
    # Text originating from users must not be interpreted as a spreadsheet formula.
    if isinstance(value, str) and (value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t','\r','\n'))):
        return "'" + value
    return value


@router.get('/export/{kind}')
def export(kind: Literal['daily','residents','history','inventory'], db: DB, staff: Staff, start: date, end: date,
           resident_id: Annotated[int | None, Query(gt=0)] = None):
    if kind == 'inventory':
        rows = inventory_report(db, start, end)['products']
        fields = ['medication_id','name','strength','form','stock_unit','is_active','received','deducted','net_adjustment','available','expired','expiring_soon','stock_as_of','start','end']
        today = datetime.now(IST).date().isoformat()
        rows = [{**r, 'stock_as_of':today,'start':start.isoformat(),'end':end.isoformat(),
                 **{k: Decimal(r[k]) for k in ('received','deducted','net_adjustment','available','expired','expiring_soon')}} for r in rows]
    else:
        report = medication_report(db, start, end, resident_id)
        keys = list(report['counts'])
        if kind == 'daily':
            fields, rows = ['day', *keys], report['daily']
        elif kind == 'residents':
            fields = ['resident_id','resident_name','resident_code', *keys]
            rows = [{**r, **r['counts']} for r in report['residents']]
        else:
            fields = ['dose_id','resident_id','resident_name','resident_code','medication_id','medication_name','strength','scheduled_ist','dose_amount','dose_unit','status','caregiver','recorded_ist','notes']
            rows = report['history']
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(fields)
    writer.writerows([csv_cell(row.get(field)) for field in fields] for row in rows)
    return Response('\ufeff'+output.getvalue(), media_type='text/csv', headers={
        'Content-Disposition': f'attachment; filename="eldermed-{kind}-{start}-{end}.csv"', 'Cache-Control':'no-store'})
