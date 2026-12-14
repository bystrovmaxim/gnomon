import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

const panel = (page, side = 0) => page.frameLocator("iframe.mx-panel-frame").nth(side);
const selected = "[data-mx-leader-selection]";
const ring = ".mx-peer-click:not([hidden])";

async function until(test, message) {
  for (let i = 0; i < 100; i++) {
    if (await test()) return;
    await delay(60);
  }
  assert.fail(message);
}

export async function checkAttention({leader, follower, users, phone, compared, stop, leaderName, sockets}) {
  const packets = [];
  sockets.get(follower).on("framereceived", ({payload}) => packets.push(JSON.parse(payload)));
  for (const side of compared ? [0, 1] : [0]) {
    const source = panel(leader, side), viewer = panel(follower, side);
    for (const pane of [source, viewer]) await pane.locator(".mx-peer-layer").waitFor({state:"attached"});
    const anchor = source.locator(users ? '[data-room-anchor^="users:"]' : '[data-room-anchor^="revision:"]').first();
    const key = await anchor.getAttribute("data-room-anchor");
    const peer = viewer.locator(`[data-room-anchor="${key}"]`).first();
    await peer.waitFor();
    if (compared) {
      await anchor.evaluate(el => el.setAttribute("aria-selected", "true"));
      await viewer.locator(selected).waitFor();
      assert.equal(await peer.getAttribute("aria-selected"), null);
      assert.equal(await panel(follower, 1 - side).locator(selected).count(), 0);
      await anchor.evaluate(el => el.setAttribute("aria-selected", "false"));
      await viewer.locator(selected).waitFor({state:"detached"});
      continue;
    }
    if (!users && (key === "revision:0" || process.argv.includes("--private-draft"))) {
      const privateRow = key === "revision:0" ? anchor : source.locator('[data-room-anchor^="note:"]').first();
      const privateKey = await privateRow.getAttribute("data-room-anchor");
      const sent = [];
      sockets.get(leader).on("framesent", ({payload}) => sent.push(JSON.parse(payload)));
      await privateRow.evaluate(el => el.setAttribute("aria-selected", "true"));
      await until(() => sent.some(p => p.shell?.panels?.one?.selection === privateKey), "Missing private selection attempt");
      await privateRow.hover();
      await leader.mouse.down();
      await leader.mouse.up();
      await until(() => packets.some(p => p.shell?.panels), "Missing filtered focus state");
      await delay(300);
      assert(!packets.some(p => p.shell?.panels?.one?.selection === privateKey || p.rows?.some(row => row.point?.anchor === privateKey)));
      assert.equal(await viewer.locator(selected).count(), 0);
      await privateRow.evaluate(el => el.removeAttribute("aria-selected"));
      console.log("A private selection, pointer and click did not reach the follower");
      if (key === "revision:0") continue;
    }
    if (!phone) {
      const recorded = await viewer.locator("body").evaluateHandle(root => {
        const events = [];
        for (const type of ["pointerdown", "click"]) root.addEventListener(type, () => events.push(type), true);
        return events;
      });
      const hit = users ? anchor.locator(".admin-person-link") : anchor;
      await hit.hover();
      const dot = viewer.locator(".mx-peer-pointer[data-sequence]");
      await dot.waitFor();
      await delay(100);
      await leader.mouse.down();
      await viewer.locator(ring).waitFor({state:"attached", timeout:4500});
      const timing = await viewer.locator(ring).evaluate(node => [...node.children].map(child => {
        const {duration, delay} = child.getAnimations()[0].effect.getTiming();
        return [child.offsetWidth, duration, delay];
      }));
      assert.deepEqual(timing, [[44, 700, 0], [44, 580, 120]]);
      assert.equal(await viewer.locator(ring).evaluate(el => el.style.transform), await dot.evaluate(el => el.style.transform));
      await leader.mouse.up();
      await viewer.locator(selected).waitFor({timeout:5000});
      assert.equal(await peer.getAttribute("data-mx-leader-selection"), "");
      const appearance = item => item.evaluate(el => {
        const style = getComputedStyle(el);
        return [style.outline, style.outlineOffset];
      });
      assert.equal(await peer.evaluate(el => getComputedStyle(el).outlineStyle), "solid");
      assert.deepEqual(await appearance(peer), await appearance(anchor));
      await viewer.locator(ring).waitFor({state:"detached",timeout:2200});
      assert.deepEqual(await recorded.jsonValue(), []);
      await recorded.dispose();
      if (users) {
        await source.getByRole("dialog").getByRole("button", {name:"Close", exact:true}).click();
        await viewer.getByRole("dialog").waitFor({state:"detached"});
      }
      await follower.emulateMedia({reducedMotion:"reduce"});
      const canvas = await source.locator(".mx-canvas").boundingBox();
      const x = canvas.x + 20, y = canvas.y + canvas.height - 110;
      await leader.mouse.move(x, y);
      await leader.mouse.down();
      await leader.mouse.move(x+33, y-15, {steps:5});
      await leader.mouse.up();
      await viewer.locator(ring).waitFor({state:"attached", timeout:3000});
      await viewer.locator(ring).waitFor({state:"detached"});
      assert.equal(await peer.getAttribute("data-mx-leader-selection"), "", "Panning must keep the selection");
      await leader.mouse.click(x, y);
      await viewer.locator(selected).waitFor({state:"detached", timeout:5000});
      await viewer.locator(ring).waitFor({state:"attached", timeout:3000});
      assert.deepEqual(await viewer.locator(ring).evaluate(el => [el.getAnimations({subtree:true}).length,
        getComputedStyle(el.firstChild).opacity]), [0,"0.5"]);
      await viewer.locator(ring).waitFor({state:"detached"});
      const countClicks = () => packets.flatMap(p => p.rows ?? []).filter(r => r.click).length;
      const before = countClicks();
      await leader.mouse.click(x, y, {button:"right"});
      await delay(350);
      assert.equal(countClicks(), before);
      console.log("Selection, clearing, stationary primary press, timing, reduced motion and no synthetic events passed");
    }
  }
  if (compared) {
    console.log("Selection and clearing were isolated in both comparison panes");
    return;
  }

  if (!phone) {
    await checkLegends(leader, follower);
    if (!users) await checkBranches(leader, follower, packets);
  }
  await checkNavigation(leader, follower, users, phone, stop, leaderName);
}

