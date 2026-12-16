"""ElderMed local-only synthetic presentation fixtures. Never run on real resident data."""
import argparse
import io
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select, func
from app.database import Base, SessionLocal
from app.models import (User, Resident, ResidentAllergy, Medication, Prescription,
    PrescriptionTime, ScheduledDose, AdministrationRecord, InventoryBatch, AuditLog,
    FamilyLink, PrescriptionDocument, PrescriptionExtraction, PrescriptionReview,
    PrescriptionReviewOrder, NotificationRead, Notification)
from app.security import hash_password
from app.services.scheduling import IST, generate, utc
from app.services.inventory import move_stock, deduct_for_administration
from app.services.notifications import reconcile
from app.services import ocr
from app.services.ocr_review import draft_fields, identity_warnings

ACCOUNTS = [
    ('admin', 'Ananya Rao', 'admin@eldermed.local', 'ElderDemo!Admin26'),
    ('doctor', 'Dr. Kavya Rao', 'doctor@eldermed.local', 'ElderDemo!Doctor26'),
    ('caregiver', 'Meera Joseph', 'caregiver@eldermed.local', 'ElderDemo!Care26'),
    ('family', 'Arun Sharma', 'family@eldermed.local', 'ElderDemo!Family26'),
]
RESIDENTS = [
    ('R-101', 'Lakshmi Sharma', date(1950, 5, 18), '101'),
    ('R-102', 'Ramesh Iyer', date(1947, 9, 12), '102'),
    ('R-103', 'Mira Das', date(1953, 2, 24), '103'),
    ('R-104', 'Joseph Mathew', date(1949, 11, 3), '104'),
    ('R-105', 'Leela Nair', date(1955, 7, 7), '105'),
]
PRODUCTS = [
    ('Demo Alpha', '500 mg', 'tablet', 'tablet'),
    ('Demo Bravo', '250 mg', 'capsule', 'capsule'),
    ('Demo Cedar', '10 mg/5 mL', 'syrup', 'mL'),
    ('Demo Delta', '5 mg', 'tablet', 'tablet'),
    ('Demo Ember', '100 mg', 'tablet', 'tablet'),
    ('Demo Flora', '50 mg', 'tablet', 'tablet'),
]


def image_bytes(resident, product, amount, unit, clocks, start, end):
    code, name, dob, _ = resident
    med, strength, form, _ = product
    im = Image.new('RGB', (1500, 1080), 'white')
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype('DejaVuSans.ttf', 39)
        title = ImageFont.truetype('DejaVuSans-Bold.ttf', 48)
    except OSError:
        font = ImageFont.load_default(size=39)
        title = ImageFont.load_default(size=48)
    draw.text((64, 42), 'ELDERMED - DEMO PRESCRIPTION', font=title, fill='#142f45')
    draw.text((64, 112), 'SYNTHETIC TEST DATA - NOT FOR CLINICAL USE', font=font, fill='black')
    draw.line((64, 177, 1436, 177), fill='#1a3850', width=3)
    lines = [f'Resident: {name}', f'Resident code: {code}', f'Date of birth: {dob}',
             f'Medication: {med} {strength}', f'Form: {form}', f'Dose: {amount} {unit}',
             'Route: oral', f'Daily times (IST): {clocks}', f'Start: {start}', f'End: {end}',
             'Instructions: Synthetic demonstration only.', 'Fictional document. No medical authorization.']
    for i, line in enumerate(lines):
        draw.text((64, 207+i*65), line, font=font, fill='black')
    out = io.BytesIO(); im.save(out, format='PNG'); return out.getvalue()


def local_stamp(day, clock):
    return datetime.combine(day, clock, IST).astimezone(timezone.utc)


def audit(db, actor, action, entity, ident, stamp, details='Synthetic presentation fixture'):
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action,
        entity_type=entity, entity_id=ident, details=details, created_at=stamp))


