"""No production data or credentials: generated attachment/print regressions."""
import ast
import base64
import io
import json
import re
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

import pandas as pd
from request_printing import attachment_values, attachments_html, print_component, print_document

PAGES = [Path('pages/2_請款單系統.py'), Path('pages/99_測試區-請款單系統.py')]
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j7XcAAAAASUVORK5CYII=')
B64 = base64.b64encode(PNG).decode()


def sample_body(page, row_override=None):
    tree = ast.parse(page.read_text(encoding='utf-8-sig'))
    names = {'render_html', 'render_html_with_attachments', 'parse_req_json',
             'safe_str', 'clean_name', 'clean_amount', 'get_fallback_date'}
    namespace = dict(json=json, pd=pd, attachments_html=attachments_html, CFO_NAME='Charles')
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef)
                                 and n.name in names], type_ignores=[]), str(page), 'exec'), namespace)
    row = {'單號': 'PRINT-TEST-01', '總金額': 12345, '專案名稱': '列印驗證測試',
           '申請人': 'Test', '請款說明': "測試 O'Brien\n路徑 C:\\receipt", '狀態': '已核准',
           '帳戶影像Base64': 'data:image/png;base64,' + B64,
           '影像Base64': B64 + '|' + B64 + '|' + B64}
    if row_override is not None:
        row.update(row_override)
    return namespace['render_html_with_attachments'](row)


class PrintTests(unittest.TestCase):
    def tiff(self, colors, mode="RGB", **options):
        frames = [Image.new(mode, (100, 180), color) for color in colors]
        stream = io.BytesIO()
        frames[0].save(stream, format="TIFF", save_all=True, append_images=frames[1:], **options)
        return base64.b64encode(stream.getvalue()).decode()

    def test_multipage_tiff_expands_all_frames_in_order_as_png(self):
        body = attachments_html({'影像Base64': self.tiff(['red', 'blue'])}, pd.read_excel)
        sources = re.findall(r'src="data:image/png;base64,([^"]+)"', body)
        self.assertEqual(len(sources), 2)
        self.assertNotIn('data-print-error', body)
        for encoded, expected in zip(sources, [(255, 0, 0), (0, 0, 255)]):
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
                self.assertEqual(image.format, 'PNG')
                self.assertEqual(image.getpixel((50, 90)), expected)

    def test_account_and_receipt_tiffs_with_two_one_two_one_frames_make_six_pages(self):
        first = self.tiff(['red', 'blue'])
        second = self.tiff(['green'])
        body = attachments_html({'帳戶影像Base64': 'data:image/tiff;base64,' + first,
                                 '影像Base64': second + '|' + first + '|' + second}, pd.read_excel)
        self.assertEqual(body.count('<img '), 6)
        self.assertEqual(body.count('第 2 / 2 頁'), 2)
        self.assertNotIn('data-print-error', body)

    def test_bitonal_group4_tiff_and_large_scan(self):
        encoded = self.tiff([1, 0], mode='1', compression='group4')
        self.assertEqual(attachments_html({'影像Base64': encoded}, pd.read_excel).count('<img '), 2)
        stream = io.BytesIO()
        with Image.new('L', (2600, 3700), 255) as image:
            image.save(stream, format='TIFF')
        body = attachments_html({'影像Base64': base64.b64encode(stream.getvalue()).decode()}, pd.read_excel)
        encoded = body.split('src="data:image/png;base64,')[1].split('"')[0]
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
            self.assertLessEqual(image.width, 2480)
            self.assertLessEqual(image.height, 3508)

    def test_corrupt_later_frame_blocks_whole_attachment_not_just_first_page(self):
        # TIFF overrides seek; fail after frame 1 to simulate damaged later data.
        from PIL import TiffImagePlugin
        original = TiffImagePlugin.TiffImageFile.seek
        def damaged(image, index):
            if index == 1:
                raise OSError('damaged second frame')
            return original(image, index)
        encoded = self.tiff(['red', 'blue'])
        with patch.object(TiffImagePlugin.TiffImageFile, 'seek', damaged):
            body = attachments_html({'影像Base64': encoded}, pd.read_excel)
        self.assertIn('data-print-error', body)
        self.assertNotIn('<img ', body)

    def test_data_uri_comma_and_legacy_lists(self):
        uri = 'data:image/png;base64,' + B64
        self.assertEqual(attachment_values(uri), [uri])
        for text in (B64 + ',' + B64, B64 + '|' + B64, uri + ',' + uri):
            self.assertEqual(len(attachment_values(text)), 2)

    def test_canonical_decoded_images_for_both_fields(self):
        text = attachments_html({'帳戶影像Base64': 'data:image/png;base64,' + B64,
                                 '影像Base64': B64.rstrip('=') + '|' + B64}, pd.read_excel)
        self.assertEqual(text.count('<img '), 3)
        self.assertNotIn('data-print-error', text)
        self.assertEqual(text.count('src="data:image/png;base64,' + B64), 3)

    def test_invalid_attachment_is_visible_and_blocks_print(self):
        body = attachments_html({'影像Base64': 'broken'}, pd.read_excel)
        self.assertIn('data-print-error', body)
        document = print_document(body)
        self.assertIn("querySelector('[data-print-error]')", document)
        self.assertIn('disabled', document)

    def test_excel_remains_a_printable_table(self):
        stream = io.BytesIO()
        pd.DataFrame({'項目': ['測試'], '金額': [123]}).to_excel(stream, index=False)
        body = attachments_html({'影像Base64': base64.b64encode(stream.getvalue()).decode()}, pd.read_excel)
        self.assertIn('xls-tbl', body)
        self.assertIn('123', body)
        self.assertNotIn('data-print-error', body)

    def test_transport_preserves_unicode_backslashes_quotes_and_script_end(self):
        body = "中文 O'Brien C:\\receipt\n</script>"
        component = print_component(body)
        encoded = component.split('atob("')[1].split('"')[0]
        self.assertEqual(base64.b64decode(encoded).decode(), print_document(body))
        self.assertNotIn(body, component)

    def test_all_five_print_entrypoints_use_shared_pipeline(self):
        for page, count in zip(PAGES, (3, 2)):
            source = page.read_text(encoding='utf-8-sig')
            self.assertEqual(source.count('print_component(render_html_with_attachments('), count)
            self.assertNotIn('w.print();w.close()', source)
            body = sample_body(page)
            self.assertIn('PRINT-TEST-01', body)
            self.assertEqual(body.count('<img '), 4)

    def test_ready_gate_and_cancel_retry(self):
        document = print_document('body')
        self.assertIn('await img.decode()', document)
        self.assertIn('await Promise.all', document)
        self.assertNotIn('window.close', document)
        self.assertLess(document.index('await Promise.all'), document.index('button.disabled = false'))


if __name__ == '__main__':
    unittest.main()