async function checkBranches(leader, follower, packets) {
  const branch = page => page.locator('.mx-tree [role="treeitem"][aria-expanded]').first();
  const fold = branch(leader).locator(".mx-node-fold").first();
  const isOpen = async (page, open) => await branch(page).getAttribute("aria-expanded") === String(open);
  assert(await isOpen(leader, true));
  await fold.click();
  await until(() => isOpen(follower, false), "Follower branch did not collapse");
  await fold.click();
  await until(() => isOpen(follower, true), "Follower branch did not expand");
  const trees = packets.filter(p => p.shell?.tree).map(p => p.shell.tree);
  assert(trees.some(t => t.branches.length));
  for (const tree of trees) for (const tag of tree.branches) assert.match(tag, /^[a-f0-9]{24}$/);
  await leader.getByRole("button",{name:"Collapse sidebar"}).click();
  await follower.getByRole("button",{name:"Expand sidebar"}).waitFor();
  await leader.getByRole("button",{name:"Expand sidebar"}).click();
  await until(() => isOpen(follower, true), "Sidebar lost its branch");
  console.log("Leader collapse, expand and sidebar restoration passed");
}

async function checkLegends(leader, follower) {
  const history = leader.locator(".mx-pill").getByRole("button",{name:/Now/}).first();
  await history.click();
  const passive = follower.locator('[role="dialog"][aria-label="Pick a moment"][inert]');
  const button = leader.getByRole("button", {name:"Reading the scale"});
  await button.click();
  await passive.locator(".mx-legend").waitFor();
  await button.click();
  await passive.locator(".mx-legend").waitFor({state:"detached"});
  await history.click();
  await passive.waitFor({state:"detached"});

  // A plain panel disclosure has no Maxitor-specific code on either side.
  for (const page of [follower,leader]) await panel(page).locator("body").evaluate(body => {
    const doc = body.ownerDocument;
    const key = doc.createElement("details");
    key.style.cssText = "position:fixed;top:100px;left:10px;z-index:65;background:white";
    key.innerHTML = "<summary>Legend</summary><div>Local sample</div>";
    body.append(key);
  });
  const summary = panel(leader).locator("details summary");
  const viewer = panel(follower).locator("details");
  await summary.click();
  await until(() => viewer.evaluate(key => !key.open && key.offsetHeight > key.firstElementChild.offsetHeight), "Legend did not open");
  await summary.click();
  await until(() => viewer.evaluate(key => !key.open && key.offsetHeight === key.firstElementChild.offsetHeight), "Legend did not close");
  for (const page of [follower,leader]) await panel(page).locator("details").evaluate(key => {
    key.outerHTML = '<button aria-label="Legend" aria-controls="key" aria-expanded="false">Legend</button><section id="key" hidden>Key</section>';
  });
  const toggle = panel(leader).locator('[aria-controls="key"]');
  const localKey = panel(follower).locator("#key");
  await toggle.evaluate(el => el.setAttribute("aria-expanded", "true"));
  await localKey.waitFor({state:"visible", timeout:3000});
  assert.equal(await localKey.getAttribute("hidden"), "");
  await localKey.evaluate(el => el.setAttribute("data-follow-private", ""));
  await localKey.waitFor({state:"hidden", timeout:3000});
  await localKey.evaluate(el => el.removeAttribute("data-follow-private"));
  await localKey.waitFor({state:"visible", timeout:3000});
  await toggle.evaluate(el => el.setAttribute("aria-expanded", "false"));
  await localKey.waitFor({state:"hidden", timeout:3000});
  console.log("Time-scale, native and ARIA panel legends respected local privacy and opened and closed");
}