def seed(db, now):
    # Never delete or silently merge records. Require a clean migrated database.
    for table in Base.metadata.sorted_tables:
        if db.scalar(select(func.count()).select_from(table)):
            raise RuntimeError(f'Database is not empty ({table.name}); refusing to seed. Back up and reset explicitly.')
    today = now.astimezone(IST).date()
    first = today - timedelta(days=6)
    base = local_stamp(first, time.min)
    users = {}
    for role, name, email, password in ACCOUNTS:
        u = User(full_name=name, email=email, password_hash=hash_password(password), role=role, created_at=base)
        db.add(u); db.flush(); users[role] = u
        audit(db, users['admin'], 'demo_user_seeded', 'user', u.id, base)
    admin, doctor, caregiver, family = (users[k] for k in ('admin','doctor','caregiver','family'))
    residents = []
    for code, name, dob, room in RESIDENTS:
        r = Resident(resident_code=code, full_name=name, date_of_birth=dob, room_number=room, created_at=base)
        db.add(r); db.flush(); residents.append(r)
        audit(db, admin, 'resident_created', 'resident', r.id, base)
    for idx, substance, reaction in [(0,'Latex','Skin irritation'),(1,'Adhesive tape','Skin redness'),(4,'Latex','Skin irritation')]:
        a = ResidentAllergy(resident_id=residents[idx].id, substance=substance, reaction=reaction)
        db.add(a); db.flush(); audit(db, admin, 'allergy_recorded','resident_allergy',a.id,base)
    db.add(FamilyLink(user_id=family.id,resident_id=residents[0].id,relationship='Son',granted_by=admin.id,granted_at=base))
    audit(db,admin,'family_access_granted','user',family.id,base, 'Synthetic authorized link to R-101 only')
    meds=[]
    for name,strength,form,unit in PRODUCTS:
        m=Medication(name=name.lower(),strength=strength,form=form,stock_unit=unit)
        db.add(m); db.flush(); meds.append(m); audit(db,admin,'medication_created','medication',m.id,base)

    def receipt(index, number, quantity, expiry):
        b=InventoryBatch(medication_id=meds[index].id,batch_number=number,expiry_date=expiry,quantity=Decimal(0))
        db.add(b); db.flush(); move_stock(db,b,Decimal(str(quantity)),admin.id,'receipt','Synthetic opening stock')
        db.flush()
        # Seeded receipts are explicitly historical fixtures; no expired receipt is accepted through the live API.
        from app.models import InventoryTransaction
        tx=db.scalar(select(InventoryTransaction).where(InventoryTransaction.batch_id==b.id))
        tx.created_at=base
        audit(db,admin,'inventory_batch_received','inventory_batch',b.id,base)
        return b
    receipt(0,'ALPHA-01',120,today+timedelta(days=120))
    receipt(0,'ALPHA-02',80,today+timedelta(days=240))
    receipt(1,'BRAVO-01',7,today+timedelta(days=90))
    receipt(2,'CEDAR-01',150,today+timedelta(days=15))
    # Delta is deliberately out of stock; Ember has an expired historical batch.
    receipt(4,'EMBER-OLD',20,today-timedelta(days=1))
    receipt(5,'FLORA-01',40,today+timedelta(days=200))

    local_now=now.astimezone(IST)
    live_clock=(max(local_now.replace(hour=0,minute=0,second=0,microsecond=0), local_now-timedelta(minutes=5))).time().replace(second=0,microsecond=0)
    def order(ri,mi,amount,clocks,start=first,end=None):
        p=Prescription(resident_id=residents[ri].id,medication_id=meds[mi].id,prescribed_by=doctor.id,
            dose_amount=Decimal(str(amount)),dose_unit=PRODUCTS[mi][3],route='oral',
            instructions='Synthetic demonstration only.',start_date=start,end_date=end or today+timedelta(days=14),
            status='active',created_at=base)
        db.add(p); db.flush()
        db.add_all([PrescriptionTime(prescription_id=p.id,dose_time=c) for c in clocks])
        audit(db,doctor,'prescription_created','prescription',p.id,base); return p
    orders=[order(0,0,1,[time(8),time(20)]),order(0,2,5,[time(12)]),
            order(1,1,1,[time(9)]),order(2,0,1,[live_clock],start=today),
            order(3,3,1,[time(10)],start=today-timedelta(days=1)),
            order(4,5,1,[time(7),time(19)])]
    # Include an additional upcoming reminder within the current IST day if possible.
    upcoming=local_now+timedelta(minutes=20)
    if upcoming.date()==today:
        orders.append(order(1,5,1,[upcoming.time().replace(second=0,microsecond=0)],start=today))
    db.flush(); generate(db,now)
    rows=db.scalars(select(ScheduledDose).order_by(ScheduledDose.scheduled_at,ScheduledDose.id)).all()
    for d in rows:
        p=db.get(Prescription,d.prescription_id); stamp=utc(d.scheduled_at); day=stamp.astimezone(IST).date()
        if stamp+timedelta(minutes=5)>now or p.id==orders[3].id: continue
        if p.id==orders[4].id:
            if day==today-timedelta(days=1): outcome='administered'
            else: continue
        elif p.id==orders[0].id:
            if day==today and stamp.astimezone(IST).hour==20: continue
            outcome='administered' if day.day%3!=0 or stamp.astimezone(IST).hour==8 else 'missed'
        elif p.id==orders[1].id: outcome='administered' if day.day%3 else 'refused'
        elif p.id==orders[2].id: outcome='refused' if day.day%2 else 'withheld'
        elif p.id==orders[5].id: outcome='administered' if day.day%2 else 'missed'
        else: continue
        recorded=stamp+timedelta(minutes=65 if outcome=='missed' else 5)
        if recorded>now: continue
        notes={'administered':'Synthetic administration fixture.', 'missed':'Synthetic missed outcome.', 'refused':'Synthetic refusal.', 'withheld':'Synthetic withheld outcome.'}[outcome]
        record=AdministrationRecord(scheduled_dose_id=d.id,recorded_by=caregiver.id,outcome=outcome,
            administered_at=recorded if outcome=='administered' else None,recorded_at=recorded,notes=notes)
        db.add(record); db.flush()
        if outcome=='administered':
            deduct_for_administration(db,p,d,record,recorded)
            db.flush()
            from app.models import InventoryTransaction, InventoryException
            for t in db.scalars(select(InventoryTransaction).where(InventoryTransaction.administration_id==record.id)): t.created_at=recorded
            for e in db.scalars(select(InventoryException).where(InventoryException.administration_id==record.id)): e.created_at=recorded
        audit(db,caregiver,'medication_outcome_recorded','administration_record',record.id,recorded,notes)
    # Two historical documents use actual Tesseract recognition; one linked to an existing synthetic order.
    for decision,selected,shown,product,amount,unit,clocks,start,end,p in [
        ('approved',0,0,0,1,'tablet','08:00, 20:00',first,orders[0].end_date,orders[0]),
        ('rejected',1,4,5,1,'tablet','07:00, 19:00',first,orders[5].end_date,None)]:
        clean,processed=ocr.prepare_image(image_bytes(RESIDENTS[shown],PRODUCTS[product],amount,unit,clocks,start,end))
        lines=ocr.recognize(processed)
        if not lines: raise RuntimeError('OCR could not read synthetic fixture; no seed data committed.')
        doc=PrescriptionDocument(resident_id=residents[selected].id,uploaded_by=doctor.id,image_png=clean,created_at=base)
        db.add(doc); db.flush()
        raw='\n'.join(x['text'] for x in lines)
        db.add(PrescriptionExtraction(document_id=doc.id,status='unverified',raw_text=raw,lines=lines,candidates=ocr.match_catalogue(lines,meds),engine_name='tesseract-eng'))
        rv=PrescriptionReview(document_id=doc.id,reviewed_by=doctor.id,decision=decision,notes='Synthetic verified fixture' if p else 'Synthetic resident identity mismatch',reviewed_at=base)
        db.add(rv); db.flush()
        if p: db.add(PrescriptionReviewOrder(review_id=rv.id,prescription_id=p.id))
        audit(db,doctor,'prescription_ocr_uploaded','prescription_document',doc.id,base)
        audit(db,doctor,'prescription_document_'+decision,'prescription_document',doc.id,base)
    db.flush(); reconcile(db,now)
    # One read alert to demonstrate independent per-user notification read status.
    alert=db.scalar(select(Notification).order_by(Notification.id).limit(1))
    if alert: db.add(NotificationRead(notification_id=alert.id,user_id=admin.id,read_at=now))
    db.flush()
    from app.models import InventoryTransaction
    available=db.scalar(select(func.sum(InventoryBatch.quantity)).where(InventoryBatch.medication_id==meds[0].id,InventoryBatch.expiry_date>today))
    return {'date':today,'live_clock':live_clock.strftime('%H:%M'),'live_resident':'R-103 Mira Das','live_product':'Demo Alpha 500 mg', 'stock':str(available), 'scheduled':db.scalar(select(func.count()).select_from(ScheduledDose)), 'outcomes':db.scalar(select(func.count()).select_from(AdministrationRecord)), 'alerts':db.scalar(select(func.count()).select_from(Notification))}


