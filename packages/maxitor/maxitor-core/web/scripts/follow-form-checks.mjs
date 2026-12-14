import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

async function expectValue(field, value) {
  await field.waitFor({timeout:8000});
  for (let attempt = 0; attempt < 80; attempt++) {
    if (await field.inputValue() === value) return;
    await delay(100);
  }
  assert.fail("The passive field did not receive the expected value of length " + value.length);
}

// Move over the real control after the pixel comparisons so the remote name
// and glyph can be tested separately from the document they intentionally cover.
async function expectEditorPointer(source, viewer) {
  if (process.argv.includes("--phone")) return;
  await source.hover();
  await viewer.evaluate(control => new Promise((resolve, reject) => {
    const deadline = performance.now() + 5000;
    function check() {
      const marker = control.ownerDocument.querySelector(".mx-peer-pointer[data-sequence]:not([hidden])");
      const point = marker?.getBoundingClientRect();
      const field = control.getBoundingClientRect();
      if (point && !marker.hasAttribute("data-edge") && getComputedStyle(marker).pointerEvents === "none" &&
          point.left >= field.left && point.left < field.right && point.top >= field.top && point.top < field.bottom) {
        return resolve();
      }
      if (performance.now() >= deadline) return reject(new Error("Missing peer pointer over the passive editor"));
      requestAnimationFrame(check);
    }
    check();
  }));
}

async function geometry(dialog, controls) {
  return dialog.evaluate((root, selector) => [root, ...root.querySelectorAll(selector)].map(node => {
    const {x, y, width, height} = node.getBoundingClientRect();
    return [x, y, width, height, node.scrollLeft, node.scrollTop, node.disabled ?? false];
  }), controls);
}

export async function expectGeometry(source, mirror, controls = "textarea, input, button") {
  const expected = await geometry(source, controls);
  for (let attempt = 0; attempt < 40; attempt++) {
    if (JSON.stringify(await geometry(mirror, controls)) === JSON.stringify(expected)) return;
    await delay(100);
  }
  assert.deepEqual(await geometry(mirror, controls), expected);
}

