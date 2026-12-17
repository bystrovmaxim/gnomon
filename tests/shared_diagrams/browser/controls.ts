/** Compare the installed controls with the viewer's behavior, even when both wheels share a fault. */
import assert from "node:assert/strict";
import { setTimeout as wait } from "node:timers/promises";
import type { FrameLocator, Page } from "playwright";

const paths: Record<string, string> = {
  status: "organization-domain/invitation-core-entity",
  roles: "organization-domain/use-cases",
  events: "organization-domain/events",
  domain: "organization-domain/erd",
  map: "applications/map",
};

export async function openView(page: Page, family: string) {
  const tree = page.locator(".mx-tree-scroll");
  for (const title of family === "map" ? ["Applications"] : ["Domains", "OrganizationDomain"]) {
    const branch = tree.locator("button.mx-node").filter({has: page.getByText(title,{exact:true})});
    await branch.waitFor();
    if (await branch.getAttribute("aria-expanded") === "false") await branch.click();
  }
  const target = paths[family];
  await tree.locator('a.mx-node[href*="/' + target + '"]').click();
  await page.waitForURL(url => url.pathname.endsWith("/" + target));
  const host = await page.locator("iframe.mx-panel-frame").first().elementHandle();
  const drawing = await host.contentFrame();
  assert(drawing);
  await drawing.waitForURL(url => url.pathname.endsWith("/" + target));
}

const dot = ["Dot — left to right", "Dot — top to bottom"];
const folds = ["Collapse all boundaries"];
const hover = ["Hide cards on hover"];
const legend = async (pane: FrameLocator) => {
  const values = pane.locator(".mx-filter-row img");
  assert.equal(await values.count(), 2);
  assert.equal(await values.evaluateAll(list => new Set(list.map(img => img.getAttribute("src"))).size), 2);
};

/** Recorded from the original viewer in One, with the Organization domain selected. */
export async function checkBar(pane: FrameLocator, family: string, all = false) {
  const bar = pane.locator('[data-shell="bar"]');
  const singleHop = all ? [] : ["1-hop"];
  const tools: Record<string, string[]> = {
    status: dot,
    roles: [...dot, "Boundary", ...folds, ...singleHop],
    events: [...dot, "Close every port", ...hover],
    domain: [...dot, "Neato (spring)", "FDP (force)", "Circo (circular)", "Boundary", ...singleHop, ...folds, "Collapse all tables", ...hover],
    map: hover,
  };
  const expected = ["Zoom in", "Zoom out", "Fit to window", ...tools[family]];
  // Read the controls in one snapshot after the page-specific slot has mounted.
  const items = bar.locator("button:visible,input[type=checkbox]");
  await items.nth(expected.length - 1).waitFor({state:"attached"});
  const names = await items.evaluateAll(list => list.map(item =>
    item.getAttribute("aria-label") ?? item.closest("label")?.textContent));
  assert.deepEqual(names,expected,family + " must offer the original toolbar");
  assert.equal(await pane.locator('[data-shell="layers"]').count(),0);
}

