/** Dots are centred on the drawing's origin. Beyond half and double size,
 * skip alternate rows or restore them so large and small drawings stay legible. */
export function createDotField(step: number) {
  let target: HTMLElement | null = null;
  let scale = 0;
  let pitch = step;
  return (element: HTMLElement, x: number, y: number, zoom: number) => {
    if (!(zoom > 0) || !Number.isFinite(zoom)) return;
    if (zoom !== scale || target !== element) {
      target = element;
      scale = zoom;
      pitch = step * zoom / 2 ** Math.trunc(Math.log2(zoom));
      element.style.backgroundSize = `${pitch}px ${pitch}px`;
    }
    element.style.backgroundPosition = `${x % pitch - pitch / 2}px ${y % pitch - pitch / 2}px`;
  };
}
