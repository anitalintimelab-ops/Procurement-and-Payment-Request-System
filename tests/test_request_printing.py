"""No production data or credentials: generated attachment/print regressions."""
import ast
import base64
import io
import json
from pathlib import Path
import unittest

import pandas as pd
from request_printing import attachment_values, attachments_html, print_component, print_document

PAGES = [Path('pages/2_請款單系統.py'), Path('pages/99_測試區-請款單系統.py')]
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j7XcAAAAASUVORK5CYII=')
B64 = base64.b64encode(PNG).decode()


def sample_body(page):
    tree = ast.parse(page.read_text(encoding='utf-8-sig'))
    names = {'render_html', 'render_html_with_attachments', 'parse_req_json'}
    namespace = dict(json=json, pd=pd, attachments_html=attachments_html,
                     safe_str=lambda v: str(v or ''), clean_name=lambda v: str(v or ''),
                     clean_amount=lambda v: int(v or 0), get_fallback_date=lambda row: '2026-12-08',
                     CFO_NAME='Finance')
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef)
                                 and n.name in names], type_ignores=[]), str(page), 'exec'), namespace)
    row = {'單號': 'PRINT-TEST-01', '總金額': 12345, '專案名稱': '列印驗證測試',
           '申請人': 'Test', '請款說明': "測試 O'Brien\n路徑 C:\\receipt", '狀態': '已核准',
           '帳戶影像Base64': 'data:image/png;base64,' + B64,
           '影像Base64': B64 + '|' + B64 + '|' + B64}
    return namespace['render_html_with_attachments'](row)


class PrintTests(unittest.TestCase):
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