export async function checkForms(leader, follower, content, sockets) {
  const source = content(leader);
  const viewer = content(follower);
  const writes = [];
  const payloads = [];
  follower.on("request", request => {
    if (request.url().includes("/p/notes/api/") && !["GET", "HEAD"].includes(request.method())) writes.push(request.method());
  });
  let parts = [];
  sockets.get(leader).on("framesent", ({payload}) => {
    const frame = JSON.parse(String(payload));
    if (frame.type !== "preview") return;
    assert(Buffer.byteLength(payload) <= 4096);
    if (!frame.part) parts = [];
    parts.push(frame.data);
    if (frame.complete) payloads.push(Buffer.from(parts.join(""), "base64").toString());
  });
  if (new URL(leader.url()).pathname.endsWith("/core/settings/plugins")) {
    await checkPluginInput(source, viewer, leader, follower, payloads);
    return;
  }
  await source.getByRole("button", {name:"New note", exact:true}).click({timeout:8000});
  const dialog = source.getByRole("dialog", {name:"New note"});
  const mirror = viewer.locator('[role="dialog"][data-follow-preview][aria-label="New note"]');
  const input = dialog.locator("textarea");
  const preview = mirror.locator("textarea");
  const pixels = process.argv.includes("--pixels");
  async function editing(state, value) {
    await expectValue(preview, value);
    await expectGeometry(dialog, mirror);
    const paint = el => {
      const style = getComputedStyle(el);
      return [style.outline, style.boxShadow, style.willChange];
    };
    const expected = await input.evaluate(paint);
    assert.notEqual(expected[1], "none", "The author must still have a visible focus ring");
    assert.deepEqual(await preview.evaluate(paint), expected);
    assert(await input.evaluate(el => !el.readOnly && el === el.ownerDocument.activeElement));
    assert(await preview.evaluate(el => el.readOnly && !!el.closest("[inert]") && el !== el.ownerDocument.activeElement));
    assert.equal(await mirror.innerText(), await dialog.innerText());
    if (pixels) await expectPixels(dialog, mirror, state);
  }
  // Public captions can arrive after the first frame of a legacy plugin.
  await expectValue(preview, "");
  const text = await dialog.innerText();
  for (let attempt = 0; attempt < 40 && await mirror.innerText() !== text; attempt++) await delay(100);
  await editing("focused, empty", "");
  await input.pressSequentially("П");
  await editing("first character", "П");
  await input.pressSequentially("ривет", {delay:65});
  await editing("typing", "Привет");
  await input.press("Enter");
  await input.pressSequentially("мир");
  await editing("line break", "Привет\nмир");
  const original = leader.viewportSize();
  await leader.setViewportSize({width:1020,height:610});
  await editing("resize", "Привет\nмир");
  await leader.setViewportSize(original);
  await editing("restore size", "Привет\nмир");
  const long = "Я😀".repeat(5000);
  await input.fill(long);
  await editing("10,000 characters", long);
  await input.evaluate(element => { element.scrollTop = 75; });
  assert.equal(await input.evaluate(element => element.scrollTop), 75);
  await editing("scroll", long);
  await input.fill("");
  await editing("clear", "");
  await input.fill("Привет");
  await editing("retype", "Привет");
  await input.evaluate(el => el.blur());
  await preview.evaluate(el => new Promise((resolve, reject) => {
    const start = performance.now();
    function check() {
      if (getComputedStyle(el).boxShadow === "none") return resolve();
      if (performance.now() - start > 4000) return reject(new Error("Focus ring did not clear"));
      requestAnimationFrame(check);
    }
    check();
  }));
  assert.equal(await input.evaluate(el => getComputedStyle(el).boxShadow), "none");
  if (pixels) await expectPixels(dialog, mirror, "after blur");
  await expectEditorPointer(input, preview);
  await dialog.getByRole("button", {name:"Cancel"}).click();
  await mirror.waitFor({state:"detached", timeout:8000});

  // Exercise the ordinary DOM contract with a second dialog unknown to the plugin and to the core.
  await source.locator("body").evaluate(body => {
    const doc = body.ownerDocument;
    const dialog = doc.createElement("dialog");
    dialog.setAttribute("aria-label", "Example");
    for (const [label, type, autocomplete] of [["Subject","text","off"],["Private","password","off"],
      ["Confirm","text","one-time-code"],["PIN","text","off"],["Prefilled","text","off"]]) {
      const input = doc.createElement("input");
      input.setAttribute("aria-label", label);
      input.type = type;
      input.autocomplete = autocomplete;
      if (label === "Prefilled") input.value = "hidden-fixture";
      dialog.append(input);
    }
    body.append(dialog);
    dialog.showModal();
  });
  const example = source.locator('dialog[aria-label="Example"]');
  for (const label of ["Private","Confirm","PIN"]) {
    await example.locator('[aria-label="' + label + '"]').fill("hidden-fixture");
  }
  await example.locator('[aria-label="Subject"]').fill("Allowed field");
  const reflected = viewer.locator('[data-follow-preview][aria-label="Example"]');
  await expectValue(reflected.locator("input"), "Allowed field");
  assert.equal(await reflected.locator("input").count(), 1);
  assert(payloads.some(text => text.includes("Allowed field")));
  assert(payloads.every(text => !text.includes("hidden-fixture")));
  await expectStack(example, reflected, viewer, payloads);
  await example.evaluate(node => node.remove());
  await reflected.waitFor({state:"detached", timeout:8000});
  await checkCustomWindow(source, viewer, payloads);
  await leader.locator("button.mx-avatar").click();
  await leader.getByRole("button", {name:/^Invite to /}).click();
  const invite = leader.locator('.mx-dialog input[aria-label="Job title (optional)"]');
  const passive = follower.locator('.mx-dialog [inert] input[aria-label="Job title (optional)"]');
  await invite.fill("From the profile menu");
  await expectValue(passive, "From the profile menu");
  // The observer must not inherit the sender's administrator switch or invitation log.
  await expectGeometry(leader.locator(".mx-dialog"), follower.locator(".mx-dialog"), 'input:not([type=checkbox]), .ft button');
  assert.equal(await follower.locator(".mx-dialog .dsec").count(), 0);
  assert(payloads.some(text => JSON.parse(text).one?.layout?.version === 1));
  assert(payloads.some(text => JSON.parse(text).one?.layout?.boxes.filter(b => b.parent === undefined).length === 2));
  await invite.fill("");
  await expectValue(passive, "");
  await invite.press("Escape");
  await passive.waitFor({state:"detached"});
  if (pixels) {
    await source.getByRole("button", {name:"New note", exact:true}).click();
    // The plugin retains the cancelled draft. A new prefilled field is private until emptied.
    await mirror.waitFor({timeout:8000});
    assert.equal(await input.inputValue(), "Привет");
    assert.equal(await preview.count(), 0);
    await input.fill("");
    await editing("reopen", "");
    await input.fill("Unsaved");
    await editing("after reopen", "Unsaved");
    await input.evaluate(el => el.setSelectionRange(2, 5));
    await follower.getByRole("button", {name:"Stop", exact:true}).click();
    await follower.getByRole("button", {name:"Stop following", exact:true}).click();
    await mirror.waitFor({state:"detached", timeout:8000});
    await source.locator("[data-mx-window-editor]").waitFor({state:"detached", timeout:8000});
    assert.deepEqual(await input.evaluate(el => [el.value, el.selectionStart, el.selectionEnd,
      el === el.ownerDocument.activeElement, getComputedStyle(el).willChange, getComputedStyle(el).outlineStyle]),
      ["Unsaved", 2, 5, true, "auto", "auto"]);
    await dialog.getByRole("button", {name:"Cancel"}).click();
  }
  assert.deepEqual(writes, []);
  console.log("New note, typing, 10,000 characters, clear, close, unregistered dialog, secret exclusion and zero viewer writes passed");
}

