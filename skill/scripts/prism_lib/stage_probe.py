"""Browser multi-state stage probe for Prism v5.0 Milestone C.

Collects immutable StageSnapshot observations by actually scrolling Chromium
along native document scrollY. Does not judge aesthetics.
"""
from dataclasses import dataclass
from io import BytesIO
import math
from pathlib import Path
import re
import statistics

try:
    from prism_color import _decode as _srgb_to_linear, linear_oklab
except ImportError:
    from ..prism_color import _decode as _srgb_to_linear, linear_oklab

DEFAULT_FIXED_DEPTHS = (0.0, 0.25, 0.50, 0.75, 0.95, 1.0)
STICKY_PROBE_DEPTHS = (0.20, 0.50, 0.80)
MAX_READ_PROBES = 12
READ_SCROLL_PX = 120
MAX_SAMPLES_DEFAULT = 28
DEFAULT_TRANSITION_HALF = 0.03
TRANSITION_FRACTIONS = (0.25, 0.5, 0.75)
STRIP_FRACTIONS = (0.0, 0.25, 0.5, 0.75, 1.0)
SETTLE_TIMEOUT_MS = 1500
ASSET_DECODE_TIMEOUT_MS = 1200
_DECODE_LUT = tuple(_srgb_to_linear(i / 255.0) for i in range(256))


@dataclass(frozen=True)
class StageSnapshot:
    viewport: tuple
    requested_progress: float
    actual_progress: float
    scroll_y: float
    active_acts: tuple
    settled: bool
    assets: tuple
    text_boxes: tuple
    hit_targets: tuple
    sticky_info: dict
    ambient_candidates: tuple
    background_samples: tuple
    screenshot_path: str | None = None
    p_var: float | None = None
    settle_reason: str | None = None
    act_states: tuple = ()
    gradient_elements: tuple = ()
    act_opacities: tuple = ()
    carrier_boxes: tuple = ()
    transition_edge: str | None = None


@dataclass(frozen=True)
class ProbeResult:
    snapshots: tuple
    scan_status: str
    planned_samples: int
    settled_samples: int
    act_coverage: dict
    act_ranges: dict
    sticky_probes: tuple
    ambient_probes: tuple
    combined_ambient_probe: dict | None
    unsettled: tuple
    reached_acts: tuple
    over_budget: bool
    mode: str
    reduced_motion_snapshot: dict | None = None
    read_probes: tuple = ()


