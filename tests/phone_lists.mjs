/* The long lists on a phone, in a real browser: every row is in the page, the
 * later seasons start closed, one tap opens them, and the directory's search
 * finds a referee whose row starts hidden.
 *
 * Usage: node tests/phone_lists.mjs     (needs Playwright)
 */
import { createRequire } from "node:module";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
const { chromium } = createRequire(import.meta.url)("playwright");
const ROOT = path.resolve(import.meta.dirname, "..");
const TYPES = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json" };
let failed = 0;
const ok = (name, pass, detail = "") => {
  console.log((pass ? "ok    " : "FAIL  ") + name + (pass ? "" : "  " + JSON.stringify(detail)));
  if (!pass) failed++;
};
const server = http.createServer((req, res) => {
  const file = path.join(ROOT, decodeURIComponent(req.url.split("?")[0]).replace(/\/$/, "/index.html"));
  if (!file.startsWith(ROOT) || !fs.existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  res.end(fs.readFileSync(file));
});
await new Promise((r) => server.listen(0, r));
const base = "http://localhost:" + server.address().port;
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
await page.route(/^https:/, (r) => r.abort());
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const rows = () => page.evaluate(() => {
  const all = [...document.querySelectorAll("tbody tr")];
  return { all: all.length, shown: all.filter((r) => r.offsetParent).length, y: Math.round(scrollY) };
});

const log = fs.readFileSync(path.join(ROOT, "referee/aaron-smith/games/index.html"), "utf8");
const games = Number(log.match(/: ([\d,]+) games on record/)[1].replace(",", ""));
await page.goto(base + "/referee/aaron-smith/games/");
let now = await rows();
const newest = Number((await page.locator(".fold-btn").first().textContent()).match(/\((\d+) games/)[1]);
ok("game log: every game is in the page", now.all === games, [now, games]);
ok("game log: only the newest season is open", now.shown === newest, [now, newest]);
await page.locator(".fold-btn").nth(4).click();
const before = await rows();
ok("one tap opens a season", before.shown > newest, before);
await page.locator("td.crew a:visible").last().click();
await page.waitForURL(/referee\/[^/]+\/index/);
await page.goBack();
await page.waitForTimeout(400);
const after = await rows();
ok("Back: same season open, same place", after.shown === before.shown && after.y > 500, [before, after]);
ok("game log: no sideways scrolling", await page.evaluate(() => document.documentElement.scrollWidth) === 390);

await page.goto(base + "/");
now = await rows();
ok("front page: every referee is in the page, the list closed", now.all > 160 && now.shown === 0, now);
await page.fill("#ref-search", "scott foster");
ok("the search finds a referee whose row was hidden", (await rows()).shown === 1 &&
  await page.locator("tr.ref-row:visible a", { hasText: "Scott Foster" }).count() === 1);
await page.fill("#ref-search", "");
ok("an emptied search closes the list again", (await rows()).shown === 0);
await page.setViewportSize({ width: 1280, height: 900 });
await page.goto(base + "/referee/aaron-smith/games/");
now = await rows();
ok("desktop shows every row, as before", now.shown === now.all && await page.locator(".fold-btn").count() === 0, now);
ok("no script errors", errors.length === 0, errors);
await browser.close();
server.close();
process.exit(failed ? 1 : 0);
