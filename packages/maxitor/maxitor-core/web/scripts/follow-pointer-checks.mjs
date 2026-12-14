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
        const error = await target.evaluate(
          (el, { id, x, y }) => {
            const dot = el.ownerDocument.querySelector(`.mx-peer-pointer[data-person="${id}"]`);
            const anchor = el.getBoundingClientRect(),
              origin =
                el.closest(".mx-canvas-field")?.getBoundingClientRect() ??
                dot.parentElement.getBoundingClientRect();
            const transform = new DOMMatrix(getComputedStyle(dot).transform);
            const expected = [
              anchor.left - origin.left + x * anchor.width,
              anchor.top - origin.top + y * anchor.height,
            ];
            const rect = dot.parentElement.getBoundingClientRect();
            const visible =
              expected[0] >= 0 && expected[0] < rect.width && expected[1] >= 0 && expected[1] < rect.height;
            return visible
              ? Math.max(Math.abs(expected[0] - transform.e), Math.abs(expected[1] - transform.f))
              : dot.hidden
                ? 0
                : Infinity;
          },
          { id: row.id, x: row.point.x, y: row.point.y },
        );
        assert(error < 2, "Recipient cursor misses its anchor by " + error + " px");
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
