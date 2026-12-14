// Measure the dot in the recipient's own viewport. Camera transforms can differ between panes.
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

export async function checkPointers({ leader, follower, phone, compared, socket }) {
  const received = [];
  const record = ({ payload }) => {
    const frame = JSON.parse(payload);
    if (frame.type === "pointers") received.push(...frame.rows.filter((row) => row.point));
  };
  socket.on("framereceived", record);
  const panel = (page, index) => page.frameLocator("iframe.mx-panel-frame").nth(index);
  try {
    for (const index of compared ? [0, 1] : [0]) {
      const src = panel(leader, index),
        dst = panel(follower, index);
      // The Follow label and the two authorized pointer subscriptions arrive independently.
      await Promise.all([src, dst].map(pane => pane.locator(".mx-peer-layer").waitFor({
        state:"attached", timeout:6500,
      })));
      if (!compared && !phone) {
        for (const [sender, receiver] of [[leader, dst], [follower, src]]) {
          const field = panel(sender, 0).locator(".mx-canvas");
          const bounds = await field.boundingBox();
          const x = 80, y = Math.min(bounds.height - 95, 460);
          assert(await field.evaluate((node, p) => document.elementFromPoint(p.x, p.y) === node, {x,y}));
          await sender.mouse.move(bounds.x + x, bounds.y + y);
          const marker = receiver.locator(".mx-peer-pointer[data-sequence]:visible");
          await marker.waitFor({timeout:6500});
          const coordinates = await marker.evaluate(el => {
            const m = new DOMMatrix(getComputedStyle(el).transform);
            return [m.e,m.f];
          });
          assert.deepEqual(coordinates, [x, y], "Peer misses the canvas background point");
        }
      }
      if (!phone && !compared && new URL(leader.url()).pathname.endsWith("/core/settings/users")) {
        await crossUsers(leader, src, dst, received);
      }
      const candidate = src
        .locator(
          '[data-room-anchor^="revision:"], [data-room-anchor^="users:"], [data-room-anchor^="organization:"]',
        )
        .first();
      const id = await candidate.getAttribute("data-room-anchor");
      const target = dst.locator(`[data-room-anchor="${id}"]`).first();
      const points = await candidate.evaluate((el) => {
        const box = el.getBoundingClientRect(),
          win = el.ownerDocument.defaultView,
          hits = [];
        for (let y = Math.max(2, box.top + 3); y < Math.min(win.innerHeight - 2, box.bottom - 2); y += 9) {
          for (let x = Math.max(2, box.left + 3); x < Math.min(win.innerWidth - 2, box.right - 2); x += 15) {
            const hit = el.ownerDocument.elementFromPoint(x, y);
            if (hit?.closest("[data-room-anchor]") === el && !hit.closest("button,input,a,textarea"))
              hits.push({ x: x - box.left, y: y - box.top });
          }
        }
        return hits.length ? [hits[Math.floor(hits.length * 0.25)], hits[Math.floor(hits.length * 0.5)]] : [];
      });
      assert.equal(points.length, 2, "Expected a visible source anchor");
      if (!phone && !compared) await dst.getByRole("button", { name: "Zoom in", exact: true }).click();
      for (const position of points) {
        received.length = 0;
        const box = await candidate.boundingBox();
        await leader.mouse.move(box.x + position.x, box.y + position.y);
        const pane = compared ? (index === 0 ? "a" : "b") : "one";
        let row;
        for (let i = 0; i < 60 && !row; i++) {
          await delay(80);
          row = received.find((r) => r.point.pane === pane && r.point.anchor === id);
        }
        assert(row, "Missing authorized pointer on " + pane + " for " + id);
        const marker = dst.locator(`.mx-peer-pointer[data-person="${row.id}"]`);
        await marker.waitFor({ state: "attached" });
        await marker.evaluate((el, seq) => new Promise((resolve, reject) => {
          const deadline = performance.now() + 4000;
          function current() {
            if (Number(el.dataset.sequence) >= seq && !el.hidden) return resolve();
            if (performance.now() > deadline) return reject(new Error("Pointer did not reach the target record"));
            requestAnimationFrame(current);
          }
          current();
        }), row.seq);
        const exact = await target.evaluate(
          (el, { id, x, y }) => {
            const dot = el.ownerDocument.querySelector(`.mx-peer-pointer[data-person="${id}"]`);
            const anchor = el.getBoundingClientRect(),
              origin =
                el.closest(".mx-canvas-field")?.getBoundingClientRect() ??
                dot.parentElement.getBoundingClientRect();

            const expected = [
              anchor.left - origin.left + x * anchor.width,
              anchor.top - origin.top + y * anchor.height,
            ];
            const rect = dot.parentElement.getBoundingClientRect();
            const visible =
              expected[0] >= 0 && expected[0] < rect.width && expected[1] >= 0 && expected[1] < rect.height;
            if (!visible) return !dot.hidden && dot.hasAttribute("data-edge");
            // Use the browser's CSS serialization for the reference translation as well.
            const reference = el.ownerDocument.createElement("span");
            reference.style.transform = `translate(${expected[0]}px,${expected[1]}px)`;
            return !dot.hidden && dot.style.transform === reference.style.transform;
          },
          { id: row.id, x: row.point.x, y: row.point.y },
        );
        assert(exact, "The pointer must match its projected anchor coordinates exactly");
        if (compared)
          assert.equal(
            await panel(follower, 1 - index)
              .locator(".mx-peer-pointer:visible")
              .count(),
            0,
          );
      }
    }
  } finally {
    socket.off("framereceived", record);
  }
}