def parse_scroll_scan(value):
    """Parse comma-separated percentage depths (e.g. '0,25,50,75,95') into [0,1] floats."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        raw_items = value
    else:
        raw_items = [part.strip() for part in str(value).split(",") if part.strip()]
    if not raw_items:
        raise ValueError("--scroll-scan requires comma-separated numbers in [0, 100]")
    depths = []
    for item in raw_items:
        try:
            num = float(item)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid --scroll-scan value {item!r}; expected number in [0, 100]") from exc
        if not math.isfinite(num) or num < 0.0 or num > 100.0:
            raise ValueError(f"--scroll-scan value {item!r} out of range [0, 100]")
        depths.append(round(num / 100.0, 4))
    return sorted(set(depths))


def compute_act_ranges(storyboard):
    """Return {act_id: (start, end, sample_at_or_None)} from a storyboard dict."""
    if not isinstance(storyboard, dict):
        return {}
    ranges = {}
    prev = 0.0
    for act in storyboard.get("acts") or []:
        if not isinstance(act, dict) or not act.get("id"):
            continue
        end = float(act["end"])
        sample_at = act.get("sample_at")
        if isinstance(sample_at, (int, float)) and not isinstance(sample_at, bool) and prev <= float(sample_at) <= end:
            custom = round(float(sample_at), 4)
        else:
            custom = None
        ranges[str(act["id"])] = (prev, end, custom)
        prev = end
    return ranges


def compute_transition_windows(storyboard):
    """Return ordered boundary windows [{edge, from, to, boundary, span, device, declared}].

    Uses storyboard transitions[].span when declared for the adjacent pair, otherwise end ± 0.03.
    """
    if not isinstance(storyboard, dict):
        return []
    acts = [a for a in storyboard.get("acts") or [] if isinstance(a, dict) and a.get("id") is not None]
    declared = {}
    for t in storyboard.get("transitions") or []:
        if isinstance(t, dict) and isinstance(t.get("span"), (list, tuple)) and len(t["span"]) == 2:
            declared[(str(t.get("from", "")).strip(), str(t.get("to", "")).strip())] = t
    windows = []
    for i in range(len(acts) - 1):
        src, dst = str(acts[i]["id"]).strip(), str(acts[i + 1]["id"]).strip()
        boundary = float(acts[i]["end"])
        t = declared.get((src, dst))
        if t is not None:
            lo, hi = float(t["span"][0]), float(t["span"][1])
            device = str(t.get("device") or "").strip() or None
        else:
            lo = max(0.0, boundary - DEFAULT_TRANSITION_HALF)
            hi = min(1.0, boundary + DEFAULT_TRANSITION_HALF)
            device = None
        windows.append({
            "edge": f"{src}->{dst}",
            "from": src,
            "to": dst,
            "boundary": round(boundary, 4),
            "span": [round(lo, 4), round(hi, 4)],
            "device": device,
            "declared": t is not None,
        })
    return windows


def transition_sample_points(window, fractions=TRANSITION_FRACTIONS):
    lo, hi = window["span"]
    return [round(lo + (hi - lo) * f, 4) for f in fractions]


def _edge_for_progress(windows, progress):
    for w in windows:
        if any(abs(progress - q) <= 1e-4 for q in transition_sample_points(w)):
            return w["edge"]
    return None


def build_sample_plan(storyboard=None, scroll_scan=None, max_samples=MAX_SAMPLES_DEFAULT):
    """Build primary fixed depths + act stable-zone midpoints + boundary transition frames."""
    base = parse_scroll_scan(scroll_scan) if scroll_scan is not None else list(DEFAULT_FIXED_DEPTHS)
    planned = list(base)
    act_ranges = compute_act_ranges(storyboard)

    def _dedupe(items):
        out = []
        for p in sorted(items):
            p_r = round(max(0.0, min(1.0, float(p))), 4)
            if not out or abs(p_r - out[-1]) > 1e-4:
                out.append(p_r)
        return out

    planned = _dedupe(planned)
    for act_id, (start, end, custom) in act_ranges.items():
        span = end - start
        zone_lo = start + 0.25 * span
        zone_hi = end - 0.25 * span
        if custom is not None:
            if not any(abs(p - custom) <= 0.005 for p in planned):
                planned.append(custom)
        elif not any(zone_lo - 1e-6 <= p <= zone_hi + 1e-6 for p in planned):
            planned.append(round((start + end) / 2.0, 4))
    # Boundary hand-off frames (inside each transition window) for D-hard-cut evidence.
    for window in compute_transition_windows(storyboard):
        planned.extend(transition_sample_points(window))
    planned = _dedupe(planned)
    over_budget = len(planned) > max_samples
    if over_budget:
        # Keep endpoints and as many distinct samples as budget allows, flagging incomplete.
        kept = planned[:max_samples]
        return kept, True, act_ranges
    return planned, False, act_ranges


def _pixel_oklab(r, g, b):
    return linear_oklab(_DECODE_LUT[r], _DECODE_LUT[g], _DECODE_LUT[b])


def _rgb_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _rect_contains(rect, x, y, pad=4.0):
    return (rect[0] - pad) <= x <= (rect[2] + pad) and (rect[1] - pad) <= y <= (rect[3] + pad)


def _sample_background_from_png(png_bytes, viewport, text_boxes, asset_boxes):
    """Sample low-texture stage background pixels excluding text and opaque subject boxes."""
    from PIL import Image

    vw, vh = viewport
    with Image.open(BytesIO(png_bytes)) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        sx = w / float(vw) if vw else 1.0
        sy = h / float(vh) if vh else 1.0
        px = rgb.load()

        excluded = []
        for tb in text_boxes:
            r = tb.get("rect")
            if r and r[2] > r[0] and r[3] > r[1] and tb.get("computed_opacity", 0) >= 0.05:
                excluded.append(r)
        for ab in asset_boxes:
            r = ab.get("box")
            if r and r[2] > r[0] and r[3] > r[1] and ab.get("visible"):
                excluded.append(r)

        def _collect(respect_assets):
            samples = []
            # Sample perimeter & coarse grid (12x8) staying clear of extreme 1px borders.
            xs = [int(round(vw * f)) for f in (0.04, 0.12, 0.25, 0.40, 0.60, 0.75, 0.88, 0.96)]
            ys = [int(round(vh * f)) for f in (0.05, 0.15, 0.30, 0.50, 0.70, 0.85, 0.95)]
            for y in ys:
                for x in xs:
                    if any(_rect_contains(r, x, y, 6.0) for r in excluded[: len(text_boxes)]):
                        continue
                    if respect_assets and any(_rect_contains(r, x, y, 4.0) for r in excluded[len(text_boxes):]):
                        continue
                    ix = max(2, min(w - 3, int(round(x * sx))))
                    iy = max(2, min(h - 3, int(round(y * sy))))
                    patch = [px[ix + dx, iy + dy] for dx in (-2, 0, 2) for dy in (-2, 0, 2)]
                    labs = [_pixel_oklab(r, g, b) for r, g, b in patch]
                    ls = [p[0] for p in labs]
                    if statistics.pstdev(ls) > 0.05:
                        continue
                    med_rgb = (
                        int(round(statistics.median(c[0] for c in patch))),
                        int(round(statistics.median(c[1] for c in patch))),
                        int(round(statistics.median(c[2] for c in patch))),
                    )
                    med_lab = (
                        round(statistics.median(p[0] for p in labs), 5),
                        round(statistics.median(p[1] for p in labs), 5),
                        round(statistics.median(p[2] for p in labs), 5),
                    )
                    samples.append({
                        "x": x,
                        "y": y,
                        "rgb": list(med_rgb),
                        "hex": _rgb_hex(med_rgb),
                        "oklab": list(med_lab),
                        "covered": False,
                    })
            return samples

        samples = _collect(respect_assets=True)
        if len(samples) < 4:
            # Stage background images can fill the viewport; retry perimeter samples ignoring full-bleed asset rects.
            fallback = _collect(respect_assets=False)
            perimeter = [
                s for s in fallback
                if s["x"] <= vw * 0.14 or s["x"] >= vw * 0.86 or s["y"] <= vh * 0.12 or s["y"] >= vh * 0.88
            ]
            if len(perimeter) >= 4:
                samples = perimeter
            elif fallback:
                samples = fallback
        return tuple(samples)


def _ab_pixel_diff(png_a, png_b, exclude_rects=()):
    """Compute P95(|dL|) and P95(dab) between A/B screenshots in OKLab."""
    from PIL import Image

    with Image.open(BytesIO(png_a)) as ia, Image.open(BytesIO(png_b)) as ib:
        ra = ia.convert("RGB")
        rb = ib.convert("RGB")
        if ra.size != rb.size:
            return {"inconclusive": True, "reason": "size_mismatch", "sample_count": 0}
        w, h = ra.size
        # Downscale for deterministic, fast sampling while keeping smooth gradients intact.
        max_side = 320
        scale = min(1.0, max_side / float(max(w, h)))
        nw = max(1, int(round(w * scale)))
        nh = max(1, int(round(h * scale)))
        if scale < 1.0:
            ra = ra.resize((nw, nh), Image.Resampling.BILINEAR)
            rb = rb.resize((nw, nh), Image.Resampling.BILINEAR)
        pa = list(ra.get_flattened_data() if hasattr(ra, "get_flattened_data") else ra.getdata())
        pb = list(rb.get_flattened_data() if hasattr(rb, "get_flattened_data") else rb.getdata())

        ex_scaled = [
            (r[0] * scale, r[1] * scale, r[2] * scale, r[3] * scale)
            for r in (exclude_rects or ())
            if r and len(r) == 4 and r[2] > r[0] and r[3] > r[1]
        ]

        dls = []
        dabs = []
        for idx, (ca, cb) in enumerate(zip(pa, pb)):
            if ex_scaled:
                x = idx % nw
                y = idx // nw
                if any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in ex_scaled):
                    continue
            if ca == cb:
                dls.append(0.0)
                dabs.append(0.0)
                continue
            la, aa, ba = _pixel_oklab(ca[0], ca[1], ca[2])
            lb, ab, bb = _pixel_oklab(cb[0], cb[1], cb[2])
            dls.append(abs(la - lb))
            dabs.append(math.hypot(aa - ab, ba - bb))

        if len(dls) < 100:
            return {"inconclusive": True, "reason": "insufficient_samples", "sample_count": len(dls)}
        dls.sort()
        dabs.sort()
        return {
            "inconclusive": False,
            "sample_count": len(dls),
            "p95_delta_l": round(_percentile(dls, 95), 5),
            "p95_delta_ab": round(_percentile(dabs, 95), 5),
            "max_delta_l": round(dls[-1], 5),
            "max_delta_ab": round(dabs[-1], 5),
        }


_STAGE_DOM_JS = r"""
  const clamp = x => Math.max(0, Math.min(1, x));
  const root = document.querySelector(rootSel || '[data-prism-story]');
  const pin = (root || document).querySelector(pinSel || '[data-prism-stage]');
  const hasStage = !!(root && pin);
  const scope = root || document;
  function geometry() {
    // Match mountScrollStage.target(): the flow before/after this story contributes no travel.
    if (!hasStage) return {startY: 0, travel: Math.max(0, document.documentElement.scrollHeight - innerHeight)};
    const box = root.getBoundingClientRect();
    return {startY: scrollY + box.top, travel: Math.max(0, box.height - pin.offsetHeight)};
  }
  function effOpacity(el) {
    if (!el.isConnected) return 0;
    let op = 1;
    for (let p = el; p; p = p.parentElement) {
      const s = getComputedStyle(p);
      if (s.display === 'none' || s.visibility !== 'visible') return 0;
      op *= Number(s.opacity);
    }
    return op;
  }
