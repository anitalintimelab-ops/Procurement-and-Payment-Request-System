// Use after prepare_tiff_print_qa.py. All rendering stays local/offline.
const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const crypto = require('crypto');

(async () => {
  const root = path.resolve('tmp/tiff-print-qa');
  const expected = JSON.parse(fs.readFileSync(path.join(root, 'expected.json'), 'utf8'));
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const context = await browser.newContext({offline:true});
    await context.addInitScript(() => {window.__prints = 0; window.print = () => window.__prints++;});
    for (const name of ['production', 'demo']) {
      const page = await context.newPage();
      const popupPromise = page.waitForEvent('popup');
      await page.setContent('<iframe sandbox="allow-scripts allow-same-origin allow-popups allow-modals allow-popups-to-escape-sandbox"></iframe>');
      await page.locator('iframe').evaluate((frame, content) => frame.srcdoc = content,
        fs.readFileSync(path.join(root, name + '.html'), 'utf8'));
      const popup = await popupPromise;
      await popup.waitForFunction(() => window.__prints === 1, null, {timeout:60000});
      assert(await popup.locator('#print').isEnabled());
      assert.equal(await popup.locator('img').count(), expected.image_count);
      assert(await popup.evaluate(() => [...document.images].every(img => img.complete && img.naturalWidth > 0)));
      assert((await popup.locator('body').innerText()).includes(expected.request_id));
      assert.equal(await popup.locator('[data-print-error]').count(), 0);
      await popup.pdf({path:path.join(root, name + '.pdf'), format:'A4', preferCSSPageSize:true, printBackground:true});
      await popup.locator('#print').click();
      assert.equal(await popup.evaluate(() => window.__prints), 2);
      console.log(name, 'PASS: decoded images=', expected.image_count, 'print/retry ready');
      await popup.close(); await page.close();
    }
    for (const [file, hash] of Object.entries(expected.source_hashes)) {
      assert.equal(crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'), hash,
        'Source database must remain unchanged');
    }
    console.log('PASS: source database SHA256 unchanged');
  } finally {await browser.close();}
})().catch(error => {console.error(error); process.exit(1);});
