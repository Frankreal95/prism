/* Prism zero-dependency scroll stage physics runtime.
 * Native scrollY drives target q in [0,1]; frame-rate-independent exponential
 * damping drives visual progress p in [0,1] via --p. Never intercepts wheel. */

export const clamp01 = x => Math.max(0, Math.min(1, x));

export const phase = (p, a, b) => (b === a ? (p >= b ? 1 : 0) : clamp01((p - a) / (b - a)));

export const smooth = x => {
  const t = clamp01(x);
  return t * t * (3 - 2 * t);
};

export function mountScrollStage(root, pin, paint = () => {}, reset = () => {}, opts = {}) {
  const tau = typeof opts.tau === "number" && opts.tau > 0 ? opts.tau : 0.085;
  const media = matchMedia("(prefers-reduced-motion: no-preference)");
  let frame = 0;
  let last = 0;
  let p = 0;
  let ready = false;
  let mounted = true;

  function target() {
    const box = root.getBoundingClientRect();
    const span = box.height - pin.offsetHeight;
    return span > 1 ? clamp01(-box.top / span) : 0;
  }

  function schedule() {
    if (mounted && media.matches && !frame) {
      frame = requestAnimationFrame(tick);
    }
  }

  function tick(t) {
    frame = 0;
    if (!mounted || !media.matches) return;

    const q = target();
    const dt = last ? Math.min(Math.max((t - last) / 1000, 0), 0.064) : 1 / 60;
    last = t;

    if (!ready) {
      p = q;
      ready = true;
    }

    const alpha = 1 - Math.exp(-dt / tau);
    p += (q - p) * alpha;

    if (Math.abs(q - p) < 0.0001) {
      p = q;
    }

    root.style.setProperty("--p", p.toFixed(6));
    paint(p, q);

    if (p !== q) {
      schedule();
    } else {
      last = 0;
    }
  }

  function disable() {
    if (frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
    last = 0;
    ready = false;
    root.removeAttribute("data-enhanced");
    root.style.removeProperty("--p");
    reset();
  }

  function sync() {
    if (!mounted) return;
    if (!media.matches) {
      disable();
      return;
    }
    root.setAttribute("data-enhanced", "");
    schedule();
  }

  const observer = typeof ResizeObserver === "function" ? new ResizeObserver(schedule) : null;
  if (observer) {
    observer.observe(root);
    observer.observe(pin);
  }

  addEventListener("scroll", schedule, { passive: true });
  addEventListener("resize", schedule);
  if (media.addEventListener) {
    media.addEventListener("change", sync);
  } else if (media.addListener) {
    media.addListener(sync);
  }

  sync();

  return () => {
    mounted = false;
    if (observer) observer.disconnect();
    removeEventListener("scroll", schedule);
    removeEventListener("resize", schedule);
    if (media.removeEventListener) {
      media.removeEventListener("change", sync);
    } else if (media.removeListener) {
      media.removeListener(sync);
    }
    disable();
  };
}