async function checkNavigation(leader, follower, users, phone, stop, leaderName) {
  const current = follower.url();
  const message = follower.getByRole("dialog",{name:"Navigation while following"});
  const keep = message.getByRole("button",{name:"Keep following"});
  if (phone) await follower.locator(".mx-burger").click();
  const tree = follower.locator(phone ? ".mx-tree.drawer" : ".mx-tree:not(.drawer)");
  const dest = tree.getByRole("link",{name:users ? "Plugins" : "Published"});
  const href = await dest.getAttribute("href");
  if (!phone) {
    // Modified clicks still reach the link. Cancel just the native new tab in the fixture.
    const intercepted = await dest.evaluate(link => {
      const event = new MouseEvent("click", {bubbles:true, ctrlKey:true, cancelable:true});
      let captured = true;
      link.addEventListener("click", e => { captured = e.defaultPrevented; e.preventDefault(); }, {once:true});
      link.dispatchEvent(event);
      return captured;
    });
    assert(!intercepted);
    assert.equal(await message.count(), 0);
  }
  await dest.click();
  await message.waitFor({timeout:5000});
  assert((await message.innerText()).includes(leaderName));
  assert.equal(follower.url(), current);
  await keep.click();
  assert(await stop.isVisible());
  if (!phone) {
    await tree.getByRole("button",{name:"Back",exact:true}).click();
    await keep.click();
    assert.equal(follower.url(),current);
    if (users) {
      // The browser may cancel the traversal before a navigation commits.
      await follower.evaluate(() => window.history.back());
      await keep.click({timeout:4000});
      await follower.waitForURL(current, {timeout:5000});
      assert(await stop.isVisible());
      await panel(follower).locator("body").evaluate((body, path) => {
        const link = body.ownerDocument.createElement("a");
        link.href = path;
        link.target = "_top";
        body.append(link);
        link.click();
        link.remove();
      }, href);
      await keep.click({timeout:3000});
      assert.equal(follower.url(),current);
      await panel(follower).locator(".mx-layer-pill button").nth(1).click();
      await keep.click();
      assert.equal(follower.url(),current);
    }
  }
  if (phone) await follower.locator(".mx-burger").click();
  else {
    // A different local selection must survive Follow. The shared outline is temporary.
    await panel(follower).locator("[data-room-anchor]").last().evaluate(el => el.setAttribute("aria-selected", "true"));
    if (users) {
      await panel(leader).locator('[data-room-anchor^="users:"]').first().evaluate(el => el.setAttribute("aria-selected", "true"));
      await panel(follower).locator(selected).waitFor({timeout:4000});
    }
  }
  if (!users && !phone) {
    await leader.locator('.mx-tree [role="treeitem"][aria-expanded] .mx-node-fold').first().click();
    await dest.waitFor({state:"hidden", timeout:4000});
    await tree.getByRole("button",{name:"Back",exact:true}).press("Enter");
  } else await dest.press("Enter");
  await message.getByRole("button",{name:"Stop following"}).click();
  await stop.waitFor({state:"hidden"});
  if (!phone) {
    await panel(follower).locator(selected).waitFor({state:"detached", timeout:4000});
    await panel(follower).locator("[data-mx-leader-legend]").waitFor({state:"detached",timeout:4000});
    assert.equal(await panel(follower).locator("[data-room-anchor]").last().getAttribute("aria-selected"), "true");
  }
  if (phone) await follower.locator(".mx-burger").click();
  await dest.waitFor({state:"visible", timeout:4000});
  await dest.click();
  await follower.waitForURL(new URL(href, current).href,{timeout:7500});
  assert.equal(leader.url(),current);
  console.log("Blocked navigation explained, Keep and Stop verified, ordinary navigation restored");
}
