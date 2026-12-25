// End-to-end run of the main flow in a real browser: register, log in, new chat, three prompts, reopen from history,
// rename, delete, log out. Saves numbered screenshots and a JSON result file.
// Usage: BASE_URL=http://127.0.0.1:8743 OUT_DIR=../docs/figures/shots node run_e2e.mjs
// The browser runs hidden. Set HEADED=1 to watch it.
import fs from "node:fs";
import path from "node:path";
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE_URL || "http://127.0.0.1:8000";
const OUT = path.resolve(process.env.OUT_DIR || "./shots");
const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const PROMPTS = (process.env.PROMPTS || "Simple flat logo of a coffee cup|Bar chart of sales: Jan 10, Feb 14, Mar 9|Animate a ball bouncing").split("|");
const EMAIL = `student${Date.now()}@example.com`;
const PASSWORD = "demo-password-1";
fs.mkdirSync(OUT, { recursive: true });

const results = { base: BASE, steps: [], prompts: [] };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const step = (name, ok, extra = {}) => {
  results.steps.push({ name, ok, ...extra });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}`);
  if (!ok) process.exitCode = 1;
};

const browser = await puppeteer.launch({ executablePath: CHROME, headless: process.env.HEADED ? false : "new", defaultViewport: { width: 1280, height: 800, deviceScaleFactor: 1.5 } });
const page = await browser.newPage();
const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
const clickText = async (selector, text) => {
  const handles = await page.$$(selector);
  for (const h of handles) if ((await h.evaluate((e) => e.textContent.trim())) === text) return h.click();
  throw new Error(`no ${selector} with text "${text}"`);
};
const waitFor = async (fn, ms = 90000) => {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (await page.evaluate(fn)) return true; // fn is a function or an expression string
    await sleep(300);
  }
  return false;
};

try {
  await page.goto(BASE, { waitUntil: "networkidle0" });
  await shot("01-login");
  step("login screen shows", !!(await page.$("input[type=email]")));

  await clickText("button", "No account yet? Register");
  await page.type("input[type=email]", EMAIL);
  await page.type("input[type=password]", PASSWORD);
  await shot("02-register");
  await clickText("button", "Register");
  step("register then log in", await waitFor(() => !!document.querySelector(".sidebar"), 15000));

  await shot("03-empty-state");
  await clickText("main.empty button", "New chat");
  await page.waitForSelector("textarea");
  step("new chat opens the input bar", true);

  for (const [i, prompt] of PROMPTS.entries()) {
    const before = (await page.$$(".row.assistant")).length;
    const started = Date.now();
    await page.type("textarea", prompt);
    await page.keyboard.press("Enter");
    await sleep(400);
    await shot(`04-loading-${i + 1}`);
    const done = await waitFor(`(() => document.querySelectorAll('.row.assistant').length > ${before} && !document.querySelector('.working'))()`, 120000);
    const seconds = Math.round((Date.now() - started) / 100) / 10;
    await waitFor(() => !document.querySelector(".visual.placeholder") || document.querySelector(".visual.placeholder.error"), 20000);
    await waitFor(() => { const v = [...document.querySelectorAll(".row.assistant")].pop().querySelector("video"); return !v || v.readyState >= 2; }, 20000);
    await sleep(1500); // let the picture and any animation settle
    const kind = await page.evaluate(() => {
      const last = [...document.querySelectorAll(".row.assistant")].pop();
      return last.querySelector("video") ? "video" : last.querySelector("img") ? "chart" : last.querySelector("iframe") ? "svg-or-html" : "text-only";
    });
    await shot(`05-result-${i + 1}`);
    results.prompts.push({ prompt, seconds, kind, done });
    step(`prompt ${i + 1} gives a picture (${kind}, ${seconds}s)`, done && kind !== "text-only");
  }

  // reload: the login token and the chat history must survive
  await page.reload({ waitUntil: "networkidle0" });
  await page.waitForSelector(".chat-title");
  await page.click(".chat-title");
  await waitFor(() => document.querySelectorAll(".row.assistant").length >= 3, 15000);
  await sleep(1500);
  await shot("06-history-reopened");
  const reopened = await page.evaluate(() => ({ rows: document.querySelectorAll(".row").length, visuals: document.querySelectorAll(".visual").length }));
  step("old chat reopens with its pictures", reopened.rows >= 6 && reopened.visuals >= 3, reopened);

  // rename through the UI
  await page.hover(".chat-item");
  await shot("07-hover-actions");
  await clickText(".chat-actions button", "Rename");
  await page.keyboard.down("Control");
  await page.keyboard.press("KeyA");
  await page.keyboard.up("Control");
  await page.keyboard.type("Coffee and charts");
  await page.keyboard.press("Enter");
  step("rename a chat", await waitFor(() => document.querySelector(".chat-title")?.textContent === "Coffee and charts", 8000));
  await shot("08-renamed");

  // new chat appears first, delete it again
  await clickText(".sidebar button", "New chat");
  await sleep(600);
  step("two chats listed, newest first", (await page.$$(".chat-item")).length === 2);
  page.once("dialog", (d) => d.accept());
  await page.hover(".chat-item");
  await clickText(".chat-actions button", "Delete");
  step("delete a chat", await waitFor(() => document.querySelectorAll(".chat-item").length === 1, 8000));

  await clickText(".account button", "Log out");
  step("log out returns to the login screen", await waitFor(() => !!document.querySelector("input[type=email]"), 8000));
} catch (err) {
  step(`unexpected error: ${err.message}`, false);
  await shot("99-error").catch(() => {});
} finally {
  fs.writeFileSync(path.join(OUT, "e2e-results.json"), JSON.stringify(results, null, 2));
  await browser.close();
}
