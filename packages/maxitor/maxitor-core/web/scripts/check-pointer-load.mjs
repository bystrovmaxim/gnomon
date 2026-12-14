// Authenticated clients and a real Chromium observer on the dedicated loopback fixture.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { setTimeout as delay } from "node:timers/promises";
import { chromium } from "playwright";

const WebSocket = createRequire(import.meta.url)("next/dist/compiled/ws");
const [count, movers, duration = 120, warm = 30] = process.argv.slice(2).map(Number);
assert(count >= 2 && count <= 1000 && movers > 0 && movers <= count && duration > 0 && warm >= 0);
const origin = "http://localhost:3077",
  code = "pointer-load",
  pagePath = "/core/settings/organization";
const accounts = JSON.parse(readFileSync(process.env.MAXITOR_LOAD_ACCOUNTS));
const clients = [];
let closed = 0,
  measuring = false,
  bytes = 0,
  sends = 0,
  browserSends = 0;
// Playwright's headless Chromium has a 60 Hz compositor on the Mac benchmark machine.
const browser = await chromium.launch({ channel: process.env.MAXITOR_CHROME_CHANNEL });
const percentile = (values, p) =>
  values.length ? [...values].sort((a, b) => a - b)[Math.ceil(values.length * p) - 1] : null;
