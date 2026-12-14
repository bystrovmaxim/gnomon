// Collaboration decorates the production DOM without replacing its controls or draft inputs.
import {router} from "./navigation";
import {WHEEL_ZOOM} from "../../../../packages/maxitor-panel/src/canvas/camera";
const host = parent.demoAdministration;
const labels = /^(Invite|Block|Unblock|Edit|Save|Send again|Send the invitation|Withdraw|Install(?: .*)?|Disable(?: .*)?|Enable|Retry|Drop|Add a private plugin|Add again|Add and check|Switch and withdraw.*)$/;
let originalCamera, lastTransform;
let syncingMoment = false;
let edit;
const camera = () => document.querySelector(".mx-canvas-scene");
const titleField = () => document.querySelector('.admin-title-form input');
const buttonsLocked = new Set();
function refresh() {
  const {locked, cards, peers} = host.view();
  const bar = document.querySelector(".mx-bar");
  if (bar && host.cardToggle) {
    let button = bar.querySelector("[data-p76=cards]");
    if (!button) {
      bar.insertAdjacentHTML("beforeend",host.cardToggle);
      button = bar.querySelector("[data-p76=cards]");
      button.onclick = () => host.cards();
    }
    const label = cards ? "Hide cards on hover" : "Show cards on hover";
    button.classList.toggle("on", cards);
    button.title = label;
    button.setAttribute("aria-label", label);
    button.setAttribute("aria-pressed", String(cards));
  }
  if (!locked) {
    for (const el of buttonsLocked) el.disabled = false;
    buttonsLocked.clear();
  } else {
    for (const el of document.querySelectorAll('button,input:not([type=search]),textarea,select')) {
      if (!el.disabled && (!el.matches('button') || labels.test(el.textContent.trim()))) {
        el.disabled = true;
        buttonsLocked.add(el);
      }
    }
  }
  const anchors = [...document.querySelectorAll(".user-directory tbody tr td:first-child, .organization-page h3, .admin-object h3, .marketplace-page .ptitle")];
  const destinations = peers.map(([name,colour],i) => ({name,colour,anchor:anchors[i % anchors.length]})).filter(p=>p.anchor);
  for (const old of document.querySelectorAll(".p76-pointer")) {
    if (!destinations.some(p => p.name === old.textContent && p.anchor === old.parentElement)) old.remove();
  }
  for (const {name,colour,anchor} of destinations) {
    if ([...anchor.children].some(el => el.classList.contains("p76-pointer") && el.textContent === name)) continue;
    const pointer = document.createElement("span");
    pointer.className = "p76-pointer"; pointer.textContent = name; pointer.style.background = colour;
    anchor.classList.add("p76-anchor"); anchor.append(pointer);
  }
  const scene = camera();
  if (scene && scene.style.transform !== lastTransform) {
    const current = getComputedStyle(scene).transform;
    if (!originalCamera) originalCamera = current;
    else if (!syncingMoment && current !== originalCamera) host.move();
    lastTransform = scene.style.transform;
  }
}
new MutationObserver(refresh).observe(document.body, {
  subtree:true, childList:true, attributes:true, attributeFilter:["style"],
});
document.addEventListener("focusin",e=>{
  if (e.target === titleField() && e.target !== edit?.field) edit = {field:e.target, saved:e.target.value};
});
document.addEventListener("pointerdown",()=>host.outside());
document.addEventListener("keydown",e=>{
  if (e.key === "Escape" && !document.querySelector('[role=dialog]') && !e.target.closest("input,textarea,select")) host.escape();
},true);
window.demoPanel = {
  refresh,
  draft() {return edit?.field.isConnected && edit.field.value !== edit.saved ? {value:edit.field.value,saved:edit.saved} : null;},
  resolveDraft(save) {
    if (!this.draft()) return true;
    if (save && !edit.field.value.trim()) return false;
    if (save) edit.field.form.requestSubmit();
    else edit.field.form.querySelector('[type=button]').click();
    return true;
  },
  syncMoment(address, detached) {
    const current = camera() && getComputedStyle(camera()).transform;
    syncingMoment = true;
    router.replace(address);
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (camera()) originalCamera = getComputedStyle(camera()).transform;
      if (detached && current) this.restoreCamera(current);
      requestAnimationFrame(() => { syncingMoment = false; });
    }));
  },
  restoreCamera(matrix = originalCamera) {
    const field = document.querySelector(".mx-canvas");
    if (!field || !originalCamera) return;
    const current = new DOMMatrix(getComputedStyle(camera()).transform);
    const target = new DOMMatrix(matrix);
    const ratio = target.a / current.a;
    field.dispatchEvent(new WheelEvent("wheel",{deltaY:-Math.log(ratio)/WHEEL_ZOOM,ctrlKey:true,cancelable:true}));
    field.dispatchEvent(new WheelEvent("wheel",{deltaX:current.e*ratio-target.e,deltaY:current.f*ratio-target.f,cancelable:true}));
  },
};
