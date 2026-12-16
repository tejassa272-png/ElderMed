import io
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Prescription, PrescriptionDocument, PrescriptionExtraction, Resident, ScheduledDose
from app.services import ocr
from test_prescriptions import prepared
from test_residents import setup, auth

PATH = '/api/prescription-documents'


def image_bytes():
    image = Image.new('RGB', (1000, 500), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('DejaVuSans.ttf', 42)
    draw.multiline_text((40,40), 'DEMO PRESCRIPTION\nDemo Medicine A 500 mg\nDemonstration only', font=font, fill='black', spacing=25)
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    return stream.getvalue()


def upload(client, role='doctor', data=None, resident_id=1):
    return client.post(PATH, headers=auth(role), data={'resident_id': resident_id}, files={'file': ('demo.png', image_bytes() if data is None else data, 'image/png')})


@pytest.fixture
def mock_ocr(monkeypatch):
    monkeypatch.setattr(ocr, 'recognize', lambda _: [{'text':'Demo Medicine A 500 mg', 'confidence':96.5}])


def test_upload_and_history(prepared, mock_ocr):
    client, engine = prepared
    result = upload(client)
    assert result.status_code == 201, result.text
    item = result.json()
    assert item['status'] == 'unverified' and item['candidates'][0]['options'][0]['medication_id'] == 1
    assert client.get(PATH, headers=auth('doctor')).json()[0]['id'] == item['id']
    assert client.get(f'{PATH}/{item["id"]}', headers=auth('doctor')).json() == item
    photo = client.get(f'{PATH}/{item["id"]}/image', headers=auth('doctor'))
    assert photo.status_code == 200 and photo.headers['content-type'] == 'image/png'
    assert photo.content.startswith(b'\x89PNG')
    with Session(engine) as db:
        assert db.scalar(select(PrescriptionDocument)).uploaded_by == 2
        assert db.scalar(select(PrescriptionExtraction)).status == 'unverified'
        assert db.scalars(select(Prescription)).all() == []
        assert db.scalars(select(ScheduledDose)).all() == []
        assert db.scalar(select(AuditLog).where(AuditLog.action=='prescription_ocr_uploaded')).actor_id == 2


@pytest.mark.parametrize('role',['admin','caregiver'])
def test_forbidden(prepared, mock_ocr, role):
    client, _ = prepared
    assert upload(client, role).status_code == 403
    assert client.get(PATH, headers=auth(role)).status_code == 403
    assert client.get(PATH+'/1/image', headers=auth(role)).status_code == 403


def test_invalid_file(prepared):
    assert upload(prepared[0], data=b'not an image').status_code == 422


def test_size_limit(prepared):
    assert upload(prepared[0], data=b'x'*(ocr.MAX_BYTES+1)).status_code == 413


def test_unknown_resident(prepared):
    assert upload(prepared[0], resident_id=999).status_code == 404


def test_inactive_resident(prepared):
    client, engine = prepared
    with Session(engine) as db:
        db.get(Resident,1).is_active = False
        db.commit()
    assert upload(client).status_code == 409


def test_blank_result(prepared, monkeypatch):
    monkeypatch.setattr(ocr, 'recognize', lambda _: [])
    response = upload(prepared[0])
    assert response.status_code == 201 and response.json()['status'] == 'no_text'


def test_engine_failure(prepared, monkeypatch):
    def failure(_):
        raise ocr.OCRUnavailable('OCR failed')
    monkeypatch.setattr(ocr, 'recognize', failure)
    client, engine = prepared
    assert upload(client).status_code == 503
    with Session(engine) as db:
        assert db.scalar(select(PrescriptionDocument)) is None


def test_no_unauthenticated_access(prepared):
    assert prepared[0].get(PATH).status_code == 401


@pytest.mark.skipif(not shutil.which('tesseract'), reason='Tesseract not installed')
def test_real_ocr(prepared):
    response = upload(prepared[0])
    assert response.status_code == 201, response.text
    result = response.json()
    assert 'demo medicine a' in result['raw_text'].lower(), result
    assert any(option['medication_id'] == 1 for match in result['candidates'] for option in match['options'])