export async function checkControls(page: Page, pane: FrameLocator, family: string) {
  const bar = pane.locator('[data-shell="bar"]');
  const canvas = pane.locator(".mx-canvas");
  await checkBar(pane, family);
  await bar.getByRole("button", { name: "Zoom in" }).waitFor();
  await pane.locator(".mx-filter-symbol").first().waitFor({timeout: 3500});
  assert.equal(await pane.getByRole("toolbar").count(), 1, family + " has a second toolbar");
  assert(await pane.locator(".mx-filter-row img").evaluateAll(images => images.every(image =>
    image instanceof HTMLImageElement && image.src.startsWith("data:image/svg+xml") && image.naturalWidth > 0)));
  if (family !== "map") {
    const down = bar.getByRole("button", {name: "Dot — top to bottom"});
    await down.waitFor();
    const zoom = (await bar.getByRole("button", {name: "Zoom in"}).boundingBox())!;
    assert(Math.abs((await down.boundingBox())!.y - zoom.y) < 8, "Layout and zoom must share one row");
  }
  if (family === "events" || family === "domain") {
    const choices = family === "events" ? ["Domains", "Events", "Actions"] : ["Logical", "Physical"];
    const radios = pane.getByRole("radiogroup", {name:family === "events" ? "Start from" : "View",exact:true}).getByRole("radio");
    assert.equal(await radios.count(), choices.length);
    for (const [index, name] of choices.entries()) {
      const radio = radios.nth(index);
      assert.match(await radio.innerText(), new RegExp(name + "\\s*\\d+"));
      await radio.click({trial:true,timeout:2500});
    }
  }
  if (family === "domain" || family === "roles") {
    await pane.locator(".mx-filter-title", {hasText:family === "roles" ? "Elements" : "Kinds"}).click();
    await legend(pane);
    await pane.locator(".mx-filter-title", {hasText:"Domains"}).click();
  }
  if (family === "map") {
    await pane.locator(".mx-filter-title", {hasText:"Node types"}).click();
    const types = pane.locator(".mx-filter-row[role=checkbox]");
    assert.equal(await types.count(), 20);
    assert.equal(await pane.locator(".mx-filter-more").count(),0);
    await types.last().scrollIntoViewIfNeeded();
    await pane.locator(".mx-filter-input").fill("Action");
    assert.deepEqual(await types.allTextContents(), ["Action"]);
    await pane.locator(".mx-filter-input").fill("");
    assert.equal(await types.count(), 20);
    await pane.locator(".mx-filter-title", {hasText:"Domains"}).click();
    await bar.getByText("100%", {exact:true}).waitFor({timeout:3500});
    for (let i=0; i<4; ++i) {
      await bar.getByRole("button", {name:"Zoom in"}).click();
      await wait(300); // Sigma animates each change of scale.
    }
    await canvas.locator("[data-map-node]").first().waitFor({state:"attached"});
  }
  const selector = family === "map" ? "[data-map-node]" : family === "events" ? "[data-box]" : "g.node";
  const wanted: Record<string,string> = {domain:"InvitationCoreEntity", events:"InvitationAcceptedEvent", roles:"AcceptInvitationAction", status:"accepted"};
  // Test the real hit layer. Dispatching mouseenter directly would pass behind WebGL or a covering pill.
  const hit = await canvas.evaluate((root, {selector, match}) => {
    const bounds = root.getBoundingClientRect();
    for (const element of root.querySelectorAll(selector)) {
      const key = element.getAttribute("data-map-node") ?? element.getAttribute("data-box") ?? element.querySelector("title")?.textContent;
      if (!key || (match && !key.includes(match))) continue;
      const b = element.getBoundingClientRect();
      const x = b.x + b.width/2, y = b.y + b.height/2;
      if (x < 170 || y < 110 || x > bounds.right-30 || y > bounds.bottom-60) continue;
      if (element.contains(document.elementFromPoint(x,y))) return {x:x-bounds.x,y:y-bounds.y,key};
    }
  }, {selector, match:wanted[family]});
  assert(hit, family + " has no reachable target");
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x+hit.x,box.y+hit.y);
  const card = pane.locator('[data-card-source="personal"]');
  await card.waitFor({timeout:4000});
  if (family === "roles" || family === "status") {
    assert.match(await card.innerText(), /Accepted|AcceptInvitationAction/);
    assert(await canvas.locator("g.edge").evaluateAll(edges => edges.some(e => Number(getComputedStyle(e).opacity) < 1)));
  } else {
    assert.equal(await card.getAttribute("data-testid"), "element-card");
    if (family === "events") {
      // Both installations share the member's saved field visibility.
      const fields = card.getByTestId("card-field");
      const toggle = card.getByTestId("card-fields-toggle");
      if (await toggle.getAttribute("aria-expanded") === "true") {
        await toggle.click();
        await fields.first().waitFor({state:"hidden"});
      }
      await toggle.click();
      await fields.first().waitFor();
      assert.equal(await fields.count(),5);
      assert.match(await card.innerText(), /AcceptInvitationAction/);
    }
  }
  await page.mouse.move(box.x+box.width-6,box.y+6);
  await card.waitFor({state:"hidden", timeout:3000});
  if (family === "map") {
    await bar.getByRole("button", {name:"Fit to window",exact:true}).click();
    await bar.getByText("100%", {exact:true}).waitFor({timeout:3000});
  }
}