async function checkPluginInput(source, viewer, leader, follower, payloads) {
  const dialog = source.locator('[role="dialog"][aria-label="Plugin settings"]');
  const mirror = viewer.locator('[role="dialog"][aria-label="Plugin settings"]');
  const url = "Package URL", digest = "SHA-256 of the wheel";
  const editor = dialog.getByRole("textbox", {name:url});
  const hash = dialog.getByRole("textbox", {name:digest});
  const field = label => mirror.locator('[inert] input[aria-label="' + label + '"]');
  const release = "pkg:github/example/demo@v1?file=demo.whl";
  const checksum = "0123456789abcdef".repeat(4);
  await source.getByRole("button", {name:"Add a private plugin"}).click({timeout:8000});
  await field(url).waitFor({timeout:8000});
  const events = await viewer.locator("body").evaluateHandle(body => {
    const recorded = [];
    for (const type of ["input", "change", "submit"]) body.addEventListener(type, event => {
      if (event.target.closest('[role="dialog"]')) recorded.push(type);
    }, true);
    return recorded;
  });
  const writes = [];
  follower.on("request", request => {
    if (request.url().includes("/plugins") && !["GET","HEAD"].includes(request.method())) writes.push(request.method());
  });
  async function check(state, current) {
    await expectValue(field(url), await editor.inputValue());
    await expectValue(field(digest), await hash.inputValue());
    const active = current === url ? editor : hash;
    assert(await active.evaluate(el => el.ownerDocument.activeElement === el && !el.readOnly));
    const passive = field(current);
    assert(await passive.evaluate(el => el !== el.ownerDocument.activeElement && !!el.closest("[inert]")));
    await expectGeometry(dialog, mirror, ".seg, .inp, .hintl, input, button");
    const appearance = el => {
      const box = el.parentElement;
      const style = getComputedStyle(box);
      const rect = box.getBoundingClientRect();
      const dialog = box.closest('[role="dialog"]').getBoundingClientRect();
      // A locator screenshot starts at the outer pixel of the dialog.
      const x = Math.floor(rect.left + rect.width / 2) - Math.floor(dialog.left);
      const y = Math.round(rect.top) - Math.floor(dialog.top);
      return {
        shadow:style.boxShadow, layer:style.willChange,
        edge:{x:x * devicePixelRatio, y:y * devicePixelRatio, color:style.borderColor},
      };
    };
    const expected = await active.evaluate(appearance);
    assert.notEqual(expected.shadow, "none");
    assert.equal(expected.layer, "opacity", "Isolate the field's rounded focus ring from text repaints");
    assert.deepEqual(await passive.evaluate(appearance), expected);
    assert.equal(await mirror.innerText(), await dialog.innerText());
    if (process.argv.includes("--pixels")) await expectPixels(dialog, mirror, state, expected.edge);
  }
  await editor.pressSequentially("p");
  await check("first character", url);
  await editor.pressSequentially("kg:github/");
  await check("partial release", url);
  await editor.fill(release);
  await check("release", url);
  const original = leader.viewportSize();
  await leader.setViewportSize({width:original.width - 1, height:original.height - 1});
  await check("odd leader viewport", url);
  await leader.setViewportSize(original);
  await check("restored leader viewport", url);
  // Changing browser width also causes a controlled dialog to render again.
  const viewport = follower.viewportSize();
  await follower.setViewportSize({...viewport, width:viewport.width - 24});
  await check("viewer resize", url);
  await follower.setViewportSize(viewport);
  await editor.fill("pkg:github/" + "abcde".repeat(22) + "/demo@v1?file=demo.whl");
  await editor.press("End");
  assert(await editor.evaluate(el => el.scrollLeft > 0));
  await check("long release", url);
  await editor.evaluate(el => { el.scrollLeft = 61; });
  assert.equal(await editor.evaluate(el => el.scrollLeft), 61);
  await check("horizontal scroll", url);
  await editor.fill(release);
  await hash.pressSequentially("12");
  await check("partial checksum", digest);
  await hash.fill(checksum);
  await check("complete checksum", digest);
  assert.equal(await mirror.locator(".ft button").last().isDisabled(), false);
  await hash.fill("");
  await check("clear checksum", digest);
  await editor.fill("");
  await check("clear release", url);
  await editor.fill(release);
  await check("retype", url);
  await expectEditorPointer(editor, field(url));
  await editor.fill("https://example.test/?token=private");
  await expectValue(field(url), "");
  assert(payloads.every(text => !text.includes("token=private")));
  await editor.fill("");
  await dialog.getByRole("button", {name:"Upload a wheel"}).click();
  await mirror.locator('[inert] input[type="file"]').waitFor({state:"attached", timeout:8000});
  await dialog.getByRole("button", {name:"Cancel"}).click();
  await mirror.waitFor({state:"detached", timeout:8000});
  assert.deepEqual(await events.jsonValue(), []);
  await events.dispose();
  assert.deepEqual(writes, []);
  console.log("Plugins text, validation, focus, scroll, clearing, redaction and zero viewer writes passed");
}

