from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, LargeBinary, JSON,
    Numeric, String, Text, Time, UniqueConstraint, func, true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'doctor', 'caregiver', 'family')", name="ck_user_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Resident(Base):
    __tablename__ = "residents"

    id: Mapped[int] = mapped_column(primary_key=True)
    resident_code: Mapped[str] = mapped_column(String(30), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    date_of_birth: Mapped[date] = mapped_column(Date)
    room_number: Mapped[str] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResidentAllergy(Base):
    __tablename__ = "resident_allergies"
    __table_args__ = (UniqueConstraint("resident_id", "substance", name="uq_resident_allergy"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    resident_id: Mapped[int] = mapped_column(ForeignKey("residents.id", ondelete="RESTRICT"), index=True)
    substance: Mapped[str] = mapped_column(String(150))
    reaction: Mapped[str | None] = mapped_column(Text)


class Medication(Base):
    __tablename__ = "medications"
    __table_args__ = (UniqueConstraint("name", "strength", "form", name="uq_medication_product"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    strength: Mapped[str] = mapped_column(String(60))
    form: Mapped[str] = mapped_column(String(40))
    stock_unit: Mapped[str] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())


class Prescription(Base):
    __tablename__ = "prescriptions"
    __table_args__ = (
        CheckConstraint("dose_amount > 0", name="ck_prescription_positive_dose"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_prescription_date_range"),
        CheckConstraint("status IN ('active', 'discontinued', 'completed')", name="ck_prescription_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    resident_id: Mapped[int] = mapped_column(ForeignKey("residents.id", ondelete="RESTRICT"), index=True)
    medication_id: Mapped[int] = mapped_column(ForeignKey("medications.id", ondelete="RESTRICT"), index=True)
    prescribed_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    dose_amount: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    dose_unit: Mapped[str] = mapped_column(String(30))
    route: Mapped[str] = mapped_column(String(40))
    instructions: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PrescriptionTime(Base):
    __tablename__ = "prescription_times"
    __table_args__ = (UniqueConstraint("prescription_id", "dose_time", name="uq_prescription_time"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id", ondelete="RESTRICT"))
    dose_time: Mapped[time] = mapped_column(Time(timezone=False))


class ScheduledDose(Base):
    __tablename__ = "scheduled_doses"
    __table_args__ = (
        UniqueConstraint("prescription_id", "scheduled_at", name="uq_scheduled_dose"),
        CheckConstraint("dose_amount > 0", name="ck_scheduled_positive_dose"),
        Index("ix_scheduled_doses_scheduled_at", "scheduled_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id", ondelete="RESTRICT"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dose_amount: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    dose_unit: Mapped[str] = mapped_column(String(30))
    route: Mapped[str] = mapped_column(String(40))
    instructions: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdministrationRecord(Base):
    __tablename__ = "administration_records"
    __table_args__ = (
        CheckConstraint("outcome IN ('administered', 'refused', 'withheld', 'missed')", name="ck_admin_outcome"),
        CheckConstraint("(outcome = 'administered' AND administered_at IS NOT NULL) OR (outcome <> 'administered' AND administered_at IS NULL AND notes IS NOT NULL AND length(trim(notes)) > 0)", name="ck_admin_outcome_details"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scheduled_dose_id: Mapped[int] = mapped_column(ForeignKey("scheduled_doses.id", ondelete="RESTRICT"), unique=True)
    recorded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    outcome: Mapped[str] = mapped_column(String(20))
    administered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InventoryBatch(Base):
    __tablename__ = "inventory_batches"
    __table_args__ = (
        UniqueConstraint("medication_id", "batch_number", name="uq_inventory_batch"),
        CheckConstraint("quantity >= 0", name="ck_inventory_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    medication_id: Mapped[int] = mapped_column(ForeignKey("medications.id", ondelete="RESTRICT"))
    batch_number: Mapped[str] = mapped_column(String(60))
    expiry_date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[int] = mapped_column(Integer)
    details: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PrescriptionDocument(Base):
    __tablename__ = 'prescription_documents'
    id: Mapped[int] = mapped_column(primary_key=True)
    resident_id: Mapped[int] = mapped_column(ForeignKey('residents.id', ondelete='RESTRICT'), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    image_png: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PrescriptionExtraction(Base):
    __tablename__ = 'prescription_extractions'
    __table_args__ = (CheckConstraint("status IN ('unverified', 'no_text')", name='ck_extraction_status'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('prescription_documents.id', ondelete='RESTRICT'), unique=True)
    status: Mapped[str] = mapped_column(String(20))
    raw_text: Mapped[str] = mapped_column(Text)
    lines: Mapped[list] = mapped_column(JSON)
    candidates: Mapped[list] = mapped_column(JSON)
    engine_name: Mapped[str] = mapped_column(String(60))


class PrescriptionReview(Base):
    __tablename__ = 'prescription_reviews'
    __table_args__ = (
        CheckConstraint("decision IN ('approved', 'rejected')", name='ck_review_decision'),
        CheckConstraint("decision <> 'rejected' OR length(trim(notes)) > 0", name='ck_review_rejection_reason'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('prescription_documents.id', ondelete='RESTRICT'), unique=True)
    reviewed_by: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    decision: Mapped[str] = mapped_column(String(20))
    notes: Mapped[str] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PrescriptionReviewOrder(Base):
    __tablename__ = 'prescription_review_orders'
    review_id: Mapped[int] = mapped_column(ForeignKey('prescription_reviews.id', ondelete='RESTRICT'), primary_key=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey('prescriptions.id', ondelete='RESTRICT'), primary_key=True, unique=True)


class InventoryTransaction(Base):
    __tablename__ = 'inventory_transactions'
    __table_args__ = (
        CheckConstraint("(kind = 'receipt' AND quantity_delta > 0 AND administration_id IS NULL) OR (kind = 'adjustment' AND quantity_delta <> 0 AND administration_id IS NULL) OR (kind = 'administration' AND quantity_delta < 0 AND administration_id IS NOT NULL)", name='ck_inventory_transaction_kind'),
        CheckConstraint('balance_after >= 0', name='ck_inventory_transaction_balance'),
        UniqueConstraint('batch_id', 'administration_id', name='uq_inventory_administration_batch'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey('inventory_batches.id', ondelete='RESTRICT'), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    administration_id: Mapped[int | None] = mapped_column(ForeignKey('administration_records.id', ondelete='RESTRICT'), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InventoryException(Base):
    __tablename__ = 'inventory_exceptions'
    id: Mapped[int] = mapped_column(primary_key=True)
    administration_id: Mapped[int] = mapped_column(ForeignKey('administration_records.id', ondelete='RESTRICT'), unique=True)
    medication_id: Mapped[int] = mapped_column(ForeignKey('medications.id', ondelete='RESTRICT'), index=True)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    resolution_notes: Mapped[str | None] = mapped_column(Text)


class Notification(Base):
    __tablename__ = 'notifications'
    id: Mapped[int] = mapped_column(primary_key=True)
    source_key: Mapped[str] = mapped_column(String(100), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text)
    target: Mapped[str] = mapped_column(String(20))
    schedule_day: Mapped[date | None] = mapped_column(Date)
    resident_id: Mapped[int | None] = mapped_column(ForeignKey('residents.id', ondelete='RESTRICT'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index('uq_active_notification_source', Notification.source_key, unique=True,
      postgresql_where=Notification.resolved_at.is_(None), sqlite_where=Notification.resolved_at.is_(None))


class NotificationRead(Base):
    __tablename__ = 'notification_reads'
    notification_id: Mapped[int] = mapped_column(ForeignKey('notifications.id', ondelete='RESTRICT'), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FamilyLink(Base):
    __tablename__ = 'family_links'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), primary_key=True)
    resident_id: Mapped[int] = mapped_column(ForeignKey('residents.id', ondelete='RESTRICT'), primary_key=True)
    relationship: Mapped[str] = mapped_column(String(80))
    granted_by: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
