"""Prepare LOCAL print copies. Never writes source CSVs or calls any service.

Default is synthetic; --request-id explicitly opts into a read-only local row.
All private output stays in tmp/ and must never be committed/uploaded.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
from request_printing import attachment_values, print_component
from test_request_printing import PAGES, PrintTests, sample_body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--request-id')
    args = parser.parse_args()
    source_hashes = {}
    if args.request_id:
        csv.field_size_limit(2**28)
        paths = list(Path('.').glob('database.csv.part-*.csv')) or [Path('database.csv')]
        matches = []
        for path in paths:
            if not path.exists():
                continue
            with path.open(encoding='utf-8-sig', newline='') as stream:
                matches.extend(row for row in csv.DictReader(stream) if row['單號'] == args.request_id)
            source_hashes[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        if len(matches) != 1:
            raise ValueError('Require exactly one matching local request')
        row = matches[0]
    else:
        tiff = PrintTests().tiff
        row = {'單號': 'TIFF-TEST-01', '帳戶影像Base64': '', '影像Base64': '|'.join([
            tiff(['red', 'blue']), tiff(['green']), tiff(['yellow', 'purple']), tiff(['cyan'])])}
    frames = []
    for column in ('帳戶影像Base64', '影像Base64'):
        for value in attachment_values(row.get(column, '')):
            if not value.strip():
                continue
            value = value.split('base64,')[-1]
            raw = base64.b64decode(value + '=' * (-len(value) % 4))
            with Image.open(io.BytesIO(raw)) as image:
                frames.append(image.n_frames)
    out = Path('tmp/tiff-print-qa')
    out.mkdir(parents=True, exist_ok=True)
    for page, name in zip(PAGES, ('production', 'demo')):
        body = sample_body(page, row)
        assert 'data-print-error' not in body
        assert body.count('<img ') == sum(frames)
        (out / (name + '.html')).write_text(print_component(body), encoding='utf-8')
    expected = dict(request_id=row['單號'], frames=frames, image_count=sum(frames),
                    pdf_pages=sum(frames) + 1, source_hashes=source_hashes)
    (out / 'expected.json').write_text(json.dumps(expected), encoding='utf-8')
    print(json.dumps(dict(frames=frames, image_count=sum(frames), output=str(out))))


if __name__ == '__main__':
    main()
