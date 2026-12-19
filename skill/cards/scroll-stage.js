/* Prism zero-dependency scroll stage physics runtime.
 * Native scrollY drives target q in [0,1]; frame-rate-independent exponential
 * damping drives visual progress p in [0,1] via --p. Never intercepts wheel. */

export const clamp01 = x => Math.max(0, Math.min(1, x));

export const phase = (p, a, b) => (b === a ? (p >= b ? 1 : 0) : clamp01((p - a) / (b - a)));

export const smooth = x => (x = clamp01(x), x * x * (3 - 2 * x));

// Hand-off window per boundary = transitions span or end±0.04. active = sole interaction owner; v = opacity.
export function actTimeline(p, acts, transitions = []) {
  const n = acts.length;
  const win = acts.slice(0, -1).map((a, i) => {
    const t = transitions.find(x => x.from === a.id && x.to === acts[i + 1].id);
    return t ? t.span : [Math.max(0, a.end - 0.04), Math.min(1, a.end + 0.04)];
  });
  return acts.map((a, i) => {
    const s = i ? acts[i - 1].end : 0;
    const w0 = win[i - 1], w1 = win[i];
    const inP = w0 ? smooth(phase(p, w0[0], w0[1])) : 1;
    const outP = w1 ? smooth(phase(p, w1[0], w1[1])) : 0;
    const on = w => w && p > w[0] && p < w[1];
    return {
      id: a.id,
      active: p >= s && (p < a.end || i === n - 1),
      transitioning: !!(on(w0) || on(w1)),
      inProgress: inP,
      holdProgress: phase(p, w0 ? w0[1] : s, w1 ? w1[0] : a.end),
      outProgress: outP,
      t: phase(p, s, a.end),
      v: inP * (1 - outP),
    };
  });
}

// Shared element laid out at rect f (transform-origin 0 0).
export function carry(f, to, t) {
  const k = clamp01(t), L = (a, b) => a + (b - a) * k, fx = f.x ?? f.left, fy = f.y ?? f.top;
  const x = L(fx, to.x ?? to.left) - fx, y = L(fy, to.y ?? to.top) - fy;
  const scaleX = f.width ? L(f.width, to.width) / f.width : 1, scaleY = f.height ? L(f.height, to.height) / f.height : 1;
  return { x, y, scaleX, scaleY, transform: `translate(${x}px,${y}px) scale(${scaleX},${scaleY})` };
}

export function mountScrollStage(root, pin, paint = () => {}, reset = () => {}, opts = {}) {
  const tau = typeof opts.tau === "number" && opts.tau > 0 ? opts.tau : 0.085;
  const media = matchMedia("(prefers-reduced-motion: no-preference)");
  let frame = 0, last = 0, p = 0, ready = false, mounted = true;

  function target() {
    const box = root.getBoundingClientRect();
    const span = box.height - pin.offsetHeight;
    return span > 1 ? clamp01(-box.top / span) : 0;
  }

  function schedule() {
    if (mounted && media.matches && !frame) frame = requestAnimationFrame(tick);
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
    if (Math.abs(q - p) < 0.0001) p = q;
    root.style.setProperty("--p", p.toFixed(6));
    paint(p, q);
    if (p !== q) schedule();
    else last = 0;
  }

  function disable() {
    if (frame) cancelAnimationFrame(frame);
    frame = last = 0;
    ready = false;
    root.removeAttribute("data-enhanced");
    root.style.removeProperty("--p");
    reset();
  }

  function sync() {
    if (!mounted) return;
    if (!media.matches) return disable();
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
  if (media.addEventListener) media.addEventListener("change", sync);
  else if (media.addListener) media.addListener(sync);
  sync();

  return () => {
    mounted = false;
    if (observer) observer.disconnect();
    removeEventListener("scroll", schedule);
    removeEventListener("resize", schedule);
    if (media.removeEventListener) media.removeEventListener("change", sync);
    else if (media.removeListener) media.removeListener(sync);
    disable();
  };
}
