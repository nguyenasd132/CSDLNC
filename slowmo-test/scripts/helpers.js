const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

const SCRIPTS_DIR = __dirname;
const SLOWMO_ROOT = path.resolve(SCRIPTS_DIR, '..');
const REPO_ROOT = path.resolve(SLOWMO_ROOT, '..');
const VIDEOS_DIR = path.join(SLOWMO_ROOT, 'videos');
const SCREENSHOTS_DIR = path.join(SLOWMO_ROOT, 'screenshots');
const STOREFRONT_URL = process.env.TECHCORE_STOREFRONT_URL || 'http://127.0.0.1:8080';
const ADMIN_URL = process.env.TECHCORE_ADMIN_URL || process.env.TECHCORE_URL || 'http://127.0.0.1:8081';
const BASE_URL = ADMIN_URL;

fs.mkdirSync(VIDEOS_DIR, { recursive: true });
fs.mkdirSync(SCREENSHOTS_DIR, { recursive: true });

function dockerExec(cmd, timeoutMs = 60000) {
  return execSync(`colima ssh -- ${cmd}`, {
    encoding: 'utf8',
    timeout: timeoutMs,
    stdio: ['pipe', 'pipe', 'pipe'],
  }).trim();
}

function psqlQuery(container, sql) {
  return execSync(
    `colima ssh -- docker exec -i ${container} psql -U postgres -d techcore -X -A -F " | "`,
    {
      input: sql,
      encoding: 'utf8',
      timeout: 30000,
      stdio: ['pipe', 'pipe', 'pipe'],
    }
  ).trim();
}

