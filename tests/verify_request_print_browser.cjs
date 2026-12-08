// Run with bundled Node/Playwright and PYTHON_EXE. Synthetic data only.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs');
const assert = require('assert');
const path = require('path');
const python = process.env.PYTHON_EXE;
const fixtures = JSON.parse(execFileSync(python, ['-c', `
import sys, json, io, base64
sys.path.insert(0, 'tests')
import test_request_printing as t
from PIL import Image, ImageDraw
image = Image.new('RGB', (600, 240), '#dceef8')
ImageDraw.Draw(image).text((40, 100), 'SYNTHETIC RECEIPT - PRINT TEST ONLY', fill='black')
stream = io.BytesIO(); image.save(stream, format='PNG')
t.B64 = base64.b64encode(stream.getvalue()).decode()
print(json.dumps([t.print_component(t.sample_body(page)) for page in t.PAGES] +
 [t.print_component('<h1>FORM WITHOUT ATTACHMENTS</h1>'),
  t.print_component('<h1>BROKEN</h1><img src="data:image/png;base64,aW52YWxpZA==">')]))
`], { encoding: 'utf8', env: {...process.env, PYTHONIOENCODING: 'utf-8'} }));

(async () => {
  const out = path.resolve('tmp/print-qa');
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true});
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => {
      window.__prints = 0;
      window.print = () => { window.__prints++; };
      const original = HTMLImageElement.prototype.decode;
      HTMLImageElement.prototype.decode = async function () {
        await new Promise(resolve => setTimeout(resolve, 1600));
        return original.call(this);
      };
    });
    for (let i = 0; i < fixtures.length; i++) {
      const launcher = await context.newPage();
      const popupPromise = launcher.waitForEvent('popup');
      // Match Streamlit's sandboxed component popup permissions as well.
      await launcher.setContent('<iframe sandbox="allow-scripts allow-same-origin allow-popups allow-modals allow-popups-to-escape-sandbox"></iframe>');
      await launcher.locator('iframe').evaluate((frame, markup) => frame.srcdoc = markup, fixtures[i]);
      const popup = await popupPromise;
      await popup.waitForSelector('#print');
      if (i === 3) {
        await popup.waitForFunction(() => document.querySelector('#status').textContent.includes('尚未列印'));
        assert.equal(await popup.evaluate(() => window.__prints), 0);
        assert(await popup.locator('#print').isDisabled());
      } else {
        if (i < 2) {
          assert.equal(await popup.evaluate(() => window.__prints), 0, 'must not print before delayed decode');
          assert(await popup.locator('#print').isDisabled());
        }
        await popup.waitForFunction(() => window.__prints === 1);
        if (i < 2) {
          assert.equal(await popup.locator('img').count(), 4);
          assert(await popup.evaluate(() => [...document.images].every(img => img.naturalWidth === 600)));
          assert((await popup.locator('body').innerText()).includes('PRINT-TEST-01'));
          await popup.pdf({path: path.join(out, `${i === 0 ? 'production' : 'demo'}.pdf`), format: 'A4', printBackground: true, preferCSSPageSize: true});
          await popup.screenshot({path: path.join(out, `${i}-preview.png`), fullPage: true});
        }
        await popup.locator('#print').click();
        assert.equal(await popup.evaluate(() => window.__prints), 2, 'cancel/retry remains available');
        assert(!popup.isClosed());
      }
      await popup.close(); await launcher.close();
    }
    // Popup blocking still offers an explicit user-gesture retry button.
    const blocked = await context.newPage();
    await blocked.addInitScript(() => window.open = () => null);
    await blocked.goto('about:blank');
    await blocked.setContent(fixtures[0]);
    assert(await blocked.locator('#open-print').isVisible());
    await blocked.close();
    console.log('PASS: production/demo PDF, 4 decoded attachments each, delayed decode gate, retry, no attachments, broken image guard, popup fallback');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
