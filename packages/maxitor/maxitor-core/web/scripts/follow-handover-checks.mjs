// Called with two different signed-in browser contexts on a populated administration or Notes page.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

export async function checkHandover({leader, follower, phone, users, choose, card, sockets, compared}) {
  const marker = "Unsent hand-over " + randomUUID();
  const frame = leader.frameLocator("iframe.mx-panel-frame").last();
  const openEditor = frame.getByRole("button", {name: users ? "Invite" : "New note", exact:true});
  const input = frame.getByRole("textbox", {name: users ? "Job title (optional)" : "The note's text"});
  const address = new URL(leader.url());
  const leaked = [];
  for (const page of [leader, follower]) {
    for (const event of ["framesent", "framereceived"]) {
      let parts = [];
      sockets.get(page).on(event, ({payload}) => {
        const message = JSON.parse(String(payload));
        if (message.type === "preview") {
          if (message.part === 0) parts = [];
          parts.push(message.data);
          if (!message.complete) return;
          message.previews = JSON.parse(Buffer.from(parts.join(""), "base64").toString());
          payload = JSON.stringify(message.previews);
        }
        if (!String(payload).includes(marker)) return;
        const note = message.previews?.one;
        if (!users && note?.title === "New note" && note.fields.some(field => field.value === marker)
            && ((page === leader && event === "framesent" && message.type === "preview")
              || (page === follower && event === "framereceived" && message.type === "follow_state"))) return;
        const preview = Object.values(message.cards ?? {}).some(card =>
          card.kind === "dialog" && card.anchor === "dialog:invite" && card.fields?.jobTitle === marker);
        if (!users || !preview || !["view","follow_state"].includes(message.type)) leaked.push(event);
      });
    }
    page.on("request", req => { if (req.postData()?.includes(marker)) leaked.push(req.method()); });
  }
  const panels = await leader.locator("iframe.mx-panel-frame").elementHandles();
  for (const panel of panels) {
    const child = await panel.contentFrame();
    await child.evaluate(() => {
      window.addEventListener("message", event => {
        if (event.origin === location.origin && event.source === parent && event.data?.type === "panel.tab") {
          window.lastCheckedMode = {readOnly:event.data.context.readOnly, revision:event.data.context.revision};
        }
      });
    });
  }
  if (!compared) {
    await openEditor.click();
    await input.fill(marker);
  }
  await choose();
  await card.getByRole("button", {name:"Follow", exact:true}).click();
  if (phone) await follower.getByRole("button", {name:/Following .* · actions/}).click();
  const take = follower.getByRole("button", {name:"Take lead", exact:true});
  if (process.argv.includes("--legacy")) {
    await take.waitFor();
    assert(await take.isDisabled());
    assert.equal(await input.inputValue(), marker);
    return;
  }
  let command;
  const socket = sockets.get(follower);
  socket.on("framesent", ({payload}) => {
    const sent = JSON.parse(String(payload));
    if (sent.type === "take_lead") command = sent;
  });
  const acknowledgement = socket.waitForEvent("framereceived", ({payload}) => {
    const result = JSON.parse(String(payload));
    return command && result.type === "follow_result" && result.request_id === command.request_id;
  });
  await take.click({timeout:10000});
  const reply = JSON.parse(String((await acknowledgement).payload));
  assert.equal(reply.status, "ok");
  assert.equal(reply.revision, command.revision + 1);
  console.log(`take_lead at revision ${command.revision} returned ${reply.status}, revision ${reply.revision}`);
  await leader.getByRole("status").filter({hasText:"took the lead"}).waitFor();
  assert.equal(await leader.getByRole("status").filter({hasText:"took the lead"}).count(), 1);
  const cooldown = leader.getByRole("button", {name:/Take lead \([123]s\)/});
  assert(await cooldown.isDisabled(), "The previous leader can see the hand-over cooldown");
  if (compared) {
    assert.equal(panels.length, 2);
    const revisions = [];
    for (const panel of panels) {
      const child = await panel.contentFrame();
      await child.waitForFunction(() => window.lastCheckedMode?.readOnly);
      revisions.push(await child.evaluate(() => window.lastCheckedMode.revision));
    }
    assert(revisions[0] > 0);
    assert.equal(revisions[0], revisions[1]);
  } else {
    await input.waitFor({state:"hidden"});
    if (phone) await follower.getByRole("button", {name:"The organization's tree"}).click();
    const away = follower.getByRole("link", {name: users ? "Organization" : "Published", exact:true}).filter({visible:true}).first();
    await away.click();
    await leader.waitForURL(url => url.pathname.endsWith(users ? "/organization" : "/published"));
  }
  await leader.getByRole("button", {name:"Stop", exact:true}).click();
  await leader.getByRole("dialog", {name:"Stop following?"}).getByRole("button", {name:"Stop following", exact:true}).click();
  await leader.getByRole("button", {name:"Stop", exact:true}).waitFor({state:"hidden"});
  if (!compared) {
    await leader.getByRole("link", {name:users ? "Users" : "Draft", exact:true}).filter({visible:true}).first().click();
    await leader.waitForURL(url => url.pathname === address.pathname);
    if (users) await openEditor.click();
    await input.waitFor();
    assert.equal(await input.inputValue(), marker);
    assert.equal(await follower.getByText(marker, {exact:true}).count(), 0);
  }
  assert.deepEqual(leaked, [], "The draft must never be submitted or delivered outside the authorized form preview");
}