async function apiJson(method, urlPath, body = null, token = null) {
  const headers = {};
  if (body !== null && body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const resp = await fetch(`${BASE_URL}${urlPath}`, {
    method,
    headers,
    body: body !== null && body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await resp.text();
  let data = null;
  try {
    data = JSON.parse(text);
  } catch {
    data = text;
  }
  return { status: resp.status, ok: resp.ok, data };
}

function toLocator(page, target) {
  return typeof target === 'string' ? page.locator(target) : target;
}

async function highlightElement(page, target, durationMs = 400) {
  const loc = toLocator(page, target).first();
  await loc.waitFor({ state: 'visible', timeout: 15000 });
  await loc.scrollIntoViewIfNeeded();
  await loc.evaluate((el) => {
    el.dataset.__origOutline = el.style.outline || '';
    el.dataset.__origShadow = el.style.boxShadow || '';
    el.dataset.__origTransition = el.style.transition || '';
    el.style.transition = 'outline 0.15s ease, box-shadow 0.15s ease';
    el.style.outline = '3px solid #C81E2B';
    el.style.outlineOffset = '2px';
    el.style.boxShadow = '0 0 0 6px rgba(200, 30, 43, 0.28)';
  });
  await page.waitForTimeout(durationMs);
  await loc.evaluate((el) => {
    el.style.outline = el.dataset.__origOutline || '';
    el.style.boxShadow = el.dataset.__origShadow || '';
    el.style.transition = el.dataset.__origTransition || '';
    el.style.outlineOffset = '';
  }).catch(() => {});
  return loc;
}

async function hlClick(page, target) {
  const loc = await highlightElement(page, target, 400);
  await loc.click();
}

async function hlFill(page, target, value) {
  const loc = await highlightElement(page, target, 400);
  await loc.fill(String(value));
}

async function hlSelect(page, target, value) {
  const loc = await highlightElement(page, target, 400);
  await loc.selectOption(String(value));
}

async function pauseResult(page, ms = 1200) {
  await page.waitForTimeout(ms);
}

async function launchSlowMoSession(chromium) {
  const browser = await chromium.launch({
    headless: false,
    slowMo: 800,
    args: ['--window-size=1280,760'],
  });
  const context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    recordVideo: {
      dir: VIDEOS_DIR,
      size: { width: 1280, height: 720 },
    },
  });
  const page = await context.newPage();
  return { browser, context, page };
}

async function saveVideoAndClose(page, context, browser, targetFilename) {
  const video = page.video();
  const targetPath = path.join(VIDEOS_DIR, targetFilename);
  if (fs.existsSync(targetPath)) fs.unlinkSync(targetPath);
  await page.close();
  await context.close();
  if (video) {
    const rawPath = await video.path();
    fs.renameSync(rawPath, targetPath);
  }
  await browser.close();
  const stat = fs.statSync(targetPath);
  const sizeMB = Number((stat.size / (1024 * 1024)).toFixed(2));
  if (sizeMB >= 50) {
    throw new Error(`Video ${targetFilename} exceeds 50MB limit (${sizeMB} MB)`);
  }
  console.log(`  [VIDEO] Saved ${targetFilename} (${sizeMB} MB)`);
  return { filename: targetFilename, sizeBytes: stat.size, sizeMB };
}

async function staffLoginUI(page, email, password) {
  await page.locator('#gate-identifier').waitFor({ state: 'visible', timeout: 15000 });
  await hlFill(page, '#gate-identifier', email);
  await hlFill(page, '#gate-password', password);
  await hlClick(page, '#gate-submit-btn');
  await page.locator('#app').waitFor({ state: 'visible', timeout: 15000 });
  await pauseResult(page, 1200);
}

async function staffLogoutUI(page) {
  await hlClick(page, '#staff-logout-btn');
  await page.locator('#auth-gate').waitFor({ state: 'visible', timeout: 15000 });
  await pauseResult(page, 1200);
}

async function renderTerminalProofPng(chromium, title, subtitle, blocks, outFilename) {
  const esc = (s) =>
    String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  const blocksHtml = blocks
    .map(
      (b) => `
      <div class="block">
        <div class="cmd">$ ${esc(b.cmd)}</div>
        <pre class="out">${esc(b.out)}</pre>
      </div>`
    )
    .join('');
  const html = `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0; padding: 28px 34px; width: 1280px; min-height: 720px;
      background: #0F172A; color: #E2E8F0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    .hdr {
      display: flex; justify-content: space-between; align-items: center;
      border-bottom: 2px solid #C81E2B; padding-bottom: 12px; margin-bottom: 18px;
    }
    .title { font-size: 20px; font-weight: 700; color: #FFFFFF; }
    .sub { font-size: 13px; color: #94A3B8; margin-top: 3px; }
    .pill {
      background: #15803D; color: #FFFFFF; font-size: 12px; font-weight: 700;
      padding: 5px 12px; border-radius: 999px; letter-spacing: 0.03em;
    }
    .block {
      background: #020617; border: 1px solid #334155; border-left: 4px solid #C81E2B;
      border-radius: 10px; padding: 12px 16px; margin-bottom: 14px;
    }
    .cmd {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12.5px; color: #38BDF8; font-weight: 600; margin-bottom: 6px;
    }
    .out {
      margin: 0; font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px; line-height: 1.48; color: #86EFAC; white-space: pre-wrap;
    }
  </style>
</head>
<body>
  <div class="hdr">
    <div>
      <div class="title">${esc(title)}</div>
      <div class="sub">${esc(subtitle)}</div>
    </div>
    <div class="pill">VERIFIED LIVE OUTPUT</div>
  </div>
  ${blocksHtml}
</body>
</html>`;

  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.setContent(html, { waitUntil: 'load' });
  const outPath = path.join(SCREENSHOTS_DIR, outFilename);
  await page.screenshot({ path: outPath, fullPage: true });
  await browser.close();
  console.log(`  [PROOF PNG] ${outFilename}`);
  return outPath;
}

module.exports = {
  BASE_URL,
  STOREFRONT_URL,
  ADMIN_URL,
  REPO_ROOT,
  SLOWMO_ROOT,
  VIDEOS_DIR,
  SCREENSHOTS_DIR,
  SCRIPTS_DIR,
  dockerExec,
  psqlQuery,
  apiJson,
  hlClick,
  hlFill,
  hlSelect,
  highlightElement,
  pauseResult,
  launchSlowMoSession,
  saveVideoAndClose,
  staffLoginUI,
  staffLogoutUI,
  renderTerminalProofPng,
};
