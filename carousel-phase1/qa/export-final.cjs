// Validate each standalone SVG in the installed Edge, then assemble its vector print pages.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { execFileSync } = require('node:child_process');
const { chromium } = require('playwright');
const { PDFDocument } = require('pdf-lib');
const measure = require('./measure.cjs');

const root = path.resolve(__dirname, '..');
const output = path.join(root, 'output');
const pageNumbers = Array.from({ length: 8 }, (_, i) => String(i + 1).padStart(2, '0'));
const pdfSize = [810, 1012.5]; // 1080 × 1350 CSS px at 96 dpi, in PDF points.

async function loadSlide(page, filename) {
  await page.goto(pathToFileURL(filename).href, { waitUntil: 'load' });
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
}

async function exportFinal() {
  const pending = fs.mkdtempSync(path.join(os.tmpdir(), 'rajdeep-payment-journal-'));
  fs.mkdirSync(output, { recursive: true });
  const report = { brokenControl: null, slides: {}, pdf: null };
  try {
    const browser = await chromium.launch({
      executablePath: path.join(process.env['ProgramFiles(x86)'], 'Microsoft/Edge/Application/msedge.exe'),
      headless: true,
      args: ['--disable-background-networking', '--disable-extensions', '--no-first-run', '--allow-file-access-from-files']
    });
    const doc = await PDFDocument.create();
    doc.setTitle('Webhook retries: charging a customer only once');
    doc.setSubject('Payment Journal · Engineering fieldnotes');
    doc.setAuthor('Rajdeep Sinh Chavda');
    try {
      const page = await browser.newPage({ viewport: { width: 1080, height: 1350 }, deviceScaleFactor: 1, offline: true });
      await loadSlide(page, path.join(__dirname, 'broken.html'));
      const control = await page.evaluate(measure);
      const detected = [...new Set(control.errors.map(e => e.rule))];
      report.brokenControl = {
        expectedFailure: ['min-font', 'text-overlap', 'outside-slide', 'ancestor-clip'].every(rule => detected.includes(rule)),
        detected, errors: control.errors
      };
      if (!report.brokenControl.expectedFailure) throw Error('Broken fixture escaped its expected checks.');
      for (const number of pageNumbers) {
        await loadSlide(page, path.join(root, 'pages', number + '.html'));
        await page.addStyleTag({ content: '@page{size:810pt 1012.5pt;margin:0}html,body{margin:0;padding:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}' });
        await page.emulateMedia({ media: 'print' });
        const result = await page.evaluate(measure);
        report.slides[number] = result;
        console.log('Page', number, result.pass ? 'PASS' : 'FAIL', result.minimumFontPx+'px', result.proseWords+' prose words', JSON.stringify(result.errors));
        if (!result.pass) continue;
        const raw = await page.pdf({ preferCSSPageSize: true, printBackground: true, displayHeaderFooter: false, tagged: true });
        const source = await PDFDocument.load(raw);
        if (source.getPageCount() !== 1) throw Error('Page '+number+' broke into '+source.getPageCount()+' pages.');
        const [printed] = await doc.copyPages(source, [0]);
        const { width, height } = printed.getSize();
        if (Math.abs(width-pdfSize[0]) > 1 || Math.abs(height-pdfSize[1]) > 1) {
          throw Error('Unexpected printed page size '+width+' × '+height);
        }
        // Chromium sometimes rounds the requested paper to its internal print units.
        // Normalize the media box within the sub-point tolerance measured above.
        printed.setMediaBox(0, 0, ...pdfSize);
        printed.setCropBox(0, 0, ...pdfSize);
        doc.addPage(printed);
      }
    } finally {
      await browser.close();
    }
    if (doc.getPageCount() !== 8) throw Error('One or more of the eight slides failed layout checks.');
    const pdfName = 'payment-journal.pdf';
    fs.writeFileSync(path.join(pending, pdfName), await doc.save());
    const python = process.env.JOURNAL_PYTHON || 'python';
    const result = execFileSync(python, ['-B', path.join(__dirname, 'raster-proof.py'), pending], { encoding: 'utf8' });
    report.pdf = JSON.parse(result.trim());
    for (const name of [pdfName, ...pageNumbers.map(n=>'slide-'+n+'.png'), 'contact-sheet.png']) {
      const target = path.join(output, name);
      fs.copyFileSync(path.join(pending, name), target+'.staged');
      fs.renameSync(target+'.staged', target);
    }
    console.log('PASS', report.pdf.pages.length, 'searchable PDF pages rendered independently at 1080 × 1350.');
  } finally {
    fs.writeFileSync(path.join(output, 'layout-report.json'), JSON.stringify(report, null, 2)+'\n');
    const scratch = fs.realpathSync(pending);
    if (path.dirname(scratch) === fs.realpathSync(os.tmpdir()) && path.basename(scratch).startsWith('rajdeep-payment-journal-')) {
      for (const file of fs.readdirSync(scratch)) fs.unlinkSync(path.join(scratch, file));
      fs.rmdirSync(scratch);
    }
  }
}

exportFinal().catch(error => { console.error(error); process.exitCode = 1; });
