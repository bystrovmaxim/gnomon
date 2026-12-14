// Reload the entire document, including its panel, without issuing another Follow.
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

const attachments = new WeakMap();
export async function watchReload(page) {
  const state = {bindings:[], starts:0};
  attachments.set(page, state);
  page.on("websocket", socket => {
    if (!new URL(socket.url()).pathname.endsWith("/presence")) return;
    socket.on("framesent", ({payload}) => {
      const frame = JSON.parse(payload);
      if (frame.type === "attach") state.bindings.push(frame.binding);
      if (frame.type === "follow" && frame.target) state.starts++;
    });
  });
  await page.addInitScript(() => {
    if (parent === window) {
      addEventListener("message", ({origin, source, data}) => {
        if (origin === location.origin && source && data?.type === "panel.camera") source.canvasReported = true;
      });
      return;
    }
    window.followModes = [];
    window.cameraBeforeCanvas = false;
    addEventListener("message", ({origin, source, data}) => {
      if (origin !== location.origin || source !== parent) return;
      if (data?.type === "panel.tab") window.followModes.push(data.context.readOnly);
      if (data?.type === "panel.applyCamera" && !window.canvasReported) window.cameraBeforeCanvas = true;
    });
  });
}

export async function checkReload({leader, follower, users, phone, compared, stop, leaderName, pane, read, move, expectFrame}) {
  const panel = (page, i = 0) => page.frameLocator("iframe.mx-panel-frame").nth(i);
  const sides = compared ? [0,1] : [0];
  const following = async () => {
    await stop.waitFor({timeout:6000});
    for (const side of sides) {
      await panel(follower, side).locator(".mx-peer-layer").waitFor({state:"attached", timeout:6000});
      const modes = await panel(follower, side).locator("body").evaluate(() => window.followModes);
      assert.equal(modes.at(-1), true);
      assert.equal(attachments.get(follower).starts, 1, "A reload must not issue a new Follow command");
    }
  };
  const pan = async () => {
    for (const side of sides) {
      const from = pane(leader, side), to = pane(follower, side);
      const before = await read(from);
      await move(from, "ArrowRight");
      const frame = await read(from);
      assert.notDeepEqual(before, frame);
      await expectFrame(to, frame);
    }
  };
  const refresh = async page => {
    const {bindings} = attachments.get(page);
    const original = bindings.at(-1);
    assert(original);
    const count = bindings.length;
    await page.reload({waitUntil:"domcontentloaded"});
    await pane(page, 0).waitFor({timeout:10000});
    for (let i = 0; i < 80 && bindings.length === count; i++) await delay(50);
    assert(bindings.length > count, "The reloaded document did not attach");
    assert(bindings.at(-1) === original, "F5 replaced the participating tab binding");
  };
  await following();
  await pan();
  const frames = await Promise.all(sides.map(i => read(pane(leader, i))));
  await refresh(follower);
  await following();
  for (const i of sides) {
    await expectFrame(pane(follower, i), frames[i]);
    assert.equal(await panel(follower, i).locator("body").evaluate(() => window.cameraBeforeCanvas), false,
      "The restored frame must wait for this document's canvas, even if its shell already reported a card");
    assert.deepEqual([...new Set(await panel(follower, i).locator("body").evaluate(() => window.followModes))], [true],
      "The reloaded follower exposed a writable interval");
  }
  await pan();
  console.log("Follower reload preserved the live camera and continuous read-only mode");
  await refresh(leader);
  await following();
  await pan();
  await panel(leader).getByRole("button", {name:"Zoom in", exact:true}).click();
  await expectFrame(pane(follower, 0), await read(pane(leader, 0)));
  await Promise.all([refresh(leader), refresh(follower)]);
  await following();
  await pan();
  console.log("Leader and simultaneous reloads kept live pan and zoom");
  if (!phone && users && !compared) {
    const popup = follower.waitForEvent("popup");
    await follower.evaluate(() => { window.open(location.href); });
    const other = await popup;
    try {
      for (const again of [false, true]) {
        if (again) await other.reload();
        await panel(other).getByRole("button", {name:"Invite", exact:true}).waitFor({timeout:6000});
        await other.getByRole("button", {name:"View " + leaderName, exact:true}).waitFor({timeout:6000});
        assert.equal(await other.locator(".mx-follow-status, .mx-follow-mobile").count(), 0);
      }
    } finally {
      await other.close();
    }
    await follower.bringToFront();
    await pan();
    await panel(leader).getByRole("radio", {name:/^History/}).click();
    await follower.waitForURL(url => url.searchParams.get("tab") === "history", {timeout:6000});
    await refresh(follower);
    await following();
    await panel(leader).getByRole("radio", {name:/^Users/}).click();
    await follower.waitForURL(url => !url.searchParams.has("tab"), {timeout:6000});
    await pan();
    console.log("A copied tab stayed independent, and History and Users followed across reload");
  }
  await stop.click();
  if (phone) await follower.getByRole("dialog", {name:"Following " + leaderName}).getByRole("button",{name:"Stop following"}).click();
  await follower.getByRole("button", {name:"Stop following", exact:true}).click();
  await stop.waitFor({state:"hidden"});
  await follower.reload();
  await pane(follower, 0).waitFor();
  await follower.locator(".mx-person").first().waitFor({timeout:6000});
  assert.equal(await stop.count(), 0);
  assert.equal(attachments.get(follower).starts, 1);
  console.log("Stop followed by F5 stayed independent");
}