async function crossUsers(leader, source, viewer, received) {
  const frame = await leader.locator("iframe.mx-panel-frame").first().boundingBox();
  const marker = viewer.locator(".mx-peer-pointer:visible");
  await marker.waitFor({timeout:6000});
  const history = await marker.evaluateHandle(node => {
    const removed = [];
    const watcher = new MutationObserver(records => {
      if (records.some(record => record.type === "attributes" && record.target === node ||
          Array.from(record.removedNodes).some(child => child.contains(node)))) removed.push(true);
    });
    watcher.observe(node.ownerDocument.body, {childList:true, subtree:true, attributes:true, attributeFilter:["hidden"]});
    return {removed, watcher};
  });
  async function visit(label, locator, where = "centre") {
    const box = await locator.first().boundingBox();
    assert(box, label);
    const x = Math.floor(box.x + (where === "left" ? -3 : box.width / 2));
    const y = Math.floor(box.y + (where === "top" ? -3 : box.height / 2));
    const local = [x - frame.x, y - frame.y];
    await leader.mouse.move(x, y);
    await viewer.locator("body").evaluate((body, {label, local}) => new Promise((resolve, reject) => {
      const end = performance.now() + 3500;
      function sample() {
        const dot = body.querySelector(".mx-peer-pointer:not([hidden])");
        const rect = dot?.getBoundingClientRect();
        const {innerWidth:width, innerHeight:height} = body.ownerDocument.defaultView;
        if (local[0] >= width) {
          const tip = dot && new DOMMatrix(getComputedStyle(dot).transform);
          if (dot?.hasAttribute("data-edge") && tip.e === width - 20 && dot.innerText.trim()) return resolve();
        } else if (rect && !dot.hasAttribute("data-edge") && rect.x === local[0] && rect.y === local[1]) return resolve();
        if (performance.now() > end) return reject(new Error(label + " expected " + local +
          " received " + (rect ? [rect.x, rect.y] : "no pointer")));
        requestAnimationFrame(sample);
      }
      sample();
    }), {label, local});
  }
  const cell = source.locator(".user-directory th");
  await visit("table padding", cell, "left");
  await visit("table border", cell, "top");
  await visit("column heading", cell);
  await visit("row", source.locator(".user-directory tbody td"));
  await visit("name button", source.locator(".admin-person-link"));
  await visit("search field", source.getByRole("searchbox"));
  await visit("layer tab", source.locator(".mx-layer-pill button"));
  await visit("invite button", source.getByRole("button", {name:"Invite", exact:true}));
  await source.getByRole("button", {name:"Invite", exact:true}).click();
  await viewer.locator('[role="dialog"] [inert] input').first().waitFor();
  await visit("open dialog field", source.getByRole("textbox", {name:"Job title (optional)"}));
  const seq = Number(await marker.getAttribute("data-sequence"));
  await delay(10500);
  assert.equal(await marker.count(), 1, "A stationary pointer must survive the stale report timeout");
  assert(Number(await marker.getAttribute("data-sequence")) > seq);
  assert(received.some(row => row.seq > seq && row.point.anchor === "panel:viewport"));
  assert.deepEqual(await history.evaluate(({removed, watcher}) => { watcher.disconnect(); return removed; }), []);
  await history.dispose();
  await source.getByRole("textbox", {name:"Job title (optional)"}).press("Escape");
  await viewer.locator('[role="dialog"]').waitFor({state:"detached"});
  await leader.mouse.move(frame.x + 2, frame.y - 8);
  await marker.waitFor({state:"detached",timeout:3500});
  console.log("Users pointer crossed table edges, controls and a dialog, stayed visible at rest and cleared on exit");
}
