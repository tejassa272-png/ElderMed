"""Supported display units; this validates syntax, not clinical appropriateness."""
ALIASES = {
    'tablet': 'tablet', 'tablets': 'tablet', 'tab': 'tablet', 'tabs': 'tablet',
    'capsule': 'capsule', 'capsules': 'capsule', 'cap': 'capsule', 'caps': 'capsule',
    'mg': 'mg', 'g': 'g', 'mcg': 'mcg', 'µg': 'mcg', 'μg': 'mcg',
    'ml': 'mL', 'l': 'L', 'unit': 'unit', 'units': 'unit', 'iu': 'IU',
    'drop': 'drop', 'drops': 'drop', 'puff': 'puff', 'puffs': 'puff',
    'patch': 'patch', 'patches': 'patch', 'sachet': 'sachet', 'sachets': 'sachet',
}


def normalize_unit(value: str) -> str:
    unit = ALIASES.get(value.strip().lower())
    if unit is None:
        raise ValueError('Select a supported dosage unit (for example tablet, mg or mL)')
    return unit