/** The native tree is the navigation. A diagram page never needs another family selector over its own tools. */
export async function checkNavigation(page: Page, pane: FrameLocator, base: string) {
  const address = base + "/organization-domain/erd";
  await page.goto(address);
  await pane.getByTestId("erd-model-logical").waitFor();
  assert.equal(await pane.locator('[data-shell="layers"]').count(),0);
  const branch = page.getByText("OrganizationDomain", {exact:true}).locator("xpath=ancestor::div[@role='treeitem'][1]");
  const leaves = branch.locator("a.mx-node");
  await leaves.first().waitFor();
  assert.deepEqual(await leaves.locator(".mx-node-title").allTextContents(), [
    "Entity domain view","Use case view","Events view","InvitationCoreEntity lifecycle view","UserCoreEntity lifecycle view",
  ]);
  assert.equal(await leaves.locator("svg path").evaluateAll(paths => new Set(paths.map(p => p.getAttribute("d"))).size),4);
  await pane.getByTestId("erd-model-physical").click();
  await pane.getByTestId("erd-model-physical").and(pane.locator('[aria-checked="true"]')).waitFor();
  await pane.getByTestId("erd-model-logical").click();
  await leaves.last().click();
  await page.waitForURL(url => url.pathname.endsWith("/organization-domain/user-core-entity"));
  await pane.locator("g.node[data-room-anchor]").first().waitFor();
  await leaves.filter({hasText:"Events view"}).click();
  await pane.locator('[data-box$="InvitationAcceptedEvent"]').first().hover();
  await pane.getByTestId("card-link").filter({hasText:"AcceptInvitationAction"}).first().click();
  await page.waitForURL(url => url.pathname.endsWith("/organization-domain/use-cases"));
  await pane.locator("g.node").filter({hasText:"AcceptInvitationAction"}).first().waitFor();
  await page.reload();
  await page.locator("a.mx-node.on").filter({hasText:"Use case view"}).waitFor();
  await checkBar(pane,"roles");
  const bar = pane.locator('[data-shell="bar"]');
  await bar.getByRole("button", {name:"Collapse all boundaries"}).click();
  await bar.getByRole("button", {name:"Expand all boundaries"}).click();
  const boundary = bar.getByRole("checkbox",{name:"Boundary"});
  await boundary.click();
  for (const layout of ["Neato (spring)", "FDP (force)", ...dot]) {
    const button = bar.getByRole("button",{name:layout,exact:true});
    await button.click();
    await button.and(bar.locator('[aria-pressed="true"]')).waitFor();
  }
  await boundary.click();
  await checkBar(pane,"roles");
  await page.goto(base + "/applications/use-cases");
  await checkBar(pane,"roles",true);
  const folded = pane.locator("g.node[id^='dc:']");
  const opened = pane.locator("g.cluster[id^='dc:']");
  await bar.getByRole("button",{name:"Collapse all boundaries"}).click();
  const org = pane.getByRole("button",{name:"Expand OrganizationDomain",exact:true});
  await org.waitFor();
  assert.equal(await folded.count(),7);
  await org.click();
  const heading = pane.getByRole("button",{name:"Collapse OrganizationDomain",exact:true});
  await heading.waitFor();
  assert.equal(await opened.count(),1);
  assert.equal(await folded.count(),6);
  await pane.locator("g.node").filter({hasText:"AcceptInvitationAction"}).first().waitFor();
  await heading.click();
  await org.waitFor();
  assert.equal(await folded.count(),7);
  await org.press("Enter");
  await heading.waitFor();
  await heading.press("Space");
  await org.waitFor();
  await bar.getByRole("button",{name:"Expand all boundaries"}).click();
  await heading.waitFor();
  assert.equal(await opened.count(),7);
  assert.equal(await folded.count(),0);
  await page.goto(base + "/applications/erd");
  await checkBar(pane,"domain",true);
  await pane.getByTestId("erd-model-physical").click();
  await bar.getByRole("checkbox",{name:"Boundary"}).waitFor({state:"detached"});
  assert.equal(await bar.getByRole("checkbox",{name:"1-hop"}).count(),0);
  await bar.getByRole("button",{name:"Collapse all tables"}).click();
  await bar.getByRole("button",{name:"Expand all tables"}).click();
}
