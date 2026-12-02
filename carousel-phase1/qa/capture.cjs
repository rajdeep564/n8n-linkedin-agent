const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const measure = require('./measure.cjs');

async function main() {
  const root = path.resolve(__dirname,'..');
  const browser = await chromium.launch({
    executablePath: path.join(process.env['ProgramFiles(x86)'],'Microsoft','Edge','Application','msedge.exe'),
    headless:true, args:['--disable-background-networking','--no-first-run','--allow-file-access-from-files']
  });
  const page = await browser.newPage({viewport:{width:1080,height:1350},deviceScaleFactor:1,offline:true});
  const reports = {};
  try {
    for (const name of ['broken','a1','a4','b1','b4','c1','c4']) {
      const folder = name==='broken'?__dirname:path.join(root,'previews');
      await page.goto(pathToFileURL(path.join(folder,name+'.html')).href);
      await page.evaluate(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});
      const report=await page.evaluate(measure);
      if(name!=='broken' && report.loadedUsedWebFonts.length<3){
        report.errors.push({rule:'font-load',detail:'Missing a required local font face'});
        report.pass=false;
      }
      await page.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
      reports[name]=report;
      console.log(name,report.pass?'PASS':'FAIL',report.size,report.minimumFontPx+'px',report.proseWords+' prose words',JSON.stringify(report.errors));
    }
  } finally {await browser.close();}
  fs.writeFileSync(path.join(__dirname,'edge-report.json'),JSON.stringify(reports,null,2)+'\n');
  const brokenRules = new Set(reports.broken.errors.map(e=>e.rule));
  if (!['min-font','text-overlap','outside-slide','ancestor-clip'].every(rule=>brokenRules.has(rule)) ||
      Object.entries(reports).some(([name,r])=>name!=='broken'&&!r.pass)) process.exitCode=1;
}
main().catch(error=>{console.error(error);process.exitCode=1});