async function expectStack(example, reflected, viewer, payloads) {
  await example.evaluate(root => {
    const doc = root.ownerDocument;
    const popup = doc.createElement("div");
    popup.setAttribute("role", "menu");
    popup.setAttribute("aria-label", "Options");
    popup.style.cssText = "position:fixed;left:17.5px;top:51px;width:170px;height:80px;overflow:auto;background:white;";
    for (let i = 0; i < 8; i++) {
      const item = doc.createElement("button");
      item.style.cssText = "display:block;height:27px;width:150px;border:0;border-radius:0;background:#eef;color:#112;font:14px Arial";
      item.textContent = "Choice " + i;
      item.disabled = i === 2;
      popup.append(item);
    }
    const privateArea = doc.createElement("div");
    privateArea.dataset.followPrivate = "";
    privateArea.textContent = "hidden-fixture";
    const note = doc.createElement("div");
    note.textContent = "hidden-fixture";
    popup.append(privateArea, note);
    root.append(popup);
    popup.scrollTop = 41;
  });
  const popup = example.locator('[role="menu"]');
  const peer = viewer.locator('[data-follow-preview][aria-label="Options"]');
  await peer.waitFor({timeout:8000});
  assert.equal(await reflected.count(), 1);
  assert(await peer.evaluate(menu => !!(menu.compareDocumentPosition(
    menu.ownerDocument.querySelector('[data-follow-preview][aria-label="Example"]')
  ) & Node.DOCUMENT_POSITION_PRECEDING)), "The nested menu must paint above its dialog");
  assert.equal(await peer.locator("button").count(), 8);
  await expectGeometry(popup, peer);
  assert.equal(await peer.locator("button").nth(2).evaluate(el => el.disabled), true);
  await popup.evaluate(node => {
    node.style.left = "52.25px";
    node.style.width = "195px";
    node.scrollTop = 90;
    node.querySelector("button").disabled = true;
  });
  await expectGeometry(popup, peer);
  if (process.argv.includes("--pixels")) {
    // A screenshot includes the adjacent page pixel at any fractional edge.
    await popup.evaluate(node => {node.style.left = "52px";});
    await expectGeometry(popup, peer);
    await expectPixels(popup, peer, "menu");
  }
  assert((await peer.innerText()).includes("Choice 7"));
  assert(!(await peer.innerText()).includes("hidden-fixture"));
  assert(payloads.every(text => !text.includes("hidden-fixture")));
  await popup.evaluate(node => node.remove());
  await peer.waitFor({state:"detached", timeout:8000});
  await expectValue(reflected.locator("input"), "Allowed field");
}

