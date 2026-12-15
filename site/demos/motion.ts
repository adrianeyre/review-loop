// Pauses the page's animations (WCAG 2.2.2, Pause, Stop, Hide): the hero
// loops for as long as it is on screen, so a button beside it, outside the
// demo's aria-hidden slot, stops it on its final frame and starts it again.
// Under reduced motion the demos are still already, and the button stays
// hidden.
import { useSyncExternalStore } from "react";

let paused = false;
const listeners = new Set<() => void>();

const subscribe = (onChange: () => void): (() => void) => {
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
  };
};

/** True while the visitor has paused the animations. */
export function usePaused(): boolean {
  return useSyncExternalStore(subscribe, () => paused);
}

/** Wires up the page's pause button, `[data-pause-motion]`. */
export function setUpPauseButton(): void {
  const button = document.querySelector<HTMLButtonElement>(
    "[data-pause-motion]",
  );
  if (button === null) return;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const label = button.querySelector(".pause-label");
  const icon = button.querySelector("use");
  const render = () => {
    button.hidden = reduced.matches;
    button.setAttribute("aria-pressed", String(paused));
    if (label !== null) {
      label.textContent = paused ? "Play animation" : "Pause animation";
    }
    icon?.setAttribute("href", paused ? "#i-play" : "#i-pause");
  };
  button.addEventListener("click", () => {
    paused = !paused;
    render();
    for (const onChange of listeners) onChange();
  });
  reduced.addEventListener("change", render);
  render();
}
