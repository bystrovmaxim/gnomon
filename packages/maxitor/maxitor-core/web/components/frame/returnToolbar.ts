import { PHONE_MEDIA } from "@maxitor/tokens";

/** Keep one workspace button aligned with every visible panel, including older installed panels. */
export function alignViewControls(panel: Document, button: HTMLButtonElement | null, left: boolean) {
  const bar = panel.querySelector<HTMLElement>('[data-shell="bar"]');
  const control = bar?.querySelector("button");
  if (!bar || !control) return;

  // The three zoom symbols are text. Centre their ink on the same line
  // as the icons before and after Return appears, regardless of page typography.
  const sheet = panel.createElement("style");
  sheet.textContent = `
    [data-shell="bar"] > button {
      font-family: var(--mx-font);
      line-height: 1;
      padding: 0 0 var(--mx-space-1);
    }
  `;
  panel.head.append(sheet);
  if (!button) return () => sheet.remove();

  // A split can be narrower than a phone. Use regular controls on both
  // sides of a narrow split and allow horizontal scrolling as a last resort.
  sheet.textContent += `
    [data-shell="bar"] {
      max-width: calc(100% - 2 * var(--mx-space-5) - var(--mx-return-space));
      scrollbar-width: none;
    }
    [data-shell="bar"] > * { flex-shrink: 0; }
    @media (max-width: 300px) {
      [data-shell="bar"] button { width: var(--mx-bar-button); height: var(--mx-bar-button); }
    }
  `;
  const align = () => {
    const size = `${control.getBoundingClientRect().height}px`;
    if (!left) button.style.setProperty("--mx-return-size", size);
    const sharedEdge = !left || window.matchMedia(PHONE_MEDIA).matches;
    bar.style.setProperty("--mx-return-space", sharedEdge ? `calc(${size} + var(--mx-space-3))` : "0%");
    // Allow menus to extend above the bar whenever all controls fit.
    bar.style.overflowX = bar.scrollWidth > bar.clientWidth ? "auto" : "";
  };
  const observer = new ResizeObserver(align);
  observer.observe(panel.documentElement);
  observer.observe(control);
  observer.observe(bar);
  align();
  return () => {
    observer.disconnect();
    sheet.remove();
    if (!left) button.style.removeProperty("--mx-return-size");
    bar.style.removeProperty("--mx-return-space");
    bar.style.removeProperty("overflow-x");
  };
}
