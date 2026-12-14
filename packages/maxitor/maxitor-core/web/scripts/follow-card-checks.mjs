// Both tabs are signed in and following. Compare the rendered overlays in the follower's own iframe.
import assert from "node:assert/strict";

export async function checkCards(leader, follower, index, phone, privateDraft, socket) {
  const content = page => page.frameLocator("iframe.mx-panel-frame").nth(index);
  const lead = content(leader), view = content(follower);
  const pattern = privateDraft ? '[data-room-anchor^="note:"]' : '[data-room-anchor^="revision:"], [data-room-anchor^="users:"], [data-room-anchor^="organization:"]';
  const anchor = lead.locator(pattern).first();
  const key = await anchor.getAttribute("data-room-anchor");
  const local = view.locator('[data-card-source="personal"]');
  const remote = view.locator('[data-card-source="leader"]');
  const own = lead.locator('[data-card-source="personal"]');
  const target = view.locator(`[data-room-anchor="${key}"]`).first();
  async function point(mark, touch) {
    if (!touch) { await mark.hover(); return; }
    const point = await mark.evaluate(node => {
      const box = node.getBoundingClientRect();
      const w = node.ownerDocument.defaultView;
      for (let y = Math.max(1,box.top + 1); y < Math.min(w.innerHeight,box.bottom); y += 8) {
        for (let x = Math.max(1,box.left + 1); x < Math.min(w.innerWidth,box.right); x += 8) {
          const hit = node.ownerDocument.elementFromPoint(x, y);
          if (hit && node.contains(hit) && !hit.closest("button, a, input")) return {x:x-box.left,y:y-box.top};
        }
      }
      return null;
    });
    assert(point, "Expected a visible record on the phone");
    await mark.tap({position:point});
  }
  async function switchCards(frame, on) {
    const toggle = frame.getByRole("button", {name:/^(Show|Hide) cards on hover$/});
    if (!(await toggle.isVisible())) await frame.getByRole("button", {name:"More",exact:true}).click();
    if ((await toggle.getAttribute("aria-pressed") === "true") !== on) await toggle.click();
    const expanded = frame.getByRole("button", {name:"More",exact:true,expanded:true});
    if (await expanded.isVisible()) await expanded.click();
  }
  if (privateDraft) {
    await point(anchor, false);
    await own.waitFor();
    assert.equal(await target.count(), 0);
    const delivery = socket.waitForEvent("framereceived", {predicate: ({payload}) => JSON.parse(payload).type === "follow_state"});
    await follower.evaluate(() => window.dispatchEvent(new Event("focus")));
    const state = JSON.parse((await delivery).payload);
    assert.deepEqual(state.cards, {});
    assert(!JSON.stringify(state).includes(key));
    assert.equal(await remote.count(), 0);
    return;
  }
  for (const [leaderOn, followerOn] of [[true,true], [false,true], [true,false], [false,false]]) {
    await switchCards(lead, leaderOn);
    await switchCards(view, followerOn);
    await point(anchor, false);
    await point(target, phone);
    await own.waitFor({state:leaderOn ? "visible" : "hidden"});
    await local.waitFor({state:followerOn ? "visible" : "hidden"});
    await remote.waitFor({state:leaderOn ? "visible" : "hidden"});
    if (leaderOn) {
      assert((await remote.innerText()).trim().length > "Leader’s card".length);
      if (index === 1) assert.equal(await follower.frameLocator("iframe.mx-panel-frame").first().locator('[data-card-source="leader"]').count(), 0);
    }
  }
  if (index === 1 && new URL(leader.url()).pathname.endsWith("/published")) {
    await switchCards(lead, true);
    const next = lead.getByRole("button", {name:"Next change"});
    const publication = socket.waitForEvent("framereceived", {predicate: ({payload}) => {
      const message = JSON.parse(payload);
      return message.type === "follow_state" && message.cards?.b?.kind === "card";
    }});
    await next.click();
    await lead.getByRole("dialog", {name:/What changed in/}).waitFor();
    const {cards} = JSON.parse((await publication).payload);
    assert.match(cards.b.anchor, /^note:/);
    await remote.waitFor();
    assert.equal(await follower.frameLocator("iframe.mx-panel-frame").first().locator('[data-card-source="leader"]').count(), 0);
  }
  if (process.argv.includes("--revoke-test-admin")) {
    // This opt-in scenario uses an administrator created specifically for the test organization.
    const {origin, pathname} = new URL(leader.url());
    const code = pathname.split("/")[2];
    const response = await leader.request.get(`/api/v1/organizations/${code}/users`);
    assert(response.ok());
    const user = (await response.json()).users.find(row => row.email === process.env.MAXITOR_FOLLOWER_EMAIL);
    assert(user?.is_admin);
    const bind = await leader.request.post("/api/v1/presence/bind", {headers:{origin}, data:{code}});
    assert(bind.ok());
    const headers = {origin,"x-maxitor-tab":(await bind.json()).binding,"x-maxitor-tab-revision":"0"};
    const role = async value => {
      const reply = await leader.request.post("/api/v1/organizations/users/administrator", {headers, data:{code, user_id:user.id, is_admin:value}});
      assert(reply.ok(), "Test role change returned " + reply.status());
    };
    await switchCards(lead, true);
    await point(anchor, false);
    await remote.waitFor();
    await role(false);
    try {
      await remote.waitFor({state:"detached"});
      await follower.getByText("This section is unavailable", {exact:true}).waitFor();
    } finally { await role(true); }
  }
}
