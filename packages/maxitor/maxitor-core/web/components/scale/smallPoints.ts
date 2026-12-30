// A regular workspace remembers this choice across visits. A sample keeps it in the mounted Scale.
const key = "maxitor.scale.hide-small";

export function readSmallPoints(persist = true) {
  return persist && window.localStorage.getItem(key) === "1";
}

export function writeSmallPoints(hidden: boolean, persist = true) {
  if (persist) window.localStorage.setItem(key, hidden ? "1" : "0");
}
