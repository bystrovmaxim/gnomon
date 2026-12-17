/** Compare painted pointer positions and scene displacement on independent follower frames. */
import assert from "node:assert/strict";
import { setTimeout as wait } from "node:timers/promises";
import type { Locator, Page } from "playwright";

async function track(mark: Locator, mode: 'input' | 'pointer' | 'pan') {
  return mark.evaluateHandle((node, mode) => {
    const samples: {time:number, x:number, y:number, w:number, h:number, seq?:string}[] = [];
    let frame = 0;
    const input = (event: PointerEvent) => {
      const box = node.getBoundingClientRect();
      samples.push({time:performance.timeOrigin+performance.now(), x:(event.clientX-box.left)/box.width,
        y:(event.clientY-box.top)/box.height, w:box.width, h:box.height});
    };
    function read() {
      const box = node.getBoundingClientRect();
      const dot = document.querySelector<HTMLElement>(".mx-peer-pointer:not([hidden]):not([data-edge])");
      const at = dot?.getBoundingClientRect();
      if (mode === "pointer" && at && dot) {
        if (samples.at(-1)?.seq !== dot.dataset.sequence) {
          samples.push({time:performance.timeOrigin+performance.now(), x:at.left-box.left, y:at.top-box.top,
            w:box.width, h:box.height, seq:dot.dataset.sequence});
        }
      } else if (mode === "pan") {
        const root = node.closest(".mx-canvas")!.getBoundingClientRect();
        // Follow preserves the leader's origin even when the two viewport widths differ.
        const x = box.left+box.width/2-root.left;
        const y = box.top+box.height/2-root.top;
        if (x !== samples.at(-1)?.x || y !== samples.at(-1)?.y) {
          samples.push({time:performance.timeOrigin+performance.now(), x, y, w:box.width, h:box.height});
        }
      }
      frame = requestAnimationFrame(read);
    }
    if (mode === "input") document.addEventListener("pointermove",input,true);
    read();
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("pointermove",input,true);
      return samples;
    };
  }, mode);
}

export async function checkMotion(leader: Page, mark: Locator, target: Locator) {
  const box = (await mark.boundingBox())!;
  await leader.mouse.move(box.x+box.width*0.29, box.y+box.height/2);
  await wait(240);
  const start = await track(mark,"input");
  const display = await track(target,"pointer");
  for (let i=1;i<=32;i++) {
    await leader.mouse.move(box.x+box.width*(0.29+i*0.42/32),box.y+box.height/2);
    await wait(17);
  }
  await wait(350);
  const inputs = await start.evaluate(stop=>stop());
  const points = (await display.evaluate(stop=>stop())).slice(1);
  assert(inputs.length >= 30 && points.length >= 3, "Missing pointer motion");
  const errors = points.map(p => {
    const matches = inputs.filter(q=>q.time<=p.time).map(q=>({
      error:Math.hypot(q.x*p.w-p.x,q.y*p.h-p.y), delay:p.time-q.time,
    }));
    return matches.sort((a,b)=>a.error-b.error)[0]!;
  });
  const pointerError = Math.max(...errors.map(m=>m.error));
  const before = await track(mark,"pan");
  const after = await track(target,"pan");
  for (let i=0;i<24;i++) {
    await leader.mouse.wheel(4,2);
    await wait(20);
  }
  await wait(500);
  const source = await before.evaluate(stop=>stop());
  const painted = await after.evaluate(stop=>stop());
  assert(source.length > 3 && painted.length > 3,"Missing camera motion");
  const panError = Math.max(...painted.map(p=>Math.min(...source.filter(q=>q.time<=p.time)
    .map(q=>Math.hypot(p.x-q.x,p.y-q.y)))));
  const end = source.at(-1)!, last = painted.at(-1)!;
  const finalError = Math.hypot(end.x-last.x,end.y-last.y);
  console.log("Follow CSS pixels",JSON.stringify({inputs:inputs.length, visible:points.length, pointerError,
    delays:errors.map(e=>e.delay), leaderPositions:source.length, followerPositions:painted.length, panError, finalError}));
  assert(pointerError <= 1 && panError <= 2 && finalError <= 2, "Projection differs from the leader's scene");
}