def write_images(output, today):
    output.mkdir(parents=True,exist_ok=True)
    start=today+timedelta(days=1); end=start+timedelta(days=6)
    for filename,ri in [('approve-leela.png',4),('reject-wrong-resident.png',1)]:
        data=image_bytes(RESIDENTS[ri],PRODUCTS[4],1,'tablet','08:00, 20:00',start,end)
        (output/filename).write_bytes(data)
    return start,end


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--images-only',action='store_true')
    args=parser.parse_args(); now=datetime.now(timezone.utc); today=now.astimezone(IST).date()
    if args.images_only:
        start,end=write_images(args.output,today); print(f'New synthetic images: {start} to {end} IST.'); return
    with SessionLocal.begin() as db:
        result=seed(db,now)
    start,end=write_images(args.output,today)
    lines=['ELDERMED SYNTHETIC DEMO - local use only',f'Seed date: {today} IST',
        f'OCR image dates: {start} to {end}',f'Live deduction: {result["live_resident"]}, {result["live_product"]}, {result["live_clock"]} IST on {today}',
        f'Alpha available before live test: {result["stock"]} tablets (expect one fewer after).',
        f'Generated {result["scheduled"]} schedules, {result["outcomes"]} recorded outcomes, {result["alerts"]} alerts.', '', 'Demo accounts (local only):']
    lines.extend(f'{role}: {email} / {password}' for role,_,email,password in ACCOUNTS)
    summary='\n'.join(lines)+'\n'; (args.output/'demo-details.txt').write_text(summary); print(summary)

if __name__=='__main__': main()