"""

_SCROLL_AND_SETTLE_JS = r"""async ({progress, rootSel, pinSel, timeoutMs, decodeTimeoutMs, relaxed}) => {
""" + _STAGE_DOM_JS + r"""

  // Wait for fonts
  try {
    await Promise.race([
      document.fonts.ready,
      new Promise(r => setTimeout(r, Math.min(timeoutMs, 800)))
    ]);
  } catch {}

  // Force eager decode of candidate images with bounded timeout
  const imgs = [...document.querySelectorAll('img')];
  await Promise.all(imgs.map(img => {
    try { img.loading = 'eager'; } catch {}
    if (img.complete) return Promise.resolve();
    return Promise.race([
      new Promise(res => {
        img.addEventListener('load', res, {once: true});
        img.addEventListener('error', res, {once: true});
      }),
      new Promise(res => setTimeout(res, decodeTimeoutMs))
    ]);
  }));

  // Fonts and eager images in preceding chapters can move the story's document offset.
  const {startY, travel} = geometry();
  const targetY = startY + progress * travel;
  window.scrollTo({top: targetY, behavior: 'instant'});

  function readP() {
    if (!root) return null;
    const raw = (root.style.getPropertyValue('--p') || getComputedStyle(root).getPropertyValue('--p')).trim();
    if (!raw) return null;
    const val = parseFloat(raw);
    return Number.isFinite(val) ? val : null;
  }

  function hasInlineP() {
    if (!root) return false;
    return root.style.getPropertyValue('--p').trim() !== '' || root.hasAttribute('data-enhanced');
  }

  function sampleMotionState() {
    const targets = [...scope.querySelectorAll('[data-prism-stage],[data-act],[data-act] h1,[data-act] h2,[data-act] p,[data-act] img,[data-motion-layer]')].slice(0, 64);
    return targets.map(el => {
      const r = el.getBoundingClientRect();
      return [r.left, r.top, r.width, r.height, effOpacity(el)];
    });
  }

  const expectedP = travel > 1 ? clamp((window.scrollY - startY) / travel) : 0;
  const pTracked = hasInlineP();

  let prev = sampleMotionState();
  let stableFrames = 0;
  const deadline = performance.now() + timeoutMs;
  let lastP = readP();
  let settled = false;
  let settleReason = 'timeout';

  // Wait for 3 consecutive rAFs with <0.5px position delta, <0.01 opacity delta, and |p - target| < 0.002.
  while (performance.now() < deadline) {
    await new Promise(r => requestAnimationFrame(r));
    const cur = sampleMotionState();
    let maxPos = 0;
    let maxOp = 0;
    const n = Math.min(prev.length, cur.length);
    for (let i = 0; i < n; i++) {
      for (let k = 0; k < 4; k++) maxPos = Math.max(maxPos, Math.abs(cur[i][k] - prev[i][k]));
      maxOp = Math.max(maxOp, Math.abs(cur[i][4] - prev[i][4]));
    }
    prev = cur;
    lastP = readP();
    const pTarget = hasStage && travel > 1 ? clamp((window.scrollY - startY) / travel) : progress;
    const pOk = !pTracked || lastP === null || Math.abs(lastP - pTarget) < 0.002;
    // Transition frames may legitimately keep moving (continuous hand-off); only require p convergence.
    if (pOk && (relaxed || (maxPos < 0.5 && maxOp < 0.01))) {
      stableFrames++;
      if (stableFrames >= 3) {
        settled = true;
        settleReason = relaxed && (maxPos >= 0.5 || maxOp >= 0.01) ? 'stable_relaxed' : 'stable';
        break;
      }
    } else {
      stableFrames = 0;
    }
  }

  const actualScrollY = window.scrollY;
  const actualProgress = travel > 1 ? clamp((actualScrollY - startY) / travel) : 0;

  return {
    has_stage: hasStage,
    start_y: startY,
    target_y: targetY,
    scroll_y: actualScrollY,
    observed_top: pin ? pin.getBoundingClientRect().top : null,
    travel,
    actual_progress: actualProgress,
    p_var: lastP,
    settled,
    settle_reason: settled ? settleReason : (pTracked && lastP !== null && Math.abs(lastP - expectedP) >= 0.002 ? 'p_drift' : 'timeout'),
  };
}"""


_COLLECT_DOM_SNAPSHOT_JS = r"""({assets, rootSel, pinSel}) => {
""" + _STAGE_DOM_JS + r"""
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const css = el => getComputedStyle(el);

  function cssPath(el) {
    if (el.id) return '#' + CSS.escape(el.id);
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur !== document.body) {
      const parent = cur.parentElement;
      if (!parent) break;
      const idx = [...parent.children].indexOf(cur) + 1;
      parts.unshift(cur.localName + ':nth-child(' + idx + ')');
      if (cur.id) {
        parts[0] = '#' + CSS.escape(cur.id);
        break;
      }
      cur = parent;
    }
    return parts.join(' > ') || el.localName;
  }

  function clippedRect(el) {
    const r = el.getBoundingClientRect();
    let x0 = Math.max(0, r.left), y0 = Math.max(0, r.top);
    let x1 = Math.min(vw, r.right), y1 = Math.min(vh, r.bottom);
    for (let p = el.parentElement; p; p = p.parentElement) {
      const s = css(p);
      if (p === document.body || p === document.documentElement) continue;
      if (/(hidden|clip|auto|scroll)/.test(s.overflowX)) {
        const pr = p.getBoundingClientRect();
        x0 = Math.max(x0, pr.left);
        x1 = Math.min(x1, pr.right);
      }
      if (/(hidden|clip|auto|scroll)/.test(s.overflowY)) {
        const pr = p.getBoundingClientRect();
        y0 = Math.max(y0, pr.top);
        y1 = Math.min(y1, pr.bottom);
      }
    }
    if (x1 <= x0 || y1 <= y0) return [0, 0, 0, 0];
    return [x0, y0, x1, y1];
  }

  function isActInactive(actEl) {
    if (!actEl) return false;
    if (actEl.hasAttribute('data-inactive') || actEl.hasAttribute('inert')) return true;
    if (actEl.getAttribute('aria-hidden') === 'true') return true;
    if (actEl.hasAttribute('data-active')) return false;
    return effOpacity(actEl) < 0.5;
  }

  // Acts state
  const actEls = [...scope.querySelectorAll('[data-act]')];
  const actStates = actEls.map(el => {
    const id = el.getAttribute('data-act') || '';
    const op = effOpacity(el);
    const explicitActive = el.hasAttribute('data-active');
    const explicitInactive = el.hasAttribute('data-inactive') || el.hasAttribute('inert') || el.getAttribute('aria-hidden') === 'true';
    const active = explicitActive ? true : (explicitInactive ? false : op >= 0.5);
    const own = css(el);
    return {
      id,
      active,
      transitioning: el.hasAttribute('data-transitioning'),
      computed_opacity: Math.round(parseFloat(own.opacity) * 10000) / 10000,
      visibility: own.visibility,
      explicit_active: explicitActive,
      explicit_inactive: explicitInactive,
      inert: !!el.inert,
      aria_hidden: el.getAttribute('aria-hidden'),
      opacity: Math.round(op * 10000) / 10000,
    };
  });
  let activeActs = actStates.filter(a => a.explicit_active).map(a => a.id);
  if (!activeActs.length) {
    activeActs = actStates.filter(a => a.active).map(a => a.id);
  }

  // Visible text helper for caption checks
  function visibleTextIn(scope) {
    if (!scope) return '';
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
    const parts = [];
    for (let n; (n = walker.nextNode());) {
      const p = n.parentElement;
      if (!p || p.closest('script,style,template,defs,title,desc')) continue;
      if (effOpacity(p) < 0.05) continue;
      const t = n.textContent.trim();
      if (t) parts.push(t);
    }
    return parts.join(' ').replace(/\s+/g, ' ').trim();
  }

  function isOpaqueBlocker(el) {
    const s = css(el);
    const bg = s.backgroundColor || '';
    let a = 1;
    if (bg.startsWith('rgba(') || bg.includes('/')) {
      const m = bg.match(/(?:\/\s*|,\s*)([\d.]+|none)(%?)\s*\)$/);
      a = m ? (m[1] === 'none' ? 0 : parseFloat(m[1]) / (m[2] ? 100 : 1)) : 0;
    } else if (bg === 'transparent') {
      a = 0;
    }
    return effOpacity(el) * a > 0.85;
  }

  function checkOccluded(el, clip) {
    const w = clip[2] - clip[0], h = clip[3] - clip[1];
    if (w < 4 || h < 4) return false;
    const pts = [
      [(clip[0] + clip[2]) / 2, (clip[1] + clip[3]) / 2],
      [clip[0] + w * 0.25, clip[1] + h * 0.25],
      [clip[0] + w * 0.75, clip[1] + h * 0.25],
      [clip[0] + w * 0.25, clip[1] + h * 0.75],
      [clip[0] + w * 0.75, clip[1] + h * 0.75],
    ];
    let covered = 0;
    for (const [x, y] of pts) {
      const stack = document.elementsFromPoint(x, y);
      const idx = stack.indexOf(el);
      if (idx === -1) {
        if (stack.some(top => !top.contains(el) && !el.contains(top) && isOpaqueBlocker(top))) covered++;
      } else {
        if (stack.slice(0, idx).some(top => !top.contains(el) && !el.contains(top) && isOpaqueBlocker(top))) covered++;
      }
    }
    return covered === pts.length;
  }

  // Assets
  const assetList = Array.isArray(assets) ? assets : [];
  const assetSnapshots = [];
  const matchedNodes = new Set();

  for (const a of assetList) {
    const selector = a.selector || ('#' + CSS.escape(a.id) + ',[data-asset="' + CSS.escape(a.id) + '"]');
    let nodes = [];
    try { nodes = [...document.querySelectorAll(selector)]; } catch {}
    if (!nodes.length) {
      assetSnapshots.push({
        id: a.id,
        mounted: false,
        in_stage: false,
        decoded: false,
        load_failed: false,
        visible: false,
        visible_area: 0,
        occluded: false,
        opacity: 0,
        acts: [],
        box: null,
        doc_box: null,
        object_fit: null,
        object_position: null,
        natural_width: 0,
        natural_height: 0,
        caption_text: '',
        is_canvas: false,
        is_background: false,
      });
      continue;
    }
    for (const node of nodes) {
      matchedNodes.add(node);
      const tag = node.localName;
      const isImg = tag === 'img';
      const isCanvas = tag === 'canvas';
      const bgImg = css(node).backgroundImage || '';
      const isBg = !isImg && !isCanvas && /url\(/.test(bgImg);
      const targetEl = isImg || isCanvas || isBg ? node : (node.querySelector('img,canvas') || node);
      const tIsImg = targetEl.localName === 'img';
      const tIsCanvas = targetEl.localName === 'canvas';
      const tBgImg = css(targetEl).backgroundImage || '';
      const tIsBg = !tIsImg && !tIsCanvas && /url\(/.test(tBgImg);
      if (targetEl !== node) matchedNodes.add(targetEl);

      let decoded = false;
      let loadFailed = false;
      let natW = 0, natH = 0;
      if (tIsImg) {
        natW = targetEl.naturalWidth || 0;
        natH = targetEl.naturalHeight || 0;
        if (targetEl.complete && natW > 0) {
          decoded = true;
        } else if (targetEl.complete && natW === 0) {
          loadFailed = true;
        }
      } else if (tIsCanvas) {
        decoded = targetEl.width > 0 && targetEl.height > 0;
        natW = targetEl.width || 0;
        natH = targetEl.height || 0;
      } else if (tIsBg) {
        decoded = true; // verified separately if needed
      } else {
        decoded = false;
      }

      const op = effOpacity(targetEl);
      const r = targetEl.getBoundingClientRect();
      const clip = clippedRect(targetEl);
      const visArea = Math.max(0, clip[2] - clip[0]) * Math.max(0, clip[3] - clip[1]);
      const occluded = visArea >= 16 && op >= 0.05 ? checkOccluded(targetEl, clip) : false;
      const actEl = targetEl.closest('[data-act]');
      const actId = actEl ? (actEl.getAttribute('data-act') || '') : null;
      const s = css(targetEl);
      const visible = (tIsImg ? decoded : (tIsBg ? true : false)) && !loadFailed && op >= 0.05 && visArea >= 16 && !occluded;

      const capScope = a.caption_selector
        ? document.querySelector(a.caption_selector)
        : (targetEl.closest('figure') || actEl || document.body);
      const captionText = capScope ? visibleTextIn(capScope) : '';

      assetSnapshots.push({
        id: a.id,
        mounted: true,
        decoded,
        load_failed: loadFailed,
        visible,
        visible_area: Math.round(visArea),
        occluded,
        opacity: Math.round(op * 10000) / 10000,
        acts: actId ? [actId] : [],
        box: r.width > 0 && r.height > 0 ? [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)] : null,
        doc_box: r.width > 0 && r.height > 0 ? [Math.round(r.left + scrollX), Math.round(r.top + scrollY), Math.round(r.right + scrollX), Math.round(r.bottom + scrollY)] : null,
        object_fit: s.objectFit || 'fill',
        object_position: s.objectPosition || '50% 50%',
        natural_width: natW,
        natural_height: natH,
        caption_text: captionText,
        is_canvas: tIsCanvas,
        is_background: tIsBg,
        in_stage: root ? root.contains(targetEl) : !!targetEl.closest('[data-prism-stage],[data-act]'),
      });
    }
  }

  // Parse color to #RRGGBB using canvas
  const cv = document.createElement('canvas');
  cv.width = 1; cv.height = 1;
  const ctx = cv.getContext('2d', {willReadFrequently: true});
  function colorHex(raw) {
    if (!raw || raw === 'transparent') return null;
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = '#000000';
    ctx.fillStyle = raw;
    ctx.fillRect(0, 0, 1, 1);
    const d = ctx.getImageData(0, 0, 1, 1).data;
    if (d[3] === 0) return null;
    return '#' + [d[0], d[1], d[2]].map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
  }
  function effectiveBg(el) {
    for (let p = el; p; p = p.parentElement) {
      const s = css(p);
      const bg = s.backgroundColor;
      if (bg && bg !== 'transparent' && !/^rgba\(.*,\s*0\)$/.test(bg) && !/\/\s*0(?:\.0+)?%?\s*\)$/.test(bg)) {
        const hx = colorHex(bg);
        if (hx) return hx;
      }
    }
    return '#FFFFFF';
  }

  function intentionallyHidden(el) {
    for (let p = el; p; p = p.parentElement) {
      const s = css(p);
      if (p.matches('[hidden],[inert],[aria-hidden="true"],dialog:not([open]),.sr-only,.visually-hidden') ||
          s.display === 'none' || s.visibility !== 'visible') {
        if (p.hasAttribute('data-act')) continue;
        return true;
      }
      const rect = p.getBoundingClientRect();
      if (rect.width <= 1 && rect.height <= 1 && (s.clip !== 'auto' || s.clipPath !== 'none' || s.overflow === 'hidden')) return true;
      if (p.matches('details:not([open])') && !p.querySelector(':scope > summary')?.contains(el)) return true;
    }
    return false;
  }

  // Text boxes
  const textBoxes = [];
  for (const el of document.querySelectorAll('h1,h2,h3,[role="heading"],main p,article p,section p,[data-act] p,[data-act] h1,[data-act] h2,[data-act] h3')) {
    const txt = (el.textContent || '').trim();
    if (!txt) continue;
    const r = el.getBoundingClientRect();
    const onScreen = r.right > 0 && r.left < vw && r.bottom > 0 && r.top < vh;
    const actEl = actEls.find(act => act.contains(el));
    const actId = actEl ? (actEl.getAttribute('data-act') || '') : null;
    const op = effOpacity(el);
    const s = css(el);
    const isDecorative = el.getAttribute('aria-hidden') === 'true' || el.hasAttribute('data-prism-light') || el.hasAttribute('data-decorative');
    textBoxes.push({
      selector: cssPath(el),
      tag: el.localName,
      text: txt.slice(0, 80),
      rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
      on_screen: onScreen,
      opacity: Math.round(op * 10000) / 10000,
      computed_opacity: Math.round(op * 10000) / 10000,
      act: actId,
      in_act: actEl !== null,
      is_required: el.matches('h1,h2,h3,[role="heading"],p') && !isDecorative,
      is_decorative: isDecorative,
      fg: colorHex(s.color),
      bg: effectiveBg(el),
      font_size: parseFloat(s.fontSize) || 16,
      intentionally_hidden: intentionallyHidden(el),
    });
  }

  // Hit targets in active acts + focus risk in inactive acts
  const hitTargets = [];
  for (const actEl of actEls) {
    const actId = actEl.getAttribute('data-act') || '';
    const inactive = isActInactive(actEl);
    const controls = [...actEl.querySelectorAll('button,a[href],input,select,textarea,[role="button"],[tabindex]:not([tabindex="-1"])')];
    for (const ctrl of controls) {
      if (ctrl.disabled || ctrl.getAttribute('aria-disabled') === 'true') continue;
      if (inactive) {
        const cs = css(ctrl);
        const focusRisk = !actEl.inert && cs.display !== 'none' && cs.visibility !== 'hidden';
        if (focusRisk) {
          hitTargets.push({
            selector: cssPath(ctrl),
            text: (ctrl.textContent || ctrl.getAttribute('aria-label') || '').trim().slice(0, 60),
            act: actId,
            is_active: false,
            rect: null,
            in_viewport: false,
            points_checked: 0,
            blocked_by_inactive: 0,
            blocker_acts: [],
            actionable: null,
            focus_in_inactive: true,
            disabled: false,
          });
        }
        continue;
      }
      const r = ctrl.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) continue;
      const inVp = r.right > 0 && r.left < vw && r.bottom > 0 && r.top < vh;
      if (!inVp) continue;
      const dx = Math.max(1, Math.min(8, r.width * 0.18));
      const dy = Math.max(1, Math.min(8, r.height * 0.18));
      const pts = [
        [(r.left + r.right) / 2, (r.top + r.bottom) / 2],
        [r.left + dx, r.top + dy],
        [r.right - dx, r.top + dy],
        [r.left + dx, r.bottom - dy],
        [r.right - dx, r.bottom - dy],
      ];
      let blockedCount = 0;
      const blockerActs = new Set();
      let checked = 0;
      for (const [x, y] of pts) {
        if (x < 0 || y < 0 || x >= vw || y >= vh) continue;
        checked++;
        const hit = document.elementFromPoint(x, y);
        if (!hit || hit === ctrl || ctrl.contains(hit) || hit.contains(ctrl)) continue;
        const hitAct = hit.closest('[data-act]');
        if (hitAct && hitAct !== actEl && isActInactive(hitAct)) {
          blockedCount++;
          blockerActs.add(hitAct.getAttribute('data-act') || 'inactive');
        }
      }
      hitTargets.push({
        selector: cssPath(ctrl),
        text: (ctrl.textContent || ctrl.getAttribute('aria-label') || '').trim().slice(0, 60),
        act: actId,
        is_active: true,
        rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
        in_viewport: true,
        points_checked: checked,
        blocked_by_inactive: blockedCount,
        blocker_acts: [...blockerActs],
        actionable: blockedCount === 0,
        focus_in_inactive: false,
        disabled: false,
      });
    }
  }

  // Sticky info
  const suspectAncestors = [];
  if (pin) {
    for (let p = pin.parentElement; p && p !== document.documentElement; p = p.parentElement) {
      const s = css(p);
      if (/(hidden|auto|scroll)/.test(s.overflowX) || /(hidden|auto|scroll)/.test(s.overflowY)) {
        suspectAncestors.push({
          selector: cssPath(p),
          overflow_x: s.overflowX,
          overflow_y: s.overflowY,
          height: Math.round(p.getBoundingClientRect().height),
        });
      }
    }
  }
  const pinRect = pin ? pin.getBoundingClientRect() : null;
  const rootRect = root ? root.getBoundingClientRect() : null;
  const stickyInfo = {
    has_stage: !!(root && pin),
    pin_selector: pinSel || (pin ? cssPath(pin) : null),
    root_selector: rootSel || (root ? cssPath(root) : null),
    expected_top: 0,
    observed_top: pinRect ? Math.round(pinRect.top * 100) / 100 : null,
    pin_height: pinRect ? Math.round(pinRect.height) : 0,
    root_height: rootRect ? Math.round(rootRect.height) : 0,
    pin_rect: pinRect ? [pinRect.left, pinRect.top, pinRect.right, pinRect.bottom] : null,
    travel: hasStage ? geometry().travel : 0,
    scroll_y: Math.round(window.scrollY * 100) / 100,
    pin_position: pin ? css(pin).position : null,
    suspect_ancestors: suspectAncestors,
  };

  // Ambient light candidates & all gradient elements
  const stageContainer = pin || root || document.body;
  const stageRect = stageContainer.getBoundingClientRect();
  const stageArea = Math.max(1, stageRect.width * stageRect.height);
  const ambientCandidates = [];
  for (const el of document.querySelectorAll('[data-prism-light]')) {
    const lightType = (el.getAttribute('data-prism-light') || '').trim().toLowerCase();
    const s = css(el);
    const r = el.getBoundingClientRect();
    const areaRatio = (Math.max(0, r.width) * Math.max(0, r.height)) / Math.min(stageArea, vw * vh);
    const bgImg = s.backgroundImage || '';
    const hasRadial = /radial-gradient\(/i.test(bgImg);
    const hasRepeating = /repeating-/i.test(bgImg);
    const hasText = !!(el.textContent || '').trim();
    const hasInteractive = !!el.querySelector('a,button,input,select,textarea,[role="button"]');
    const inStage = !!(root && root.contains(el)) || !!(pin && pin.contains(el));
    ambientCandidates.push({
      selector: cssPath(el),
      light_type: lightType,
      in_stage: inStage,
      has_radial_gradient: hasRadial,
      has_repeating: hasRepeating,
      area_ratio: Math.round(areaRatio * 1000) / 1000,
      has_text_or_interactive: hasText || hasInteractive,
      pointer_events: s.pointerEvents,
      rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
      computed_bg_image: bgImg.slice(0, 300),
      computed_opacity: Math.round(effOpacity(el) * 10000) / 10000,
    });
  }

  const gradientElements = [];
  for (const el of document.querySelectorAll('*')) {
    const bgImg = css(el).backgroundImage || '';
    if (!/gradient\(/i.test(bgImg) || css(el).backgroundClip === 'text' || css(el).webkitBackgroundClip === 'text') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || effOpacity(el) <= 0) continue;
    gradientElements.push({
      selector: cssPath(el),
      light_type: (el.getAttribute('data-prism-light') || '').trim().toLowerCase() || null,
      is_repeating: /repeating-/i.test(bgImg),
    });
  }

  const carrierBoxes = [...scope.querySelectorAll('[data-carrier]')].slice(0, 24).map(el => {
    const r = el.getBoundingClientRect();
    const actEl = el.closest('[data-act]');
    return {
      carrier: el.getAttribute('data-carrier') || '',
      act: actEl ? (actEl.getAttribute('data-act') || '') : null,
      rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
      opacity: Math.round(effOpacity(el) * 10000) / 10000,
    };
  });

  return {
    viewport: [vw, vh],
    carrier_boxes: carrierBoxes,
    active_acts: activeActs,
    act_states: actStates,
    assets: assetSnapshots,
    text_boxes: textBoxes,
    hit_targets: hitTargets,
    sticky_info: stickyInfo,
    ambient_candidates: ambientCandidates,
    gradient_elements: gradientElements,
  };
}"""


_JUMP_CONTROLS = """
  a[href^="#"]:not([href="#"]),
  [aria-haspopup="dialog"], [command="show-modal"], [onclick*="showModal("],
  :is(button,a,[role="button"])[aria-controls]:not([aria-expanded]),
  :is(button,a,[role="button"],[role="link"]):is([data-jump],[data-target],[aria-current]),
  :is(nav,[role="navigation"]):has([aria-current]) :is(button,[role="button"])
