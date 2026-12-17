import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const root = fileURLToPath(new URL("../", import.meta.url));
const out = path.resolve(process.argv[2]);
const frontend = path.join(root, "frontend");
const children = [];
const results = [];
const publicEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
  !key.startsWith("KINTAI_TEST_") && !["SUPABASE_KEY", "SECRET_KEY", "JWT_SECRET_KEY", "DB_PASSWORD"].includes(key)));

function start(name, command, args, env = process.env) {
  const log = fs.openSync(path.join(out, name + ".log"), "wx");
  const worker = spawn(command, args, { cwd: out, env, windowsHide: true, stdio: ["ignore", log, log] });
  fs.closeSync(log);
  children.push(worker);
}

async function until(label, evaluate, seconds = 18) {
  const end = Date.now() + seconds * 1000;
  do {
    try {
      const value = await evaluate();
      if (value) return value;
    } catch {}
    await delay(120);
  } while (Date.now() < end);
  throw new Error("Timed out: " + label);
}

async function port() {
  const socket = net.createServer();
  await new Promise((resolve, reject) => socket.once("error", reject).listen(0, "127.0.0.1", resolve));
  const number = socket.address().port;
  await new Promise(resolve => socket.close(resolve));
  return number;
}

async function connect(url) {
  const socket = new WebSocket(url);
  const pending = new Map();
  let sequence = 0;
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  socket.addEventListener("message", ({ data }) => {
    const response = JSON.parse(data);
    pending.get(response.id)?.(response);
  });
  socket.addEventListener("close", () => {
    for (const settle of pending.values()) settle({ error: true });
  });
  return async (method, params = {}) => {
    const id = ++sequence;
    let timer;
    try {
      const answer = await new Promise((resolve, reject) => {
        timer = setTimeout(() => reject(new Error(method + " timed out")), 12000);
        pending.set(id, resolve);
        socket.send(JSON.stringify({ id, method, params }));
      });
      if (answer.error) throw new Error(method + " failed");
      return answer.result;
    } finally {
      clearTimeout(timer);
      pending.delete(id);
    }
  };
}

async function probe(name, official, check) {
  try {
    const details = await check();
    results.push({ name, official, status: "PASS", details });
  } catch (error) {
    const status = error instanceof UnavailableFixture ? "SKIP" : "FAIL";
    results.push({ name, official, status, reason: String(error.message) });
  }
}

class UnavailableFixture extends Error {}