async function post(path, data, cookie) {
  const response = await fetch(origin + "/api/v1/" + path, {
    method: "POST",
    headers: {
      origin,
      "content-type": "application/json",
      ...(cookie ? { cookie } : {}),
    },
    body: JSON.stringify(data),
  });
  assert(response.ok, path + " returned " + response.status);
  return response.json();
}
async function login(account) {
  return (await post("sign-in/password", { email: account.email, password: account.password })).session_token;
}
async function browserPage(account, monitor = true) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await context.addCookies([
    {
      name: "__Host-maxitor_session",
      value: await login(account),
      url: "https://localhost:3077",
      secure: true,
      httpOnly: true,
    },
  ]);
  const page = await context.newPage();
  page.on("websocket", (ws) => {
    if (!monitor || !ws.url().endsWith("/presence")) return;
    ws.on("close", () => {
      if (measuring) closed++;
    });
    ws.on("framesent", ({ payload }) => {
      if (measuring && String(payload).startsWith('{"type":"pointer"')) browserSends++;
    });
    ws.on("framereceived", ({ payload }) => {
      if (measuring) bytes += Buffer.byteLength(payload);
    });
  });
  await page.goto(origin + "/w/" + code + pagePath);
  const canvas = page
    .frameLocator("iframe.mx-panel-frame")
    .locator('[data-room-anchor="organization:pointer-load"]');
  await canvas.waitFor({ timeout: 20000 });
  const accept = page.getByRole("button", { name: "Accept", exact: true });
  if (await accept.isVisible()) await accept.click();
  return { page, canvas, context };
}
async function connect(account) {
  const cookie = "__Host-maxitor_session=" + (await login(account));
  const { binding } = await post("presence/bind", { code }, cookie);
  const socket = new WebSocket("ws://localhost:3077/api/v1/organizations/pointer-load/presence", {
    origin,
    headers: { cookie },
    perMessageDeflate: false,
  });
  const tab = { socket, epoch: 0, revision: 0, serial: 0, attached: false, outcome: null, frames: 0 };
  clients.push(tab);
  const send = (obj) => socket.send(JSON.stringify(obj));
  tab.view = () =>
    send({ type: "view", page: pagePath, view: 1, active: false, collaboration: true, pointers: true });
  tab.follow = (revision) =>
    send({ type: "follow", request_id: "benchmark-start", revision, target: accounts[0].person });
  tab.move = (time, step) => {
    if (!tab.epoch || socket.readyState !== WebSocket.OPEN || socket.bufferedAmount > 4096) return;
    send({
      type: "pointer",
      view: 1,
      epoch: tab.epoch,
      seq: time,
      point: {
        pane: "one",
        anchor: "organization:pointer-load",
        x: 0.25 + (step % 80) / 200,
        y: 0.32,
      },
    });
    if (measuring) sends++;
  };
  socket.on("error", (error) => {
    tab.error = error.message;
  });
  socket.on("close", (code) => {
    tab.closed = code;
    if (measuring) closed++;
  });
  socket.on("message", (raw) => {
    if (measuring) bytes += raw.byteLength;
    if (raw.subarray(0, 18).toString().startsWith('{"type":"pointers"')) {
      if (measuring) tab.frames++;
      return;
    }
    const m = JSON.parse(raw);
    if (m.type === "ready") send({ type: "attach", version: 1, binding });
    if (m.type === "attached") {
      tab.attached = true;
      tab.view();
    }
    if (m.type === "follow_state") {
      tab.state = { leader: m.leader, blocked: m.blocked, view: m.view, readable: m.readable };
      tab.epoch = m.pointer_epoch;
      tab.revision = m.revision;
      tab.serial++;
    }
    if (m.type === "pointer_reset") tab.epoch = 0;
    if (tab.steady && m.type === "following_changed") tab.view();
    if (m.type === "follow_result") tab.outcome = m;
    if (m.type === "error") tab.error = m.error || m.detail || "protocol error";
  });
  await until(() => tab.serial || tab.error || tab.closed, "initial view");
  assert(tab.serial, JSON.stringify(tab.error ?? tab.closed));
  return tab;
}
async function until(check, label, timeout = 30000) {
  const end = Date.now() + timeout;
  while (!check()) {
    assert(Date.now() < end, "timeout: " + label);
    await delay(10);
  }
}
async function run() {
  const { page, canvas } = await browserPage(accounts[0]);
  let revision;
  for (let start = 1; start < count; start += 8) {
    const tabs = await Promise.all(accounts.slice(start, Math.min(count, start + 8)).map(connect));
    for (const tab of tabs) {
      tab.follow(revision ?? tab.revision);
      await until(() => tab.outcome || tab.closed, "follow");
      assert.equal(tab.outcome?.status, "ok");
      revision = tab.outcome.revision;
    }
  }
  for (let i = 0; i < clients.length; i += 16) {
    const tabs = clients.slice(i, i + 16);
    tabs.forEach((t) => t.view());
    for (let attempt = 0; attempt < 6 && tabs.some((t) => !t.epoch); attempt++) {
      await delay(250);
      for (const t of tabs) if (!t.epoch && !t.closed) t.view();
    }
    assert(
      tabs.every((t) => t.epoch),
      "Subscription at " +
        i +
        ": " +
        JSON.stringify(tabs.filter((t) => !t.epoch).map((t) => [t.closed, t.error, t.state, t.revision])),
    );
  }
  clients.forEach((t) => {
    t.steady = true;
  });
  const synthetic = clients.slice(0, Math.min(count - 1, movers));
  const box = await canvas.boundingBox();
  assert(box && box.width > 0);
  let step = 0,
    mousePending = false;
  let nextView = 0;
  const readTimer = setInterval(() => {
    for (let i = 0; i < Math.ceil(clients.length / 150); i++) {
      const client = clients[nextView++ % clients.length];
      if (client.socket.readyState === WebSocket.OPEN) client.view();
    }
  }, 100);
  let nextTick = performance.now(),
    timer;
  function tick() {
    const time = Date.now();
    synthetic.forEach((t) => t.move(time, step));
    if (movers === count && !mousePending) {
      mousePending = true;
      page.mouse
        .move(box.x + box.width * (0.25 + (step % 80) / 200), box.y + box.height * 0.32)
        .catch(() => {})
        .finally(() => {
          mousePending = false;
        });
    }
    step++;
    nextTick += 50;
    if (nextTick < performance.now()) nextTick = performance.now();
    timer = setTimeout(tick, Math.max(0, nextTick - performance.now()));
  }
  tick();
  try {
    const peer = page.frameLocator("iframe.mx-panel-frame").locator(".mx-peer-pointer[data-sequence]").first();
    await peer.waitFor({ timeout: 20000 });
    console.error("Joined", count, "clients; warming up for", warm, "seconds");
    await delay(warm * 1000);
    const windows = process.argv.includes("--hold") ? [duration, 600] : [duration];
    for (const seconds of windows) {
      bytes = 0;
      sends = 0;
      closed = 0;
      browserSends = 0;
      clients.forEach((t) => {
        t.frames = 0;
      });
      const started = Date.now() / 1000;
      measuring = true;
      const metrics = await canvas.evaluate(
        (el, ms) =>
          new Promise((resolve) => {
            const doc = el.ownerDocument,
              end = performance.now() + ms;
            const latency = [],
              intervals = [],
              seen = new Map();
            let previous = performance.now();
            function frame(now) {
              intervals.push(now - previous);
              previous = now;
              for (const node of doc.querySelectorAll(".mx-peer-pointer[data-sequence]:not([hidden])")) {
                const seq = Number(node.dataset.sequence);
                if (seen.get(node.dataset.person) === seq) continue;
                seen.set(node.dataset.person, seq);
                latency.push(Date.now() - seq);
              }
              if (now < end) requestAnimationFrame(frame);
              else resolve({ latency, intervals, people: seen.size });
            }
            requestAnimationFrame(frame);
          }),
        seconds * 1000,
      );
      measuring = false;
      const ended = Date.now() / 1000;
      const series = readFileSync(process.env.MAXITOR_QUEUE_LOG, "utf8")
        .trim()
        .split("\n")
        .map(JSON.parse)
        .filter((s) => s.time >= started && s.time <= ended);
      assert(series.length >= seconds * 0.9, "Missing out-of-band queue samples");
      const result = {
        accepted: series.at(-1).accepted - series[0].accepted,
        replaced: series.at(-1).replaced - series[0].replaced,
        browser: browser.version(),
        channel: process.env.MAXITOR_CHROME_CHANNEL ?? "chromium-headless-shell",
        count,
        movers,
        warm,
        duration: seconds,
        started,
        ended,
        closed,
        bytes,
        sends,
        browserSends,
        paints: metrics.latency.length,
        paintedPeople: metrics.people,
        frameP95: percentile(metrics.intervals, 0.95),
        latencyP95: percentile(metrics.latency, 0.95),
        receivingTabs: clients.filter((t) => t.frames).length,
        cpuP95: percentile(
          series.map((s) => s.cpu),
          0.95,
        ),
        rssMax: Math.max(...series.map((s) => s.rss)),
        series: series.map((s) => [s.time, s.channels, s.pending, s.queued, s.max_queue]),
      };
      const saturation = seconds === windows.at(-1) && process.argv.includes("--saturation");
      console.log(JSON.stringify(result));
      if (saturation) {
        assert.equal(count, 1000);
        const extra = await browserPage(accounts[1000], false);
        const notice = extra.page.getByText("Collaborative viewing is temporarily unavailable", { exact: true });
        await notice.waitFor();
        const controls = extra.page.frameLocator("iframe.mx-panel-frame");
        await controls.getByRole("button", { name: "Zoom in", exact: true }).click();
        await controls.getByRole("button", { name: "Edit", exact: true }).click();
        await controls.getByRole("dialog").waitFor();
        await extra.page.keyboard.press("Escape");
        const delivered = clients[0].frames;
        measuring = true;
        await until(() => clients[0].frames > delivered, "admitted clients continue under saturation");
        measuring = false;
        clients.at(-1).socket.close();
        await notice.waitFor({ state: "hidden", timeout: 45000 });
        await extra.page
          .getByRole("button", { name: "More people on this page" })
          .filter({ visible: true })
          .waitFor({ timeout: 30000 });
        console.log(
          JSON.stringify({
            saturation: "ordinary edit dialog and zoom, existing traffic, automatic admission after release",
          }),
        );
        await extra.context.close();
      }
      assert.equal(result.paintedPeople, synthetic.length);
      assert.equal(result.receivingTabs, count - 1);
      assert.equal(result.closed, 0);
      if (result.frameP95 > 33 || result.latencyP95 > 200) process.exitCode = 1;
      assert(series.every((s) => s.channels === count && s.pending <= movers && s.max_queue <= 256));
      assert(result.sends + result.browserSends >= seconds * movers * 19, "Offered load below 95% of nominal");
    }
  } finally {
    clearTimeout(timer);
    clearInterval(readTimer);
  }
}
try {
  await run();
} finally {
  for (const t of clients) t.socket.terminate();
  await browser.close();
}
