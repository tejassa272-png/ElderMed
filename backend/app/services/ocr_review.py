"""Extract only explicit labels; never infer missing clinical details."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from app.services.dose_units import normalize_unit


def _labels(text, pattern):
    return [m.strip() for m in re.findall(pattern, text, re.I | re.M) if m.strip()]


def _single(text, pattern):
    values = _labels(text, pattern)
    return values[0] if len(values) == 1 else None


def _date(value):
    try:
        return date.fromisoformat(value).isoformat() if value and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) else None
    except ValueError:
        return None


def identity_warnings(text, resident):
    warnings = []
    for label, pattern, expected in (
        ('Resident name', r'^[ \t]*(?:Resident|Patient)[ \t]*:[ \t]*([^\n]+)$', resident.full_name),
        ('Resident code', r'^[ \t]*Resident code[ \t]*:[ \t]*([^\n]+)$', resident.resident_code),
        ('Date of birth', r'^[ \t]*Date of birth[ \t]*:[ \t]*([^\n]+)$', resident.date_of_birth.isoformat()),
    ):
        values = _labels(text, pattern)
        if any(' '.join(v.split()).casefold() != ' '.join(expected.split()).casefold() for v in values):
            warnings.append(f'{label} in recognized text does not match the selected resident. Review the original image.')
    return warnings


def draft_fields(text):
    # Avoid assigning details to the wrong medication on multi-order documents.
    if len(_labels(text, r'^[ \t]*Medication[ \t]*:[ \t]*([^\n]+)$')) != 1:
        return {}
    result = {}
    dose = _single(text, r'^[ \t]*Dose[ \t]*:[ \t]*([^\n]+)$')
    match = re.fullmatch(r'(\d+(?:\.\d{1,3})?)\s+([^\n]+)', dose or '')
    if match:
        try:
            amount = Decimal(match[1])
            unit = normalize_unit(match[2])
            if 0 < amount <= Decimal('9999999.999'):
                result.update(dose_amount=match[1], dose_unit=unit)
        except (ValueError, InvalidOperation):
            pass
    route = _single(text, r'^[ \t]*Route[ \t]*:[ \t]*([^\n]+)$')
    if route and len(route) <= 40:
        result['route'] = route
    times = _single(text, r'^[ \t]*Daily times[ \t]*\(IST\)[ \t]*:[ \t]*([^\n]+)$')
    if times:
        parts = [t.strip() for t in times.split(',')]
        if len(parts) <= 24 and len(parts) == len(set(parts)) and all(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', t) for t in parts):
            result['times'] = ', '.join(parts)
    for key, label in [('start_date', 'Start'), ('end_date', 'End')]:
        value = _date(_single(text, rf'\b{label}[ \t]*:[ \t]*(\d{{4}}-\d{{2}}-\d{{2}})\b'))
        if value:
            result[key] = value
    instructions = _single(text, r'^[ \t]*Instructions[ \t]*:[ \t]*([^\n]+)$')
    if instructions and len(instructions) <= 2000:
        result['instructions'] = instructions
    return result
