"""Read-only, self-contained printing shared by production and demo requests."""
import base64
import io
import re

from PIL import Image, ImageOps


def tiff_pages_html(raw):
    """Expand every TIFF frame in order, without changing the stored original.

    Browsers cannot decode TIFF. Rasterize only the print copy to PNG at up to
    A4/300dpi, retaining readable scans without embedding 600dpi RGB buffers.
    Build the whole attachment first: a bad later frame must not vanish silently.
    """
    pages = []
    with Image.open(io.BytesIO(raw)) as image:
        if image.format != "TIFF":
            raise ValueError("附件不是 TIFF")
        count = image.n_frames
        for index in range(count):
            image.seek(index)
            with ImageOps.exif_transpose(image) as frame:
                frame.thumbnail((2480, 3508), Image.Resampling.LANCZOS)
                if frame.mode in {"RGBA", "LA"} or "transparency" in frame.info:
                    rgba = frame.convert("RGBA")
                    rgb = Image.new("RGB", rgba.size, "white")
                    rgb.paste(rgba, mask=rgba.getchannel("A"))
                    rgba.close()
                else:
                    rgb = frame.convert("RGB")
                with rgb, io.BytesIO() as output:
                    rgb.save(output, format="PNG")
                    encoded = base64.b64encode(output.getvalue()).decode("ascii")
            pages.append(
                '<section class="request-attachment">'
                f'<p style="margin:0 0 2mm;font-size:11px">TIFF 附件：第 {index + 1} / {count} 頁</p>'
                f'<img alt="TIFF 第 {index + 1} 頁" src="data:image/png;base64,{encoded}" '
                'style="max-height:250mm"></section>'
            )
    return "".join(pages)


def attachment_values(value):
    text = str(value or "").strip()
    if not text:
        return []
    if "|" in text:
        return text.split("|")
    # The comma inside a data URI is not an attachment separator.
    return re.split(r",(?=data:)", text) if text.startswith("data:") else text.split(",")


def attachments_html(row, read_excel):
    result = []
    for column in ("帳戶影像Base64", "影像Base64"):
        for value in attachment_values(row.get(column, "")):
            if not value.strip():
                continue
            try:
                value = value.strip()
                if value.startswith("data:"):
                    header, value = value.split(",", 1)
                    if ";base64" not in header:
                        raise ValueError("附件不是 Base64 格式")
                value = re.sub(r"\s+", "", value)
                raw = base64.b64decode(value + "=" * (-len(value) % 4), validate=True)
                if raw.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")):
                    result.append(tiff_pages_html(raw))
                    continue
                if raw.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
                    content = read_excel(io.BytesIO(raw)).to_html(index=False, classes="xls-tbl")
                else:
                    mime = next((mime for signature, mime in (
                        (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8", "image/jpeg"),
                        (b"GIF8", "image/gif"), (b"BM", "image/bmp"),
                    ) if raw.startswith(signature)), None)
                    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
                        mime = "image/webp"
                    if not mime:
                        raise ValueError("無法辨識附件圖片，請重新上傳 PNG 或 JPG")
                    encoded = base64.b64encode(raw).decode("ascii")
                    content = f'<img alt="附件" src="data:{mime};base64,{encoded}">'
                result.append(f'<section class="request-attachment">{content}</section>')
            except Exception:
                result.append('<p data-print-error="true">附件無法解碼或轉換，請回系統確認附件後重新列印。</p>')
    return "".join(result)


def print_document(body):
    """Wait for actual image decoding; never silently print missing attachments."""
    return '''<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<title>請款單列印</title><style>
@page { size: A4; margin: 12mm; }
body { background:white; color:black; margin:0; font-family:sans-serif; }
.print-tools { padding:12px; background:#eef5fa; position:sticky; top:0; }
.request-attachment { break-before:page; padding-top:5mm; }
.request-attachment img { display:block; max-width:100%; max-height:260mm; margin:auto; object-fit:contain; }
.xls-tbl { width:100%; border-collapse:collapse; table-layout:fixed; font-size:11px; }
.xls-tbl th,.xls-tbl td { border:1px solid black; padding:4px; overflow-wrap:anywhere; }
.xls-tbl tr { break-inside:avoid; }
@media print { .print-tools { display:none; } #request-body > div:first-child { padding:12px !important; } }
</style></head><body><div class="print-tools">
<button id="print" disabled>列印／另存 PDF</button> <span id="status">正在載入單據與附件…</span>
</div><main id="request-body">''' + body + '''</main><script>
const button = document.getElementById('print');
const status = document.getElementById('status');
button.onclick = () => window.print();
function imageReady(img) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('圖片載入逾時')), 30000);
    const finish = async () => {
      try {
        if (!img.naturalWidth) throw new Error('圖片載入失敗');
        if (img.decode) await img.decode();
        clearTimeout(timer); resolve();
      } catch (error) { clearTimeout(timer); reject(error); }
    };
    img.onload = finish;
    img.onerror = () => { clearTimeout(timer); reject(new Error('圖片載入失敗')); };
    if (img.complete) finish();
  });
}
(async () => {
  try {
    if (document.querySelector('[data-print-error]')) throw new Error('附件無法轉換');
    await Promise.all(Array.from(document.images, imageReady));
    if (document.fonts) await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    button.disabled = false;
    status.textContent = '單據與附件已載入，可列印或另存 PDF。取消後也可再次按列印。';
    window.focus(); window.print();
  } catch (error) {
    status.textContent = '尚未列印：' + error.message + '。請回系統確認附件或重新開啟列印，避免 PDF 缺漏。';
  }
})();
</script></body></html>'''


def print_component(body):
    # Base64 transports Unicode, backslashes, newlines and </script> safely
    # through Streamlit's component script, without JS string re-escaping.
    encoded = base64.b64encode(print_document(body).encode("utf-8")).decode("ascii")
    return '''<button id="open-print">開啟列印／另存 PDF</button>
<span id="print-message">若未自動開啟，請按此按鈕並允許彈出視窗。</span><script>
function openPrint() {
  const w = window.open('', '_blank');
  if (!w) return;
  const bytes = Uint8Array.from(atob("''' + encoded + '''"), c => c.charCodeAt(0));
  w.document.open();
  w.document.write(new TextDecoder('utf-8').decode(bytes));
  w.document.close();
}
document.getElementById('open-print').onclick = openPrint;
openPrint();
</script>'''
