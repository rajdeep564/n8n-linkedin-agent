// Usage: node export.cjs <deck-folder>
// Measures every pages/NN.html in Edge, writes slide-NN.png, carousel.pdf and layout-report.json.
// Exits 1 if any slide fails a layout rule (small text, overlap, clipping, off-canvas, prose budget).
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { PDFDocument } = require('pdf-lib');
const measure = require('./measure.cjs');

async function main(folder) {
  const pagesDir = path.join(folder, 'pages');
  const pages = fs.readdirSync(pagesDir).filter(f => /^\d\d\.html$/.test(f)).sort();
  const report = { slides: {}, pass: true };
  const browser = await chromium.launch({
    executablePath: path.join(process.env['ProgramFiles(x86)'], 'Microsoft/Edge/Application/msedge.exe'),
    headless: true,
    args: ['--disable-background-networking', '--disable-extensions', '--no-first-run', '--allow-file-access-from-files']
  });
  const doc = await PDFDocument.create();
  try {
    const page = await browser.newPage({ viewport: { width: 1080, height: 1350 }, deviceScaleFactor: 1, offline: true });
    for (const file of pages) {
      const n = file.slice(0, 2);
      await page.goto(pathToFileURL(path.join(pagesDir, file)).href, { waitUntil: 'load' });
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      });
      const result = await page.evaluate(measure);
      report.slides[n] = result;
      if (!result.pass) report.pass = false;
      await page.screenshot({ path: path.join(folder, 'slide-' + n + '.png') });
      await page.addStyleTag({ content: '@page{size:810pt 1012.5pt;margin:0}html,body{margin:0;padding:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}' });
      await page.emulateMedia({ media: 'print' });
      const raw = await page.pdf({ preferCSSPageSize: true, printBackground: true, tagged: true });
      const src = await PDFDocument.load(raw);
      const [copied] = await doc.copyPages(src, [0]);
      doc.addPage(copied);
      await page.emulateMedia({ media: 'screen' });
      console.log('Slide', n, result.pass ? 'PASS' : 'FAIL', JSON.stringify(result.errors));
    }
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(folder, 'carousel.pdf'), await doc.save());
  fs.writeFileSync(path.join(folder, 'layout-report.json'), JSON.stringify(report, null, 2) + '\n');
  if (!report.pass) process.exitCode = 1;
}

main(path.resolve(process.argv[2])).catch(e => { console.error(e); process.exitCode = 2; });
