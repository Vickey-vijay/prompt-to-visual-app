// Builds one picture that shows the results of all ten demo prompts. Usage: node contact_sheet.mjs <results.json> <files_dir> <out.png>
import fs from "node:fs";
import path from "node:path";
import puppeteer from "puppeteer-core";

const [resultsFile, filesDir, outFile] = process.argv.slice(2);
const rows = JSON.parse(fs.readFileSync(resultsFile, "utf8")).rows;
const cells = rows.map((r) => {
  const p = path.join(filesDir, r.file ?? "");
  let inner = '<div class="miss">no picture</div>';
  if (r.file && fs.existsSync(p)) {
    if (r.type === "chart") inner = `<img src="data:image/png;base64,${fs.readFileSync(p).toString("base64")}">`;
    else if (r.type === "svg") inner = fs.readFileSync(p, "utf8").replace("<svg", '<svg style="width:100%;height:100%"');
    else inner = `<iframe sandbox srcdoc="${fs.readFileSync(p, "utf8").replace(/"/g, "&quot;")}"></iframe>`;
  }
  return `<figure><div class="pic">${inner}</div><figcaption><b>${r.n}.</b> ${r.prompt} <i>(${r.type}, ${r.seconds}s)</i></figcaption></figure>`;
});
const html = `<html><body style="margin:0;background:#fff;font-family:Segoe UI,sans-serif"><style>
.g{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;padding:16px;width:1700px}figure{margin:0}.pic{height:260px;border:1px solid #c9d1d3;display:flex;align-items:center;justify-content:center;overflow:hidden;background:#fff}
.pic img{max-width:100%;max-height:100%}figcaption{font-size:13px;margin-top:5px;color:#1d2327;min-height:48px}.miss{color:#a3361f}</style><div class="g">${cells.join("")}</div></body></html>`;
const browser = await puppeteer.launch({ executablePath: process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", defaultViewport: { width: 1740, height: 700, deviceScaleFactor: 1.2 } });
const page = await browser.newPage();
await page.setContent(html, { waitUntil: "load" });
await new Promise((r) => setTimeout(r, 1200));
await (await page.$(".g")).screenshot({ path: outFile });
await browser.close();
console.log("wrote", outFile);