async function expectPixels(source, mirror, state, edge) {
  // The two users may have different private drafts behind the transparent scrim.
  const options = {animations:"disabled", caret:"hide", scale:"device", style:".mx-dialog-scrim{background:white!important}"};
  const [a, b] = await Promise.all([source.screenshot(options), mirror.screenshot(options)]);
  const {border, ...difference} = await source.page().evaluate(async ([a, b, edge]) => {
    async function image(src) {
      const photo = new Image();
      photo.src = "data:image/png;base64," + src;
      await photo.decode();
      const canvas = document.createElement("canvas");
      canvas.width = photo.width;
      canvas.height = photo.height;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(photo, 0, 0);
      return ctx.getImageData(0, 0, canvas.width, canvas.height);
    }
    const [left, right] = await Promise.all([image(a), image(b)]);
    let changed = 0;
    if (left.width !== right.width || left.height !== right.height) throw Error("Window bounds changed");
    for (let i = 0; i < left.data.length; i += 4) {
      if ([0,1,2,3].some(n => left.data[i + n] !== right.data[i + n])) {
        changed++;
      }
    }
    // A fractional transform can blur the same solid border in both browsers.
    const offset = edge && (edge.y * left.width + edge.x) * 4;
    const border = edge && Array.from(left.data.slice(offset, offset + 4));
    return {changed, width:left.width, height:left.height, border};
  }, [a.toString("base64"), b.toString("base64"), edge]);
  console.log("Window pixels", state, difference);
  assert.equal(difference.changed, 0, "Every pixel in the window must match");
  if (edge) {
    const [r, g, b, alpha] = border;
    assert.equal(alpha, 255);
    assert.equal(`rgb(${r}, ${g}, ${b})`, edge.color, "The focused field must retain its solid one-pixel border");
  }
}

async function checkCustomWindow(source, viewer, payloads) {
  await source.locator("body").evaluate(body => {
    const doc = body.ownerDocument;
    const root = doc.createElement("section");
    root.setAttribute("aria-label", "Custom sheet");
    root.dataset.followWindow = "dialog";
    root.style.cssText = "position:fixed;left:13px;top:22px;padding:10px;background:white;";
    const text = doc.createElement("p");
    text.dataset.followText = "";
    text.innerText = "A public caption";
    const check = doc.createElement("input");
    check.type = "checkbox";
    check.setAttribute("aria-label", "Remember");
    const input = doc.createElement("input");
    input.placeholder = "Name";
    const anotherRecord = doc.createElement("button");
    anotherRecord.dataset.roomAnchor = "article:private";
    anotherRecord.textContent = "hidden-fixture";
    root.append(text, input, check, anotherRecord);
    body.append(root);
  });
  const sourceRoot = source.locator('[data-follow-window][aria-label="Custom sheet"]');
  const peer = viewer.locator('[data-follow-preview][aria-label="Custom sheet"]');
  await peer.waitFor({timeout:8000});
  assert.equal(await peer.innerText(), "A public caption");
  assert.equal(await peer.locator("button").count(), 0);
  await sourceRoot.locator("input[type=checkbox]").check();
  await sourceRoot.locator("input[placeholder=Name]").fill("Example text");
  await expectValue(peer.locator("input[placeholder=Name]"), "Example text");
  assert(await peer.locator("input[type=checkbox]").isChecked());
  await expectGeometry(sourceRoot, peer, "input");
  await sourceRoot.evaluate(root => { root.dataset.followPrivate = ""; });
  await peer.waitFor({state:"detached", timeout:8000});
  await sourceRoot.evaluate(root => root.remove());
  assert(payloads.every(text => !text.includes("hidden-fixture")));
}
