/**
 * Little item chips that fly from the player's resident on the map into the
 * backpack button, so a harvest feels like it lands somewhere.
 */
import { ITEM_TONES, itemName } from "./format";

function target(kind: "bag" | "cash"): DOMRect | null {
  const chips = document.querySelectorAll<HTMLElement>(".purse .chip-lg");
  const el = chips[kind === "cash" ? 0 : 1];
  return el ? el.getBoundingClientRect() : null;
}

function bump(kind: "bag" | "cash"): void {
  const chips = document.querySelectorAll<HTMLElement>(".purse .chip-lg");
  const el = chips[kind === "cash" ? 0 : 1];
  if (!el) return;
  el.classList.remove("got");
  void el.offsetWidth; // restart the animation
  el.classList.add("got");
}

/** Fly `n` chips of `item` (or coins when item is "cash") from a screen point to the purse. */
export function flyToPurse(from: { x: number; y: number }, item: string, n: number, delay = 0): void {
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
  const kind = item === "cash" ? "cash" : "bag";
  const to = target(kind);
  if (!to) return;
  const count = Math.min(5, Math.max(1, n));
  for (let i = 0; i < count; i++) {
    const el = document.createElement("span");
    el.className = "fly-chip";
    el.textContent = item === "cash" ? "币" : itemName(item).slice(0, 1);
    el.style.background = ITEM_TONES[item] ?? "#777";
    const sx = from.x + (Math.random() - 0.5) * 30;
    const sy = from.y + (Math.random() - 0.5) * 16;
    el.style.left = `${sx}px`;
    el.style.top = `${sy}px`;
    document.body.appendChild(el);
    const tx = to.left + to.width / 2 - sx;
    const ty = to.top + to.height / 2 - sy;
    // Up first, then an arc into the purse.
    const anim = el.animate(
      [
        { transform: "translate(-50%, -50%) scale(0.4)", opacity: 0 },
        { transform: "translate(-50%, calc(-50% - 46px)) scale(1.15)", opacity: 1, offset: 0.25 },
        {
          transform: `translate(calc(-50% + ${tx * 0.55}px), calc(-50% + ${ty * 0.35 - 60}px)) scale(1)`,
          opacity: 1,
          offset: 0.6,
        },
        { transform: `translate(calc(-50% + ${tx}px), calc(-50% + ${ty}px)) scale(0.6)`, opacity: 0.9 },
      ],
      { duration: 1050, delay: delay + i * 110, easing: "cubic-bezier(.45,.05,.55,.95)", fill: "both" },
    );
    anim.onfinish = () => {
      el.remove();
      if (i === count - 1) bump(kind);
    };
  }
}
