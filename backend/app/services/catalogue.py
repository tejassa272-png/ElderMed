"""Normalize simple labels without converting strengths or merging stock."""
import re


def normalize_strength(value: str) -> str:
    value = ' '.join(value.split())
    match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(mg|mcg|[µμ]g|g|m[lL]|IU|iu|%)', value)
    if not match:
        return value
    number, unit = match.groups()
    unit = {'ml': 'mL', 'µg': 'mcg', 'μg': 'mcg', 'iu': 'IU'}.get(unit, unit)
    return f'{number} {unit}'


def normalize_form(value: str) -> str:
    value = ' '.join(value.split()).casefold()
    return {'tab': 'tablet', 'tabs': 'tablet', 'tablets': 'tablet',
            'cap': 'capsule', 'caps': 'capsule', 'capsules': 'capsule'}.get(value, value)


def product_key(name: str, strength: str, form: str) -> tuple[str, str, str]:
    return (' '.join(name.split()).casefold(), normalize_strength(strength), normalize_form(form))
