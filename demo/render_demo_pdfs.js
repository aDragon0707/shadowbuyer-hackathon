const { chromium } = require('playwright');
const path = require('path');

const root = 'F:\\booking\\03_Commercialization\\Demo_Package';

const jobs = [
  {
    input: 'ShadowBuyer_Executive_Summary_2026.html',
    output: 'ShadowBuyer_Executive_Summary_2026.pdf',
    format: 'A4',
    landscape: false,
  },
  {
    input: 'ShadowBuyer_Executive_Summary_EN_2026.html',
    output: 'ShadowBuyer_Executive_Summary_EN_2026.pdf',
    format: 'A4',
    landscape: false,
  },
  {
    input: 'Sample_Audit_Report_Rate_Parity_Verification.html',
    output: 'Sample_Audit_Report_Rate_Parity_Verification.pdf',
    format: 'A4',
    landscape: true,
  },
];

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  });
  try {
    for (const job of jobs) {
      const page = await browser.newPage();
      const inputPath = path.join(root, job.input);
      const outputPath = path.join(root, job.output);
      await page.goto('file:///' + inputPath.replace(/\\/g, '/'), { waitUntil: 'networkidle' });
      await page.pdf({
        path: outputPath,
        format: job.format,
        landscape: job.landscape,
        printBackground: true,
        margin: { top: '0', right: '0', bottom: '0', left: '0' },
      });
      await page.close();
      console.log(outputPath);
    }
  } finally {
    await browser.close();
  }
})();