"""

_READ_STABILITY_JS = r"""async ({ref, fromY, rootSel, pinSel, timeoutMs, distance}) => {
""" + _STAGE_DOM_JS + r"""
  function onScreen(el) {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight &&
           r.right > 0 && r.left < innerWidth;
  }

  // Wait for both the native scroll (including smooth links) and the damped paint.
  async function settle(nodes) {
    const deadline = performance.now() + timeoutMs;
    let lastY, prev = [], still = 0;
    while (performance.now() < deadline) {
      await new Promise(requestAnimationFrame);
      const p = parseFloat(root?.style.getPropertyValue('--p'));
      const {startY, travel} = geometry();
      const synced = !hasStage || !Number.isFinite(p) || travel <= 1 ||
                     Math.abs(p - clamp((scrollY - startY) / travel)) < .0002;
      const ops = nodes.map(effOpacity);
      const fading = document.getAnimations().some(a => a.playState === 'running' &&
        a.effect?.getTiming().iterations !== Infinity && nodes.some(el => a.effect?.target?.contains(el)) &&
        a.effect.getKeyframes().some(frame => 'opacity' in frame || 'visibility' in frame));
      const stable = synced && !fading && lastY === scrollY && ops.every((v, i) => Math.abs(v - prev[i]) < .001);
      still = stable ? still + 1 : 0;
      if (still >= 4) return true;
      lastY = scrollY;
      prev = ops;
    }
    return false;
  }

  let key = ref.replace(/^#/, '');
  if (ref.startsWith('#')) {
    try { key = decodeURIComponent(key); } catch { return {status:'invalid_target'}; }
  }
  let target = document.getElementById(key) ||
               [...scope.querySelectorAll('[data-act]')].find(el => el.dataset.act === key);
  if (!target && /^[.\[]/.test(ref)) {
    try { target = document.querySelector(ref); } catch (e) {
      if (e.name === 'SyntaxError') return {status:'invalid_target'};
      throw e;
    }
  }
  if (!await settle(target ? [target] : [])) return {status:'landing_unsettled'};
  // aria-current may be the only navigation marker. Resolve the actual destination once.
  if (!target) {
    if (key && (ref.startsWith('#') || fromY === scrollY)) return {status:'no_visible_target'};
    const visibleActs = [...scope.querySelectorAll('[data-act]')].filter(el => onScreen(el) && effOpacity(el) >= .5);
    target = visibleActs.find(el => el.hasAttribute('data-active')) || visibleActs[0] ||
             document.elementsFromPoint(innerWidth / 2, innerHeight / 3)
                     .find(el => el.matches('section,article,header,footer,[role="region"]'));
  }
  if (!target || !onScreen(target)) return {status:'no_visible_target'};
  const landing = {target: target.dataset.act || target.id || key || target.localName, scroll_y: scrollY};

  // Keep the landing nodes even if the active act changes. Ordinary scroll-out is not a fade.
  const nodes = new Set([target]);
  const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);
  for (let n; nodes.size < 64 && (n = walker.nextNode());) {
    const el = n.parentElement;
    if (!n.textContent.trim() || el.closest('nav,button,script,style,svg,figcaption,[aria-hidden="true"],[data-decorative]')) continue;
    if (onScreen(el)) nodes.add(el);
  }
  // A chapter may already be stationary while its inner copy is still fading in.
  if (!await settle([...nodes])) return {...landing, status:'landing_unsettled'};
  const readable = [...nodes].filter(el => effOpacity(el) >= .5);
  if (!readable.length) return {...landing, status:'unreadable_at_landing'};
  const before = readable.map(effOpacity);
  window.scrollBy({top:distance, behavior:'instant'});
  if (!await settle(readable)) return {...landing, status:'scroll_unsettled'};
  const delta = scrollY - landing.scroll_y;
  if (delta <= 0 || delta > distance + .5) return {...landing, status:'scroll_unavailable', scroll_delta:delta};
  const after = readable.map(effOpacity);
  const i = after.indexOf(Math.min(...after));
  return {...landing, status:'measured', scroll_delta:delta, opacity_before:before[i], opacity_after:after[i],
          element:readable[i].id || readable[i].localName};
}"""


def _dialog_observation(page, control, timeout_ms):
    """Exercise the actual dismissal path before another click can hit the backdrop."""
    from playwright.sync_api import TimeoutError as BrowserTimeout

    modal = page.locator("dialog[open]:visible").last
    announced = control.evaluate("""el => el.matches('[aria-haspopup="dialog"],[command="show-modal"],[onclick*="showModal("]') ||
        document.getElementById(el.getAttribute('aria-controls'))?.matches('dialog')""")
    if not modal.is_visible():
        if not announced:
            return None
        try:
            modal.wait_for(state="visible", timeout=timeout_ms)
        except BrowserTimeout:
            return {"status": "dialog_not_opened", "dialog_opened": False,
                    "dialog_closed": False, "focus_returned": False}
    dialog = modal.element_handle()
    page.keyboard.press("Escape")
    try:
        page.wait_for_function("el => !el.open || !el.isConnected", arg=dialog, timeout=min(300, timeout_ms))
    except BrowserTimeout:
        close = dialog.query_selector(
            'form[method="dialog"] button:not([type="button"]), [command="close"], [data-close], '
            'button.close, button[aria-label*="close" i], button[aria-label*="关闭"], '
            'button:text-is("Close"), button:text-is("关闭")')
        if close:
            try:
                close.click(timeout=timeout_ms)
                page.wait_for_function("el => !el.open || !el.isConnected", arg=dialog, timeout=timeout_ms)
            except BrowserTimeout:
                pass
    closed = dialog.evaluate("el => !el.open || !el.isConnected")
    focused = False
    if closed:
        try:
            # Hash navigation and close handlers may move focus on the following frame.
            page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            page.wait_for_function("el => document.activeElement === el", arg=control, timeout=timeout_ms)
            focused = True
        except BrowserTimeout:
            pass
    else:
        # Record a broken dismissal, then unblock the remaining probes.
        dialog.evaluate("el => el.close()")
    return {"status": "dialog_verified" if focused else "dialog_focus_lost" if closed else "dialog_not_closed",
            "dialog_opened": True, "dialog_closed": closed, "focus_returned": focused}


def _probe_read_stability(page, root_sel, pin_sel, timeout_ms):
    """Click local navigation last, outside the timeline/coverage and polarity samples."""
    from playwright.sync_api import TimeoutError as BrowserTimeout

    samples = []
    for control in page.locator(_JUMP_CONTROLS).element_handles():
        if len(samples) >= MAX_READ_PROBES:
            break
        jump = control.evaluate(r"""el => {
          const href = el.getAttribute('href');
          if (!href && el.hasAttribute('aria-controls') &&
              !el.matches('[data-jump],[data-target],[aria-current],[aria-haspopup="dialog"],[command="show-modal"],[onclick*="showModal("]') &&
              !document.getElementById(el.getAttribute('aria-controls'))?.matches('dialog')) return null;
          if ((href && !href.startsWith('#')) || el.matches('[download],[target="_blank"],:disabled,[aria-disabled="true"]') ||
              (el.form && el.type !== 'button') || el.closest('[inert]') ||
              !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) return null;
          const ref = el.dataset.jump || el.dataset.target || el.getAttribute('aria-controls') || href || '';
          return {ref, fromY:scrollY, label:(el.innerText || el.getAttribute('aria-label') || ref).trim().slice(0, 60)};
        }""")
        if jump is None:
            continue
        from_y = jump.pop("fromY")
        try:
            control.click(timeout=timeout_ms)
        except BrowserTimeout:
            samples.append({**jump, "status": "click_timeout"})
            continue
        dialog = _dialog_observation(page, control, timeout_ms)
        if dialog is not None:
            samples.append({**jump, **dialog})
            continue
        observation = page.evaluate(_READ_STABILITY_JS, {
            "ref": jump["ref"], "fromY": from_y, "rootSel": root_sel, "pinSel": pin_sel,
            "timeoutMs": timeout_ms, "distance": READ_SCROLL_PX,
        })
        samples.append({**jump, **observation})
    return tuple(samples)


def _run_ambient_ab_probe(page, candidate, exclude_rects):
    """Capture A/B screenshots toggling a single ambient light layer, always restoring style."""
    selector = candidate["selector"]
    # Snapshot layout rects before toggle
    before_rect = page.evaluate(
        """(sel) => {
          const el = document.querySelector(sel);
          if (!el) return null;
          const r = el.getBoundingClientRect();
          const kids = [...document.querySelectorAll('[data-act] h1,[data-act] h2,[data-act] p,[data-act] button')].slice(0, 16)
            .map(k => { const kr = k.getBoundingClientRect(); return [Math.round(kr.left), Math.round(kr.top), Math.round(kr.width), Math.round(kr.height)]; });
          return {self: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], kids};
        }""",
        selector,
    )
    if before_rect is None:
        return {**candidate, "ab": {"inconclusive": True, "reason": "element_missing"}, "layout_changed": False}

    png_a = page.screenshot(animations="disabled")
    saved = page.evaluate(
        """(sel) => {
          const el = document.querySelector(sel);
          if (!el) return null;
          const prev = {
            bgImage: el.style.getPropertyValue('background-image'),
            bgImagePrio: el.style.getPropertyPriority('background-image'),
            opacity: el.style.getPropertyValue('opacity'),
            opacityPrio: el.style.getPropertyPriority('opacity'),
          };
          el.style.setProperty('background-image', 'none', 'important');
          return prev;
        }""",
        selector,
    )
    try:
        after_rect = page.evaluate(
            """(sel) => {
              const el = document.querySelector(sel);
              if (!el) return null;
              const r = el.getBoundingClientRect();
              const kids = [...document.querySelectorAll('[data-act] h1,[data-act] h2,[data-act] p,[data-act] button')].slice(0, 16)
                .map(k => { const kr = k.getBoundingClientRect(); return [Math.round(kr.left), Math.round(kr.top), Math.round(kr.width), Math.round(kr.height)]; });
              return {self: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], kids};
            }""",
            selector,
        )
        png_b = page.screenshot(animations="disabled")
    finally:
        if saved is not None:
            page.evaluate(
                """({sel, prev}) => {
                  const el = document.querySelector(sel);
                  if (!el) return;
                  if (prev.bgImage) el.style.setProperty('background-image', prev.bgImage, prev.bgImagePrio);
                  else el.style.removeProperty('background-image');
                  if (prev.opacity) el.style.setProperty('opacity', prev.opacity, prev.opacityPrio);
                  else el.style.removeProperty('opacity');
                }""",
                {"sel": selector, "prev": saved},
            )
    diff = _ab_pixel_diff(png_a, png_b, exclude_rects=exclude_rects)
    return {
        **candidate,
        "ab": diff,
        "layout_changed": before_rect != after_rect,
    }


def _run_combined_ambient_ab(page, candidates, exclude_rects):
    """Toggle all structurally eligible ambient layers together to catch additive over-glow."""
    selectors = [c["selector"] for c in candidates]
    png_a = page.screenshot(animations="disabled")
    saved_map = page.evaluate(
        """(sels) => {
          const out = {};
          for (const sel of sels) {
            const el = document.querySelector(sel);
            if (!el) continue;
            out[sel] = {
              bgImage: el.style.getPropertyValue('background-image'),
              bgImagePrio: el.style.getPropertyPriority('background-image'),
            };
            el.style.setProperty('background-image', 'none', 'important');
          }
          return out;
        }""",
        selectors,
    )
    try:
        png_b = page.screenshot(animations="disabled")
    finally:
        page.evaluate(
            """(savedMap) => {
              for (const [sel, prev] of Object.entries(savedMap)) {
                const el = document.querySelector(sel);
                if (!el) continue;
                if (prev.bgImage) el.style.setProperty('background-image', prev.bgImage, prev.bgImagePrio);
                else el.style.removeProperty('background-image');
              }
            }""",
            saved_map,
        )
    return _ab_pixel_diff(png_a, png_b, exclude_rects=exclude_rects)


def _act_opacities(act_states):
    return tuple(
        {
            "id": a["id"],
            "opacity": a["opacity"],
            "computed_opacity": a.get("computed_opacity"),
            "visibility": a.get("visibility"),
            "transitioning": bool(a.get("transitioning")),
        }
        for a in act_states
    )


def _check_click_actionability(page, hit_targets):
    """Run Playwright trial click actionability on targets showing inactive-act point hits."""
    updated = []
    for target in hit_targets:
        if not target.get("is_active") or target.get("blocked_by_inactive", 0) == 0:
            updated.append(target)
            continue
        item = dict(target)
        try:
            page.locator(target["selector"]).first.click(trial=True, timeout=400)
            item["actionable"] = True
        except Exception as exc:
            item["actionable"] = False
            item["action_error"] = str(exc).splitlines()[0][:160]
        updated.append(item)
    return tuple(updated)


def probe_stage(
    page,
    viewport,
    storyboard=None,
    assets=None,
    scroll_scan=None,
    screenshot_dir=None,
    max_samples=MAX_SAMPLES_DEFAULT,
    settle_timeout_ms=SETTLE_TIMEOUT_MS,
):
    """Run multi-state Chromium scroll probing and return an immutable ProbeResult."""
    planned, over_budget, act_ranges = build_sample_plan(
        storyboard=storyboard,
        scroll_scan=scroll_scan,
        max_samples=max_samples,
    )
    stage_cfg = (storyboard or {}).get("stage") or {}
    root_sel = stage_cfg.get("root")
    pin_sel = stage_cfg.get("pin")
    mode = "storyboard" if storyboard is not None else "scroll_scan"
    windows = compute_transition_windows(storyboard)

    if screenshot_dir is not None:
        shot_dir = Path(screenshot_dir)
        shot_dir.mkdir(parents=True, exist_ok=True)
    else:
        shot_dir = None

    snapshots = []
    unsettled = []
    reached_acts = set()
    sticky_by_p = {}
    ambient_probes = []
    combined_ambient = None
    ambient_done = False

    for idx, progress in enumerate(planned):
        edge = _edge_for_progress(windows, progress)
        settle = page.evaluate(
            _SCROLL_AND_SETTLE_JS,
            {
                "progress": progress,
                "rootSel": root_sel,
                "pinSel": pin_sel,
                "timeoutMs": settle_timeout_ms,
                "decodeTimeoutMs": ASSET_DECODE_TIMEOUT_MS,
                "relaxed": edge is not None,
            },
        )
        dom = page.evaluate(
            _COLLECT_DOM_SNAPSHOT_JS,
            {"assets": assets or [], "rootSel": root_sel, "pinSel": pin_sel},
        )
        hit_targets = _check_click_actionability(page, dom["hit_targets"])
        png_bytes = page.screenshot(animations="disabled")
        shot_path = None
        if shot_dir is not None:
            out_file = shot_dir / f"sample_{idx:02d}_p{int(round(progress * 100)):03d}.png"
            out_file.write_bytes(png_bytes)
            shot_path = str(out_file)

        bg_samples = _sample_background_from_png(
            png_bytes,
            tuple(dom["viewport"]),
            dom["text_boxes"],
            dom["assets"],
        )

        # Capture ambient A/B on the first settled state where candidates exist
        if not ambient_done and dom["ambient_candidates"]:
            ambient_done = True
            text_rects = [t["rect"] for t in dom["text_boxes"] if t.get("on_screen") and t.get("computed_opacity", 0) >= 0.05]
            for cand in dom["ambient_candidates"]:
                if cand.get("has_radial_gradient") and cand.get("in_stage") and not cand.get("has_repeating"):
                    ambient_probes.append(_run_ambient_ab_probe(page, cand, text_rects))
                else:
                    ambient_probes.append({**cand, "ab": {"inconclusive": True, "reason": "structural_ineligible"}, "layout_changed": False})
            eligible_for_combo = [p for p in ambient_probes if not p["ab"].get("inconclusive") and not p["has_text_or_interactive"]]
            if len(eligible_for_combo) >= 2:
                combined_ambient = _run_combined_ambient_ab(page, eligible_for_combo, text_rects)

        active_acts = tuple(dom["active_acts"])
        for aid in active_acts:
            reached_acts.add(aid)

        sticky_info = dict(dom["sticky_info"])
        sticky_info["progress"] = progress
        sticky_info["start_y"] = settle["start_y"]
        sticky_info["target_y"] = settle["target_y"]
        sticky_info["actual_progress"] = round(float(settle["actual_progress"]), 4)
        if progress in STICKY_PROBE_DEPTHS:
            sticky_by_p[progress] = sticky_info

        if not settle["settled"]:
            unsettled.append({
                "act": active_acts[0] if active_acts else None,
                "target_progress": progress,
                "actual_progress": round(float(settle["actual_progress"]), 4),
                "p_var": settle.get("p_var"),
                "reason": settle.get("settle_reason"),
            })

        snapshots.append(
            StageSnapshot(
                viewport=tuple(viewport),
                requested_progress=progress,
                actual_progress=round(float(settle["actual_progress"]), 4),
                scroll_y=round(float(settle["scroll_y"]), 2),
                active_acts=active_acts,
                settled=bool(settle["settled"]),
                assets=tuple(dom["assets"]),
                text_boxes=tuple(dom["text_boxes"]),
                hit_targets=hit_targets,
                sticky_info=sticky_info,
                ambient_candidates=tuple(dom["ambient_candidates"]),
                background_samples=bg_samples,
                screenshot_path=shot_path,
                p_var=settle.get("p_var"),
                settle_reason=settle.get("settle_reason"),
                act_states=tuple(dom["act_states"]),
                gradient_elements=tuple(dom["gradient_elements"]),
                act_opacities=_act_opacities(dom["act_states"]),
                carrier_boxes=tuple(dom.get("carrier_boxes") or ()),
                transition_edge=edge,
            )
        )

    # Probe exact sticky depths (0.20, 0.50, 0.80) if missing from main plan.
    if storyboard is not None and snapshots and snapshots[0].sticky_info.get("has_stage"):
        for target_p in STICKY_PROBE_DEPTHS:
            if target_p in sticky_by_p:
                continue
            settle = page.evaluate(
                _SCROLL_AND_SETTLE_JS,
                {
                    "progress": target_p,
                    "rootSel": root_sel,
                    "pinSel": pin_sel,
                    "timeoutMs": min(settle_timeout_ms, 800),
                    "decodeTimeoutMs": 400,
                },
            )
            sticky_by_p[target_p] = {
                **snapshots[0].sticky_info,
                **settle,
                "progress": target_p,
                "actual_progress": round(float(settle["actual_progress"]), 4),
            }

    sticky_probes = tuple(sticky_by_p[p] for p in sorted(sticky_by_p))
    act_coverage = {}
    for act_id in act_ranges:
        act_coverage[act_id] = act_id in reached_acts
    settled_samples = sum(1 for s in snapshots if s.settled)
    scan_status = "incomplete" if (over_budget or unsettled) else "complete"
    read_probes = ()
    if storyboard is not None or scroll_scan is not None:
        read_probes = _probe_read_stability(page, root_sel, pin_sel, settle_timeout_ms)

    return ProbeResult(
        snapshots=tuple(snapshots),
        scan_status=scan_status,
        planned_samples=len(planned),
        settled_samples=settled_samples,
        act_coverage=act_coverage,
        act_ranges={k: [round(v[0], 4), round(v[1], 4)] for k, v in act_ranges.items()},
        sticky_probes=sticky_probes,
        ambient_probes=tuple(ambient_probes),
        combined_ambient_probe=combined_ambient,
        unsettled=tuple(unsettled),
        reached_acts=tuple(sorted(reached_acts)),
        over_budget=over_budget,
        mode=mode,
        read_probes=read_probes,
    )


def has_stage_bound_assets(page, unmatched_ids, assets):
    """Conservative check: True if any unmatched asset node lives inside [data-prism-stage] or [data-act]."""
    return bool(
        page.evaluate(
            """({ids, assets}) => {
              const byId = new Map((assets || []).map(a => [a.id, a]));
              for (const id of ids) {
                const a = byId.get(id) || {id};
                const sel = a.selector || ('#' + CSS.escape(id) + ',[data-asset="' + CSS.escape(id) + '"]');
                let nodes = [];
                try { nodes = [...document.querySelectorAll(sel)]; } catch {}
                if (nodes.some(el => el.closest('[data-prism-stage],[data-act],[data-prism-story]'))) {
                  return true;
                }
              }
              return false;
            }""",
            {"ids": list(unmatched_ids), "assets": list(assets or [])},
        )
    )


def capture_stage_for_inspect(
    page,
    viewport,
    storyboard,
    out_dir,
    assets=None,
    settle_timeout_ms=SETTLE_TIMEOUT_MS,
):
    """Capture one settled screenshot per act midpoint for inspect --storyboard."""
    out_dir = Path(out_dir)
    stage_dir = out_dir / "stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    act_ranges = compute_act_ranges(storyboard)
    stage_cfg = (storyboard or {}).get("stage") or {}
    root_sel = stage_cfg.get("root")
    pin_sel = stage_cfg.get("pin")

    shots = []
    unsettled = []
    for idx, (act_id, (start, end, custom)) in enumerate(act_ranges.items(), 1):
        target_p = custom if custom is not None else round((start + end) / 2.0, 4)
        settle = page.evaluate(
            _SCROLL_AND_SETTLE_JS,
            {
                "progress": target_p,
                "rootSel": root_sel,
                "pinSel": pin_sel,
                "timeoutMs": settle_timeout_ms,
                "decodeTimeoutMs": ASSET_DECODE_TIMEOUT_MS,
            },
        )
        dom = page.evaluate(
            _COLLECT_DOM_SNAPSHOT_JS,
            {"assets": assets or [], "rootSel": root_sel, "pinSel": pin_sel},
        )
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", act_id).strip("-") or f"act-{idx}"
        shot_file = stage_dir / f"{idx:02d}-{slug}.png"
        png = page.screenshot(animations="disabled")
        shot_file.write_bytes(png)
        if not settle["settled"]:
            unsettled.append({
                "act": act_id,
                "target_progress": target_p,
                "actual_progress": round(float(settle["actual_progress"]), 4),
            })
        shots.append({
            "index": idx,
            "act_id": act_id,
            "range": [round(start, 4), round(end, 4)],
            "target_progress": target_p,
            "actual_progress": round(float(settle["actual_progress"]), 4),
            "scroll_y": round(float(settle["scroll_y"]), 2),
            "settled": bool(settle["settled"]),
            "active_acts": dom["active_acts"],
            "file": str(shot_file.resolve()),
            "assets_exposed": sorted({a["id"] for a in dom["assets"] if a.get("visible")}),
        })
    return {
        "viewport": list(viewport),
        "scan_status": "incomplete" if unsettled else "complete",
        "planned_samples": len(act_ranges),
        "settled_samples": sum(1 for s in shots if s["settled"]),
        "act_coverage": {s["act_id"]: (s["act_id"] in s["active_acts"] or bool(s["settled"])) for s in shots},
        "shots": shots,
        "unsettled": unsettled,
    }


def capture_transitions_for_inspect(
    page,
    viewport,
    storyboard,
    out_dir,
    assets=None,
    settle_timeout_ms=SETTLE_TIMEOUT_MS,
):
    """Capture a 5-frame horizontal film strip per act boundary into out_dir/transitions/."""
    from PIL import Image, ImageDraw, ImageFont

    trans_dir = Path(out_dir) / "transitions"
    trans_dir.mkdir(parents=True, exist_ok=True)
    stage_cfg = (storyboard or {}).get("stage") or {}
    root_sel = stage_cfg.get("root")
    pin_sel = stage_cfg.get("pin")
    strips = []
    for idx, window in enumerate(compute_transition_windows(storyboard), 1):
        frames = []
        images = []
        for q in transition_sample_points(window, STRIP_FRACTIONS):
            settle = page.evaluate(
                _SCROLL_AND_SETTLE_JS,
                {
                    "progress": q,
                    "rootSel": root_sel,
                    "pinSel": pin_sel,
                    "timeoutMs": settle_timeout_ms,
                    "decodeTimeoutMs": ASSET_DECODE_TIMEOUT_MS,
                    "relaxed": True,
                },
            )
            dom = page.evaluate(
                _COLLECT_DOM_SNAPSHOT_JS,
                {"assets": assets or [], "rootSel": root_sel, "pinSel": pin_sel},
            )
            with Image.open(BytesIO(page.screenshot(animations="disabled"))) as im:
                tile = im.convert("RGB")
            tile.thumbnail((360, 240), Image.Resampling.LANCZOS)
            images.append(tile)
            frames.append({
                "progress": q,
                "actual_progress": round(float(settle["actual_progress"]), 4),
                "settled": bool(settle["settled"]),
                "active_acts": dom["active_acts"],
                "acts": {
                    a["id"]: {"opacity": a["opacity"], "visibility": a.get("visibility"),
                              "transitioning": bool(a.get("transitioning"))}
                    for a in dom["act_states"] if a["id"] in (window["from"], window["to"])
                },
            })
        tw = max(im.width for im in images)
        th = max(im.height for im in images)
        pad, top, label_h = 16, 34, 40
        strip = Image.new("RGB", (pad + len(images) * (tw + pad), top + th + label_h), "#eeefed")
        draw = ImageDraw.Draw(strip)
        title = ImageFont.load_default(size=14)
        tick = ImageFont.load_default(size=11)
        device = window["device"] or "undeclared"
        draw.text((pad, 10), f"{window['edge']}  boundary={window['boundary']}  span={window['span']}  device={device}",
                  font=title, fill="#27302f")
        for i, (im, fr) in enumerate(zip(images, frames)):
            x = pad + i * (tw + pad)
            strip.paste(im, (x, top))
            ops = " ".join(f"{k}={v['opacity']:.2f}{'*' if v['transitioning'] else ''}" for k, v in fr["acts"].items())
            draw.text((x, top + th + 6), f"p={fr['progress']:.3f}", font=tick, fill="#27302f")
            draw.text((x, top + th + 21), ops[:60], font=tick, fill="#465350")
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", f"{window['from']}_to_{window['to']}").strip("-") or f"edge-{idx}"
        out_file = trans_dir / f"{idx:02d}-{slug}.png"
        strip.save(out_file)
        strips.append({**window, "index": idx, "file": str(out_file.resolve()), "frames": frames})
    return strips