let cdp;
let version;
const started = new Date().toISOString();
try {
  for (const name of ["app", "components", "lib", "public", "package.json", "tsconfig.json", "next-env.d.ts", "next.config.js"]) {
    const source = path.join(frontend, name);
    if (fs.existsSync(source)) fs.cpSync(source, path.join(out, name), { recursive: true });
  }
  fs.symlinkSync(path.join(frontend, "node_modules"), path.join(out, "node_modules"), "junction");
  const frontPort = await port();
  const front = "http://127.0.0.1:" + frontPort;
  start("flask", process.env.KINTAI_TEST_PYTHON, [
    path.join(root, "scripts/run_attendance_live.py"), "_serve", out, "--browser-port", String(frontPort),
  ]);
  const backendPort = await until("Flask port", () => fs.readFileSync(path.join(out, "backend-port.txt"), "ascii").trim());
  const api = "http://127.0.0.1:" + backendPort;
  const nextEntry = path.join(frontend, "node_modules/next/dist/server/lib/start-server.js");
  const nextConfig = { dir: out, isDev: true, hostname: "127.0.0.1", port: frontPort, allowRetry: false };
  start("next", process.execPath, ["-e", `require(${JSON.stringify(nextEntry)}).startServer(${JSON.stringify(nextConfig)})`],
    { ...publicEnv, NEXT_PUBLIC_API_URL: api, NEXT_TELEMETRY_DISABLED: "1" });
  await until("Next.js login", async () => (await fetch(front, { signal: AbortSignal.timeout(10000) })).ok, 50);
  const profile = path.join(out, "edge-data");
  const edge = path.join(process.env["ProgramFiles(x86)"], "Microsoft/Edge/Application/msedge.exe");
  start("edge", edge, [
    "--headless=new", "--disable-background-networking", "--disable-extensions", "--no-first-run",
    "--no-proxy-server", "--disable-component-update",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
    "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank",
  ], publicEnv);
  const devPort = await until("Edge connection", () => fs.readFileSync(path.join(profile, "DevToolsActivePort"), "utf8").split("\n")[0].trim());
  const dev = "http://127.0.0.1:" + devPort;
  version = await until("Edge version", async () => (await (await fetch(dev + "/json/version")).json()).Browser);
  const pages = await (await fetch(dev + "/json/list")).json();
  cdp = await connect(pages.find(page => page.type === "page").webSocketDebuggerUrl);
  async function evaluate(expression) {
    const answer = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (answer.exceptionDetails) throw new Error("Browser operation failed");
    return answer.result.value;
  }
  async function navigate(route) {
    const response = await cdp("Page.navigate", { url: front + route });
    if (response.errorText) throw new Error("Navigation failed");
  }
  const loginPage = "Boolean(document.querySelector('form input[type=password]'))";
  const post = (route, body) => evaluate(`fetch(${JSON.stringify(api + route)}, {
    method: "POST", credentials: "include", headers: {"Content-Type": "application/json"},
    body: ${JSON.stringify(JSON.stringify(body))}
  }).then(r => r.status)`);
  const get = route => evaluate(`fetch(${JSON.stringify(api + route)}, {credentials:"include"}).then(r => r.status)`);
  await probe("Next.js login page", null, async () => {
    await navigate("/");
    await until("login form", () => evaluate(loginPage));
    return { page: "/", form: "visible" };
  });
  await probe("Flask login required fields", null, async () => {
    assert.equal(await post("/login", {}), 400);
    return { http: 400 };
  });
  await probe("Unauthenticated Flask attendance API", null, async () => {
    assert.equal(await get("/auth/me"), 401);
    assert.equal(await get("/api/attendance/monthly"), 401);
    assert.equal(await post("/api/attendance/monthly", {}), 401);
    assert.equal(await post("/api/attendance/monthly/submit", {}), 401);
    assert.equal(await get("/api/attendance/normal-work-time"), 401);
    return { authMe: 401, read: 401, save: 401, submit: 401, normalWorkTime: 401 };
  });
  await probe("Unauthenticated attendance redirect", null, async () => {
    await navigate("/attendance");
    await until("attendance redirects to login", () => evaluate("location.pathname==='/' && " + loginPage));
    return { destination: "/" };
  });

  if (!process.env.KINTAI_TEST_ATTENDANCE_EMAIL || !process.env.KINTAI_TEST_ATTENDANCE_PASSWORD) {
    results.push({ name: "Settings rejects missing end time and break", official: "WSV-IT-S-005",
      status: "SKIP", reason: "専用Supabaseの勤務実績テストアカウントが設定されていません。" });
  } else {
    await probe("Settings rejects missing end time and break", "WSV-IT-S-005", async () => {
      // Browser-console events and network bodies are intentionally not collected.
      const fill = (selector, value) => evaluate(`(() => {
        const control = document.querySelector(${JSON.stringify(selector)});
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(control, ${JSON.stringify(value)});
        control.dispatchEvent(new Event("input", { bubbles: true }));
      })()`);
      await fill("form input[type=email]", process.env.KINTAI_TEST_ATTENDANCE_EMAIL);
      await fill("form input[type=password]", process.env.KINTAI_TEST_ATTENDANCE_PASSWORD);
      await evaluate("document.querySelector('form button[type=submit]').click()");
      await until("real login", () => evaluate("location.pathname==='/attendance'"));
      await navigate("/NormalWorkTimeSettings");
      const start = 'input[aria-label="1行目 通常出勤時刻"]';
      const end = 'input[aria-label="1行目 通常退勤時刻"]';
      const rest = 'input[aria-label="1行目 休憩時間"]';
      const value = selector => evaluate(`document.querySelector(${JSON.stringify(selector)})?.value`);
      await until("stored normal work time", () => value(start));
      if (await value(start) !== "09:00") {
        throw new UnavailableFixture("正式ケースの通常出勤時刻を満たす専用データが必要です。");
      }
      const before = [await value(end), await value(rest)];
      if (!before.every(Boolean)) {
        throw new UnavailableFixture("終業・休憩のある専用設定が必要です。");
      }
      await fill(end, "");
      await fill(rest, "");
      assert.equal(await value(end), "");
      assert.equal(await value(rest), "");
      await evaluate(`[...document.querySelectorAll("button")].find(b => b.textContent.trim() === "保存").click()`);
      await until("required errors", () => evaluate(`[...document.querySelectorAll('[role="alert"]')].some(el =>
        el.textContent.includes("通常退勤時刻") && el.textContent.includes("休憩時間") && el.textContent.includes("必須"))`));
      assert.equal(await evaluate(`Boolean(document.querySelector('[role="dialog"]'))`), false);
      await navigate("/NormalWorkTimeSettings");
      await until("setting reload", () => value(start));
      assert.deepEqual([await value(end), await value(rest)], before);
      return { authentication: "Flask login and cookie", settings: "unchanged on reload" };
    });
  }
} catch (error) {
  results.push({ name: "Browser environment", official: null, status: "FAIL", reason: String(error.message) });
} finally {
  if (cdp) {
    try { await cdp("Network.clearBrowserCookies"); } catch {}
    try { await cdp("Browser.close"); } catch {}
  }
  for (const worker of children.reverse()) worker.kill();
  const sources = [
    "scripts/attendance_live_browser.mjs", "scripts/run_attendance_live.py",
    "frontend/app/page.tsx", "frontend/app/attendance/ClientPage.tsx", "frontend/app/NormalWorkTimeSettings/ClientPage.tsx",
    "backend/api/login/login.py", "backend/api/attendance/attendance.py", "backend/routes/auth.py",
  ];
  const filesSha256 = Object.fromEntries(sources.map(name => [
    name, createHash("sha256").update(fs.readFileSync(path.join(root, name))).digest("hex"),
  ]));
  fs.writeFileSync(path.join(out, "result.json"), JSON.stringify({
    version, started, finished: new Date().toISOString(), filesSha256, results,
  }, null, 2));
}
process.exitCode = results.some(result => result.status === "FAIL") ? 1 : 0;
