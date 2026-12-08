"""Read-only PDF validation and local page renders after the browser QA."""
import json
from pathlib import Path

from PIL import Image
from pypdf import PdfReader
import pypdfium2 as pdfium

root = Path('tmp/tiff-print-qa')
expected = json.loads((root / 'expected.json').read_text(encoding='utf-8'))
count = expected['pdf_pages']
montage = Image.new('RGB', (count * 300, 850), '#999')
for row, name in enumerate(('production', 'demo')):
    path = root / (name + '.pdf')
    reader = PdfReader(path)
    assert len(reader.pages) == count, (name, 'PDF page count mismatch')
    assert sum(len(page.images) for page in reader.pages) == expected['image_count']
    assert expected['request_id'] in reader.pages[0].extract_text()
    # Both second frames must be present as their own PDF page, in source order.
    labels = [(i, total) for total in expected['frames'] for i in range(1, total + 1)]
    for page, (index, total) in zip(reader.pages[1:], labels):
        text = page.extract_text().replace(' ', '')
        assert f'{index}/{total}' in text, (name, 'TIFF order/page label mismatch')
    with pdfium.PdfDocument(path) as doc:
        for index in range(len(doc)):
            page = doc[index]
            bitmap = page.render(scale=0.8)
            rendered = bitmap.to_pil().convert('RGB')
            rendered.save(root / f'{name}-page-{index + 1}.png')
            montage.paste(rendered.resize((295, 420)), (index * 300, row * 425))
            bitmap.close()
            page.close()
    print(name, 'PASS: PDF pages=', count, 'attachment images=', expected['image_count'])
montage.save(root / 'all-pdf-pages.png')
