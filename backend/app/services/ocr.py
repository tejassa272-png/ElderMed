"""CPU-only OCR. Suggestions never constitute a prescription."""
import csv
import io
import os
import re
import subprocess
from rapidfuzz.fuzz import ratio
from threading import BoundedSemaphore

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
OCR_SLOTS = BoundedSemaphore(1)


class InvalidImage(ValueError):
    pass


class OCRUnavailable(RuntimeError):
    pass


def prepare_image(data: bytes) -> tuple[bytes, bytes]:
    """Validate actual format, strip metadata, preserve a review copy."""
    if not data or len(data) > MAX_BYTES:
        raise InvalidImage('Image must be between 1 byte and 8 MiB')
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in ('JPEG', 'PNG') or getattr(image, 'n_frames', 1) != 1:
                raise InvalidImage('Only single-image JPEG and PNG files are supported')
            if image.width * image.height > MAX_PIXELS or min(image.size) < 32:
                raise InvalidImage('Image dimensions must be at least 32 pixels and at most 16 megapixels')
            image = ImageOps.exif_transpose(image).convert('RGBA')
            background = Image.new('RGBA', image.size, 'white')
            background.alpha_composite(image)
            rgb = background.convert('RGB')
            # Bound stored image size; retain aspect ratio and readable text.
            rgb.thumbnail((2400, 2400))
            clean = Image.fromarray(np.asarray(rgb))
            output = io.BytesIO()
            clean.save(output, format='PNG')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise InvalidImage('Invalid or damaged image') from exc
    gray = cv2.cvtColor(np.asarray(clean), cv2.COLOR_RGB2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    ok, encoded = cv2.imencode('.png', gray)
    if not ok:
        raise InvalidImage('Image preprocessing failed')
    return output.getvalue(), encoded.tobytes()


def recognize(image: bytes) -> list[dict]:
    """Tesseract TSV output gives per-word confidence; aggregate by line."""
    try:
        proc = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '6', 'tsv'],
            input=image, capture_output=True, timeout=30, check=True,
            env={**os.environ, 'OMP_THREAD_LIMIT': '2'})
    except (OSError, subprocess.SubprocessError) as exc:
        raise OCRUnavailable('OCR engine unavailable or timed out') from exc
    groups = {}
    for row in csv.DictReader(io.StringIO(proc.stdout.decode('utf-8', errors='replace')), delimiter='\t'):
        word = (row.get('text') or '').strip()
        if row.get('level') != '5' or not word:
            continue
        try:
            confidence = float(row['conf'])
        except (ValueError, TypeError, KeyError):
            continue
        if not 0 <= confidence <= 100:
            continue
        key = tuple(row.get(k) for k in ('page_num', 'block_num', 'par_num', 'line_num'))
        groups.setdefault(key, []).append((word, confidence))
    return [{'text': ' '.join(w for w, _ in words)[:1000],
             'confidence': round(sum(c for _, c in words) / len(words), 1)}
            for words in list(groups.values())[:200]]


def tokens(value: str) -> list[str]:
    return re.findall(r'[a-z0-9]+', value.casefold())


def match_catalogue(lines: list[dict], medications) -> list[dict]:
    """Rank by name similarity, not clinical equivalence or dose confidence."""
    products = [(m, tokens(m.name)) for m in medications]
    matches = []
    for index, line in enumerate(lines):
        words = tokens(line['text'])[:100]
        ranked = []
        for med, name in products:
            if not name or len(name) > len(words):
                continue
            windows = [words[i:i+len(name)] for i in range(len(words)-len(name)+1)]
            exact = name in windows
            target = ' '.join(name)
            score = 100 if exact else (max((ratio(target, ' '.join(w)) for w in windows), default=0) if len(target) >= 5 else 0)
            if score >= 85:
                ranked.append({'medication_id': med.id, 'name': med.name, 'strength': med.strength,
                    'form': med.form, 'name_similarity': round(score, 1)})
        ranked.sort(key=lambda c: (-c['name_similarity'], c['medication_id']))
        if ranked:
            matches.append({'line_index': index, 'options': ranked[:5]})
    return matches
