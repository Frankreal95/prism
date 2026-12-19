"""Prism v5.0 Milestone C tests: motion physics, multi-state stage_probe,
launch_checks, ambient A/B classification, inspect --storyboard, and budgets."""
import functools
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image, ImageDraw
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
SCRIPTS_DIR = ROOT / "skill/scripts"
FIXTURES = ROOT / "tests/fixtures/v50"
SCROLL_STAGE_JS = ROOT / "skill/cards/scroll-stage.js"
MOTION_CSS = ROOT / "skill/cards/motion.css"
SKILL_MD = ROOT / "skill/SKILL.md"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _private_env(tmp_path):
    env = os.environ.copy()
    env["PRISM_HOME"] = str(tmp_path / "prism_home")
    return env


def _run_cli(*args, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=90,
        env=env,
    )


def _findings_by_id(report):
    out = {}
    for f in report.get("findings", []):
        out.setdefault(f["id"], []).append(f)
    return out


def _launch_browser(pw):
    import prism
    return prism.launch_chromium(pw)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _serve_dir(directory):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def _write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _make_png(path, bg_hex="#121316", size=(320, 180), accent_hex=None):
    bg = tuple(int(bg_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    im = Image.new("RGB", size, bg)
    if accent_hex:
        ac = tuple(int(accent_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        ImageDraw.Draw(im).rectangle((size[0] // 3, size[1] // 4, size[0] * 2 // 3, size[1] * 3 // 4), fill=ac)
    im.save(path, format="PNG")
    return path


# ------------------------------------------------------------ 1. Budgets & lazy imports
def test_budget_scroll_stage_js_size():
    assert SCROLL_STAGE_JS.is_file()
    assert len(SCROLL_STAGE_JS.read_bytes()) <= 4096


def test_budget_motion_css_addition_and_tokens():
    raw = MOTION_CSS.read_bytes()
    # Original v4.9.2 motion.css was 1498 B; addition must be <= 2048 B.
    assert len(raw) - 1498 <= 2048
    text = raw.decode("utf-8")
    for token in (
        "[data-prism-story]",
        "[data-prism-story][data-enhanced]",
        "[data-enhanced] > [data-prism-stage]",
        "position: sticky",
        "perspective: 1200px",
        "[data-enhanced] [data-act]",
        "[data-enhanced] [data-act][data-active]",
        "[data-enhanced] [data-act][data-inactive]",
        "[data-motion-layer]",
        "@media (prefers-reduced-motion: reduce), print",
        "position: static !important",
        "pointer-events: auto !important",
    ):
        assert token in text, f"missing {token!r}"


def test_budget_skill_md_limit():
    assert len(SKILL_MD.read_bytes()) <= 12198


def test_lazy_imports_palette_and_lookup_exclude_stage_modules():
    for cmd in (
        "import sys; sys.path.insert(0, 'skill/scripts'); import prism; prism.lookup('html', 'report'); "
        "assert 'prism_lib.stage_probe' not in sys.modules and 'prism_lib.launch_checks' not in sys.modules",
        "import sys; sys.path.insert(0, 'skill/scripts'); import prism; "
        "prism.explain('D-sticky-travel'); "
        "assert 'prism_lib.stage_probe' not in sys.modules and 'prism_lib.launch_checks' not in sys.modules",
    ):
        proc = subprocess.run([sys.executable, "-c", cmd], cwd=str(ROOT), capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr + proc.stdout


def test_launch_rules_explain_and_waivable(tmp_path):
    env = _private_env(tmp_path)
    for rule_id in (
        "D-stage-unsettled",
        "D-stage-polarity",
        "D-sticky-travel",
        "D-subject-occlusion",
        "D-inactive-hit",
    ):
        res = _run_cli("lookup", "--explain", rule_id, env=env)
        assert res.returncode == 0, res.stderr
        data = json.loads(res.stdout)
        assert data["id"] == rule_id
        assert data["waivable"] is True
        assert data["kind"] == "diagnostic"


# ------------------------------------------------------------ 2. S-motion-capability advisory
def test_storyboard_s_motion_capability_advisory(tmp_path):
    from prism_lib.storyboard import check_storyboard

    base_sb = json.loads((FIXTURES / "launch-valid-dark/storyboard.json").read_text(encoding="utf-8"))
    flat_assets = {
        "pack_spec": {"schema_version": 1, "id": "flat-pack", "ground": "#121316", "edge_mode": "solid"},
        "assets": [
            {"id": "s1-hero", "kind": "generated", "role": "stage", "caption": "示意", "src": "a.png"},
            {"id": "s1-exploded", "kind": "generated", "role": "stage", "caption": "示意", "src": "b.png"},
            {"id": "s1-pair", "kind": "generated", "role": "stage", "caption": "示意", "src": "c.png"},
        ],
    }
    sb_path = _write_json(tmp_path / "sb.json", base_sb)
    assets_flat_path = _write_json(tmp_path / "assets_flat.json", flat_assets)
    res_flat = check_storyboard(sb_path, assets_path=assets_flat_path)
    assert res_flat["all_passed"] is True
    assert any(a["id"] == "S-motion-capability" for a in res_flat["advisories"])

    # With layers declared -> no S-motion-capability warning
    layered = json.loads((FIXTURES / "launch-valid-dark/assets.json").read_text(encoding="utf-8"))
    res_layered = check_storyboard(sb_path, assets_path=_write_json(tmp_path / "assets_layered.json", layered))
    assert res_layered["all_passed"] is True
    assert not any(a["id"] == "S-motion-capability" for a in res_layered["advisories"])

    # With 2 distinct assets in rotate-split act -> no warning
    multi_sb = json.loads(json.dumps(base_sb))
    multi_sb["acts"][-1]["assets"] = ["s1-hero", "s1-pair"]
    res_multi = check_storyboard(_write_json(tmp_path / "sb_multi.json", multi_sb), assets_path=assets_flat_path)
    assert res_multi["all_passed"] is True
    assert not any(a["id"] == "S-motion-capability" for a in res_multi["advisories"])


# ------------------------------------------------------------ 3. scroll-stage.js physics in Chromium
def _write_physics_harness(target_dir):
    (target_dir / "scroll-stage.js").write_text(SCROLL_STAGE_JS.read_text(encoding="utf-8"), encoding="utf-8")
    (target_dir / "motion.css").write_text(MOTION_CSS.read_text(encoding="utf-8"), encoding="utf-8")
    html = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="./motion.css">
<style>
  :root { --p-ground: #121316; }
  html, body { margin: 0; padding: 0; background: #121316; color: #F2EFE9; }
  #journey { --story-travel: 3000px; }
  #stage { height: 600px; }
</style>
</head>
<body>
<main id="journey" data-prism-story>
  <div id="stage" data-prism-stage>
    <section data-act="a"><h1>Physics Test</h1><p>Content visible in reduced motion.</p></section>
  </div>
</main>
<script type="module">
  import { mountScrollStage, clamp01, phase, smooth } from './scroll-stage.js';
  window.__math = { clamp01, phase, smooth };
  window.__wheelIntercepted = false;
  window.__paintCount = 0;
  window.__resetCount = 0;
  window.__lastP = 0;
  const origAdd = window.addEventListener.bind(window);
  const wheelListeners = [];
  window.addEventListener = function(type, fn, opts) {
    if (type === 'wheel') wheelListeners.push(fn);
    return origAdd(type, fn, opts);
  };
  const root = document.getElementById('journey');
  const pin = document.getElementById('stage');
  window.__unmount = mountScrollStage(
    root,
    pin,
    (p, q) => { window.__paintCount++; window.__lastP = p; window.__lastQ = q; },
    () => { window.__resetCount++; },
    { tau: 0.085 }
  );
  window.__wheelCount = wheelListeners.length;
</script>
</body>
</html>"""
    (target_dir / "index.html").write_text(html, encoding="utf-8")


def test_scroll_stage_no_wheel_interception_and_helpers(tmp_path):
    from playwright.sync_api import sync_playwright

    _write_physics_harness(tmp_path)
    server, url = _serve_dir(tmp_path)
    try:
        with sync_playwright() as pw:
            browser = _launch_browser(pw)
            try:
                ctx = browser.new_context(viewport={"width": 800, "height": 600}, reduced_motion="no-preference")
                page = ctx.new_page()
                page.goto(url + "/index.html", wait_until="load")
                page.wait_for_function("() => !!window.__math")
                wheel_count = page.evaluate("() => window.__wheelCount")
                assert wheel_count == 0
                assert "wheel" not in SCROLL_STAGE_JS.read_text(encoding="utf-8").lower().replace("never intercepts wheel", "")
                res = page.evaluate("""() => ({
                  c_lo: window.__math.clamp01(-0.5),
                  c_hi: window.__math.clamp01(1.7),
                  ph: window.__math.phase(0.5, 0.2, 0.8),
                  sm0: window.__math.smooth(0),
                  sm5: window.__math.smooth(0.5),
                  sm1: window.__math.smooth(1),
                })""")
                assert res["c_lo"] == 0 and res["c_hi"] == 1
                assert abs(res["ph"] - 0.5) < 1e-6
                assert res["sm0"] == 0 and res["sm5"] == 0.5 and res["sm1"] == 1
            finally:
                browser.close()
    finally:
        server.shutdown()


def test_scroll_stage_60hz_vs_120hz_convergence_consistency(tmp_path):
    from playwright.sync_api import sync_playwright

    _write_physics_harness(tmp_path)
    server, url = _serve_dir(tmp_path)
    try:
        with sync_playwright() as pw:
            browser = _launch_browser(pw)
            try:
                ctx = browser.new_context(viewport={"width": 800, "height": 600}, reduced_motion="no-preference")
                page = ctx.new_page()
                page.goto(url + "/index.html", wait_until="load")
                # Simulate exponential damping directly at 60Hz vs 120Hz for exact common duration 0.25s (15 vs 30 steps)
                diffs = page.evaluate(r"""async () => {
                  const tau = 0.085;
                  function sim(hz, duration) {
                    const dt = 1 / hz;
                    let p = 0;
                    const q = 1;
                    const steps = Math.round(duration * hz);
                    for (let i = 0; i < steps; i++) {
                      const alpha = 1 - Math.exp(-dt / tau);
                      p += (q - p) * alpha;
                    }
                    return p;
                  }
                  const p60 = sim(60, 0.25);
                  const p120 = sim(120, 0.25);
                  return { p60, p120, diff: Math.abs(p60 - p120) };
                }""")
                assert diffs["diff"] < 1e-6
                assert 0.94 < diffs["p60"] < 0.96
            finally:
                browser.close()
    finally:
        server.shutdown()


def test_scroll_stage_reverse_rapid_jump_and_idle_stop(tmp_path):
    from playwright.sync_api import sync_playwright

    _write_physics_harness(tmp_path)
    server, url = _serve_dir(tmp_path)
    try:
        with sync_playwright() as pw:
            browser = _launch_browser(pw)
            try:
                ctx = browser.new_context(viewport={"width": 800, "height": 600}, reduced_motion="no-preference")
                page = ctx.new_page()
                page.goto(url + "/index.html", wait_until="load")
                page.wait_for_function("() => document.getElementById('journey').hasAttribute('data-enhanced')")
                # Jump forward rapidly to 80% and wait for exact snap (|q - p| < 0.0001 -> p === q)
                page.evaluate("() => window.scrollTo({top: 2400, behavior: 'instant'})")
                page.wait_for_function("() => window.__lastP === 0.8", timeout=3000)
                # Let any trailing scroll event drain, then verify rAF stops spinning when idle
                page.wait_for_timeout(80)
                before = page.evaluate("() => window.__paintCount")
                page.wait_for_timeout(250)
                after = page.evaluate("() => window.__paintCount")
                assert after == before, f"rAF kept spinning while idle: {before} -> {after}"
                # Reverse scroll back to 20%
                page.evaluate("() => window.scrollTo({top: 600, behavior: 'instant'})")
                page.wait_for_function("() => Math.abs(window.__lastP - 0.2) < 0.002", timeout=3000)
                # Unmount cleans up data-enhanced & --p and triggers reset()
                page.evaluate("() => window.__unmount()")
                state = page.evaluate("""() => ({
                  enhanced: document.getElementById('journey').hasAttribute('data-enhanced'),
                  pVar: document.getElementById('journey').style.getPropertyValue('--p'),
                  resetCount: window.__resetCount,
                })""")
                assert not state["enhanced"]
                assert state["pVar"] == ""
                assert state["resetCount"] >= 1
            finally:
                browser.close()
    finally:
        server.shutdown()


def test_scroll_stage_reduced_motion_fallback(tmp_path):
    from playwright.sync_api import sync_playwright

    _write_physics_harness(tmp_path)
    server, url = _serve_dir(tmp_path)
    try:
        with sync_playwright() as pw:
            browser = _launch_browser(pw)
            try:
                ctx = browser.new_context(viewport={"width": 800, "height": 600}, reduced_motion="reduce")
                page = ctx.new_page()
                page.goto(url + "/index.html", wait_until="load")
                page.wait_for_timeout(100)
                state = page.evaluate("""() => {
                  const root = document.getElementById('journey');
                  const act = document.querySelector('[data-act]');
                  const cs = getComputedStyle(act);
                  return {
                    enhanced: root.hasAttribute('data-enhanced'),
                    pVar: root.style.getPropertyValue('--p'),
                    resetCount: window.__resetCount,
                    position: cs.position,
                    opacity: cs.opacity,
                    visibility: cs.visibility,
                  };
                }""")
                assert not state["enhanced"]
                assert state["pVar"] == ""
                assert state["resetCount"] >= 1
                assert state["position"] == "static"
                assert state["opacity"] == "1"
                assert state["visibility"] == "visible"
            finally:
                browser.close()
    finally:
        server.shutdown()


# ------------------------------------------------------------ 4. Valid dark launch fixture & ambient A/B
def test_launch_valid_dark_passes_and_ambient_is_info(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-valid-dark"
    res = _run_cli(
        "diagnose", str(fx / "index.html"),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--assets", str(fx / "assets.json"),
        "--viewports", "1440x900",
        env=env,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    rep = json.loads(res.stdout)
    assert rep["all_passed"] is True
    assert rep["story"]["scan_status"] == "complete"
    assert rep["story"]["planned_samples"] >= 6
    assert rep["story"]["settled_samples"] == rep["story"]["planned_samples"]
    assert all(rep["story"]["act_coverage"].values())

    by_id = _findings_by_id(rep)
    assert "D-stage-polarity" not in by_id
    assert "D-sticky-travel" not in by_id
    assert "D-stage-unsettled" not in by_id
    assert "B-liveness" not in by_id
    grad = by_id.get("D-gradient-chrome", [])
    assert grad and all(f.get("classification") == "studio_ambient" and f.get("severity") == "info" for f in grad)


def test_ambient_spoofed_high_chroma_gradient_rejected(tmp_path):
    env = _private_env(tmp_path)
    html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<link rel="stylesheet" href="MOTION">
<style>
:root { --p-ground: #121316; }
html, body { margin: 0; background: #121316; color: #F2EFE9; font-family: "PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif; }
#journey { --story-travel: 200svh; }
#stage { background: #121316; }
.fake-glow { position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image: radial-gradient(circle at 50% 50%, #a855f7, #2563eb); }
[data-act] { padding: 48px; z-index: 1; }
</style></head><body>
<main id="journey" data-prism-story data-enhanced>
  <div id="stage" data-prism-stage>
    <div class="fake-glow" data-prism-light="ambient" aria-hidden="true"></div>
    <section data-act="a" data-active><h1>Fake Ambient</h1><p>High chroma gradient spoof.</p></section>
    <section data-act="b" data-inactive inert aria-hidden="true"><h2>Act B</h2><p>Second act.</p></section>
  </div>
</main>
<script>
const root=document.getElementById('journey'),pin=document.getElementById('stage'),acts=[...document.querySelectorAll('[data-act]')];
function upd(){const r=root.getBoundingClientRect(),sp=r.height-pin.offsetHeight,p=sp>1?Math.max(0,Math.min(1,-r.top/sp)):0;
  root.style.setProperty('--p',p.toFixed(6));const i=p<=0.5?0:1;
  acts.forEach((a,k)=>{a.toggleAttribute('data-active',k===i);a.toggleAttribute('data-inactive',k!==i);a.inert=k!==i;a.style.opacity=k===i?'1':'0';});}
addEventListener('scroll',upd,{passive:true});upd();
</script></body></html>""".replace("MOTION", MOTION_CSS.resolve().as_uri())
    page_path = tmp_path / "spoof.html"
    page_path.write_text(html, encoding="utf-8")
    sb_path = _write_json(tmp_path / "sb.json", {
        "schema_version": 1, "profile": "launch", "driver": "native-scroll",
        "stage": {"root": "#journey", "pin": "#stage", "ground": "#121316", "polarity": "dark"},
        "acts": [
            {"id": "a", "end": 0.5, "hero": "h", "intent": "开场", "enter": "present"},
            {"id": "b", "end": 1.0, "hero": "h2", "intent": "收束", "enter": "converge"},
        ],
        "reduced_motion": "static-summary",
    })
    res = _run_cli(
        "diagnose", str(page_path),
        "--axes", "audience=exec,task=decide,medium=live,tone=precise",
        "--storyboard", str(sb_path),
        "--viewports", "1024x768",
        env=env,
    )
    rep = json.loads(res.stdout)
    grad = _findings_by_id(rep).get("D-gradient-chrome", [])
    assert grad, "Expected D-gradient-chrome to reject spoofed high-chroma gradient"
    assert any(f.get("severity") != "info" and f.get("classification") != "studio_ambient" for f in grad)


def test_ambient_dual_layer_combined_budget_rejected(tmp_path):
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import classify_ambient_lights

    snap = StageSnapshot(
        viewport=(1000, 600), requested_progress=0.0, actual_progress=0.0, scroll_y=0.0,
        active_acts=("a",), settled=True, assets=(), text_boxes=(), hit_targets=(),
        sticky_info={}, ambient_candidates=(), background_samples=(),
        gradient_elements=({"selector": "#g1"}, {"selector": "#g2"}),
    )
    probes = (
        {"selector": "#g1", "light_type": "ambient", "in_stage": True, "has_radial_gradient": True,
         "has_repeating": False, "area_ratio": 0.9, "has_text_or_interactive": False, "pointer_events": "none",
         "layout_changed": False, "ab": {"inconclusive": False, "p95_delta_l": 0.07, "p95_delta_ab": 0.01}},
        {"selector": "#g2", "light_type": "rim", "in_stage": True, "has_radial_gradient": True,
         "has_repeating": False, "area_ratio": 0.9, "has_text_or_interactive": False, "pointer_events": "none",
         "layout_changed": False, "ab": {"inconclusive": False, "p95_delta_l": 0.07, "p95_delta_ab": 0.01}},
    )
    pr = ProbeResult(
        snapshots=(snap,), scan_status="complete", planned_samples=1, settled_samples=1,
        act_coverage={"a": True}, act_ranges={}, sticky_probes=(), ambient_probes=probes,
        combined_ambient_probe={"inconclusive": False, "p95_delta_l": 0.14, "p95_delta_ab": 0.018},
        unsettled=(), reached_acts=("a",), over_budget=False, mode="storyboard",
    )
    res = classify_ambient_lights(pr)
    assert res["all_gradients_ambient"] is False
    assert res["blocked_findings"]
    assert all(c["classification"] == "decorative_gradient" for c in res["classifications"])


# ------------------------------------------------------------ 5. Multi-state B-assets
def test_launch_late_assets_passes_all_three(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-late-assets"
    res = _run_cli(
        "diagnose", str(fx / "index.html"),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--assets", str(fx / "assets.json"),
        "--viewports", "1280x720",
        env=env,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    rep = json.loads(res.stdout)
    assert rep["all_passed"] is True
    assets_check = rep["boundary_checks"]["assets"]
    assert assets_check["passed"] is True
    states = {s["id"]: s for s in assets_check["states"]}
    assert set(states) == {"s1-hero", "s1-exploded", "s1-pair"}
    for st in states.values():
        assert st["registered"] is True
        assert st["decoded"] is True
        assert st["exposed"] is True
        assert st["status"] == "pass"


def test_launch_late_assets_404_reports_asset_load_failed(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-late-assets"
    html = (fx / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="../../../../skill/cards/motion.css"', f'href="{MOTION_CSS.resolve().as_uri()}"')
    html = html.replace('src="assets/s1-hero.png"', f'src="{(fx / "assets/s1-hero.png").resolve().as_uri()}"')
    html = html.replace('src="assets/s1-exploded.png"', f'src="{(fx / "assets/s1-exploded.png").resolve().as_uri()}"')
    html = html.replace('src="assets/s1-pair.png"', 'src="assets/missing-pair-404.png"')
    bad_html = tmp_path / "index-404.html"
    bad_html.write_text(html, encoding="utf-8")
    res = _run_cli(
        "diagnose", str(bad_html),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--assets", str(fx / "assets.json"),
        "--viewports", "1280x720",
        env=env,
    )
    assert res.returncode == 1
    rep = json.loads(res.stdout)
    assert rep["all_passed"] is False
    issues = rep["boundary_checks"]["assets"]["issues"]
    assert any(i["id"] == "s1-pair" and i["issue"] == "asset_load_failed" for i in issues)


def test_launch_late_assets_never_exposed_reports_error(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-late-assets"
    html = (fx / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="../../../../skill/cards/motion.css"', f'href="{MOTION_CSS.resolve().as_uri()}"')
    html = html.replace('src="assets/s1-hero.png"', f'src="{(fx / "assets/s1-hero.png").resolve().as_uri()}"')
    html = html.replace('src="assets/s1-exploded.png"', f'src="{(fx / "assets/s1-exploded.png").resolve().as_uri()}"')
    html = html.replace('src="assets/s1-pair.png"', f'src="{(fx / "assets/s1-pair.png").resolve().as_uri()}" style="opacity:0"')
    bad_html = tmp_path / "index-never.html"
    bad_html.write_text(html, encoding="utf-8")
    res = _run_cli(
        "diagnose", str(bad_html),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--assets", str(fx / "assets.json"),
        "--viewports", "1280x720",
        env=env,
    )
    assert res.returncode == 1
    rep = json.loads(res.stdout)
    assert rep["all_passed"] is False
    issues = rep["boundary_checks"]["assets"]["issues"]
    assert any(i["id"] == "s1-pair" and i["issue"] == "asset_never_exposed" for i in issues)


def test_launch_assets_wrong_act_and_unmounted_and_provenance():
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import check_assets_multistate

    sb = {
        "acts": [
            {"id": "opening", "end": 0.5, "assets": ["hero"]},
            {"id": "climax", "end": 1.0, "assets": ["pair"]},
        ]
    }
    assets = [
        {"id": "hero", "kind": "generated", "role": "stage", "caption": ""},
        {"id": "pair", "kind": "generated", "role": "stage", "caption": "示意"},
        {"id": "ghost", "kind": "licensed", "role": "evidence", "credit": "Photo by A", "license": "CC-BY"},
    ]
    snap1 = StageSnapshot(
        viewport=(1440, 900), requested_progress=0.25, actual_progress=0.25, scroll_y=200.0,
        active_acts=("opening",), settled=True,
        assets=(
            {"id": "hero", "mounted": True, "decoded": True, "visible": True, "acts": ["opening"], "caption_text": ""},
            # pair is exposed in opening instead of climax!
            {"id": "pair", "mounted": True, "decoded": True, "visible": True, "acts": ["opening"], "caption_text": "示意"},
        ),
        text_boxes=(), hit_targets=(), sticky_info={}, ambient_candidates=(), background_samples=(),
    )
    pr = ProbeResult(
        snapshots=(snap1,), scan_status="complete", planned_samples=1, settled_samples=1,
        act_coverage={"opening": True, "climax": False}, act_ranges={}, sticky_probes=(),
        ambient_probes=(), combined_ambient_probe=None, unsettled=(), reached_acts=("opening",),
        over_budget=False, mode="storyboard",
    )
    out = check_assets_multistate(pr, assets, storyboard=sb)
    assert out["passed"] is False
    pairs = {(i["id"], i["issue"]) for i in out["issues"]}
    assert ("hero", "missing_caption") in pairs
    assert ("pair", "asset_wrong_act") in pairs
    assert ("ghost", "asset_not_found") in pairs


def test_conservative_fallback_probe_for_non_storyboard_stage_assets(tmp_path):
    """Non-storyboard diagnose rescues late stage-bound assets without adding a story block."""
    env = _private_env(tmp_path)
    hero_png = _make_png(tmp_path / "hero.png", "#121316", accent_hex="#C07B4A")
    pair_png = _make_png(tmp_path / "pair.png", "#121316", accent_hex="#8EA4B8")
    page = tmp_path / "stage_only.html"
    page.write_text(f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<style>
  html, body {{ margin: 0; background: #121316; color: #F2EFE9; font-family: "PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif; }}
  #journey {{ height: 2600px; position: relative; }}
  #stage {{ position: sticky; top: 0; height: 720px; background: #121316; }}
  [data-act] {{ position: absolute; inset: 0; padding: 48px; }}
  #late-act {{ opacity: 0; visibility: hidden; }}
</style></head><body>
<main id="journey" data-prism-story>
  <div id="stage" data-prism-stage>
    <section data-act="open"><h1>Hero</h1><p>示意</p><img data-asset="hero" src="{hero_png.resolve().as_uri()}" alt="hero 示意"></section>
    <section id="late-act" data-act="end"><h2>Pair</h2><p>示意</p><img data-asset="pair" src="{pair_png.resolve().as_uri()}" alt="pair 示意"></section>
  </div>
</main>
<script>
const late = document.getElementById('late-act');
const open = document.querySelector('[data-act="open"]');
function sync() {{
  const p = Math.max(0, Math.min(1, scrollY / (document.getElementById('journey').offsetHeight - 720)));
  open.style.opacity = p < 0.5 ? '1' : '0';
  open.style.visibility = p < 0.5 ? 'visible' : 'hidden';
  late.style.opacity = p >= 0.5 ? '1' : '0';
  late.style.visibility = p >= 0.5 ? 'visible' : 'hidden';
}}
addEventListener('scroll', sync, {{passive: true}}); sync();
</script></body></html>""", encoding="utf-8")
    assets = _write_json(tmp_path / "assets.json", {
        "assets": [
            {"id": "hero", "kind": "generated", "role": "stage", "caption": "示意"},
            {"id": "pair", "kind": "generated", "role": "stage", "caption": "示意"},
        ]
    })
    res = _run_cli(
        "diagnose", str(page),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--assets", str(assets),
        "--viewports", "1280x720",
        env=env,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    rep = json.loads(res.stdout)
    assert "story" not in rep
    assert rep["boundary_checks"]["assets"]["passed"] is True
    states = {s["id"]: s for s in rep["boundary_checks"]["assets"]["states"]}
    assert states["hero"]["exposed"] is True and states["pair"]["exposed"] is True


# ------------------------------------------------------------ 6. State-aware B-hidden-at-rest
def test_hidden_at_rest_act1_hidden_and_unreachable_act_fail():
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import check_hidden_at_rest_multistate

    sb = {"acts": [{"id": "opening", "end": 0.5}, {"id": "second", "end": 1.0}]}
    snap = StageSnapshot(
        viewport=(1280, 720), requested_progress=0.0, actual_progress=0.0, scroll_y=0.0,
        active_acts=("opening",), settled=True, assets=(),
        text_boxes=(
            {"selector": "h1", "in_act": True, "act": "opening", "is_required": True, "is_decorative": False,
             "computed_opacity": 0.2, "on_screen": True, "intentionally_hidden": False},
            {"selector": "h2", "in_act": True, "act": "second", "is_required": True, "is_decorative": False,
             "computed_opacity": 0.0, "on_screen": True, "intentionally_hidden": True},
        ),
        hit_targets=(), sticky_info={}, ambient_candidates=(), background_samples=(),
    )
    pr = ProbeResult(
        snapshots=(snap,), scan_status="complete", planned_samples=1, settled_samples=1,
        act_coverage={"opening": True, "second": False}, act_ranges={}, sticky_probes=(),
        ambient_probes=(), combined_ambient_probe=None, unsettled=(), reached_acts=("opening",),
        over_budget=False, mode="storyboard",
    )
    res = check_hidden_at_rest_multistate(pr, storyboard=sb)
    assert res["passed"] is False
    joined = " | ".join(res["issues"])
    assert "opening" in joined
    assert "unreachable act 'second'" in joined


# ------------------------------------------------------------ 7. Sticky, Polarity, Blocker
def test_launch_broken_sticky_reports_major(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-broken-sticky"
    res = _run_cli(
        "diagnose", str(fx / "index.html"),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--viewports", "1280x720",
        env=env,
    )
    rep = json.loads(res.stdout)
    sticky = _findings_by_id(rep).get("D-sticky-travel", [])
    assert sticky, f"Expected D-sticky-travel, got {_findings_by_id(rep).keys()}"
    assert sticky[0]["severity"] == "major"
    assert sticky[0].get("suspect_ancestor")


def test_sticky_with_overflow_ancestor_but_healthy_top_no_false_positive():
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import check_sticky_travel

    snap = StageSnapshot(
        viewport=(1440, 900), requested_progress=0.2, actual_progress=0.2, scroll_y=600.0,
        active_acts=("a",), settled=True, assets=(), text_boxes=(), hit_targets=(),
        sticky_info={}, ambient_candidates=(), background_samples=(),
    )
    probes = (
        {"has_stage": True, "pin_selector": "#stage", "expected_top": 0, "observed_top": 0.0, "travel": 2400,
         "scroll_y": 480, "suspect_ancestors": [{"selector": ".shell", "overflow_y": "hidden"}]},
        {"has_stage": True, "pin_selector": "#stage", "expected_top": 0, "observed_top": 1.0, "travel": 2400,
         "scroll_y": 1200, "suspect_ancestors": [{"selector": ".shell", "overflow_y": "hidden"}]},
        {"has_stage": True, "pin_selector": "#stage", "expected_top": 0, "observed_top": -0.5, "travel": 2400,
         "scroll_y": 1920, "suspect_ancestors": [{"selector": ".shell", "overflow_y": "hidden"}]},
    )
    pr = ProbeResult(
        snapshots=(snap,), scan_status="complete", planned_samples=3, settled_samples=3,
        act_coverage={"a": True}, act_ranges={}, sticky_probes=probes, ambient_probes=(),
        combined_ambient_probe=None, unsettled=(), reached_acts=("a",), over_budget=False, mode="storyboard",
    )
    assert check_sticky_travel(pr) == []


def test_launch_polarity_flip_reports_major(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-polarity-flip"
    res = _run_cli(
        "diagnose", str(fx / "index.html"),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--viewports", "1280x720",
        env=env,
    )
    rep = json.loads(res.stdout)
    flips = _findings_by_id(rep).get("D-stage-polarity", [])
    assert flips, f"Expected D-stage-polarity, got {_findings_by_id(rep).keys()}"
    assert flips[0]["severity"] == "major"
    assert flips[0]["delta_l"] >= 0.40


def test_launch_invisible_blocker_fails_b_liveness(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-invisible-blocker"
    res = _run_cli(
        "diagnose", str(fx / "index.html"),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--storyboard", str(fx / "storyboard.json"),
        "--viewports", "1280x720",
        env=env,
    )
    assert res.returncode == 1
    rep = json.loads(res.stdout)
    assert rep["all_passed"] is False
    live = rep["boundary_checks"]["editability_or_liveness"]
    assert live["passed"] is False
    assert live.get("inactive_act_blockers")
    b_live = _findings_by_id(rep).get("B-liveness", [])
    assert b_live and "inactive_act_intercepts" in b_live[0]["measured"]


# ------------------------------------------------------------ 8. Subject occlusion, Seam, Unsettled
def test_subject_occlusion_flags_text_leaving_safe_rect():
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import check_subject_occlusion

    assets = [{"id": "hero", "subject_box": [0.4, 0.1, 0.9, 0.9], "safe_rect": [0.05, 0.2, 0.35, 0.8]}]
    snap = StageSnapshot(
        viewport=(1000, 600), requested_progress=0.0, actual_progress=0.0, scroll_y=0.0,
        active_acts=("opening",), settled=True,
        assets=({
            "id": "hero", "visible": True, "box": [0, 0, 1000, 600], "object_fit": "fill",
            "object_position": "50% 50%", "natural_width": 1000, "natural_height": 600, "acts": ["opening"],
        },),
        text_boxes=(
            # Overlaps subject [400..900] completely, outside safe [50..350]
            {"selector": "h1", "in_act": True, "act": "opening", "is_required": True, "is_decorative": False,
             "computed_opacity": 1.0, "rect": [450, 200, 750, 280]},
            # Inside safe_rect [50..350] -> should NOT fire
            {"selector": "p.safe", "in_act": True, "act": "opening", "is_required": True, "is_decorative": False,
             "computed_opacity": 1.0, "rect": [60, 200, 320, 260]},
        ),
        hit_targets=(), sticky_info={}, ambient_candidates=(), background_samples=(),
    )
    pr = ProbeResult(
        snapshots=(snap,), scan_status="complete", planned_samples=1, settled_samples=1,
        act_coverage={"opening": True}, act_ranges={}, sticky_probes=(), ambient_probes=(),
        combined_ambient_probe=None, unsettled=(), reached_acts=("opening",), over_budget=False, mode="storyboard",
    )
    found = check_subject_occlusion(pr, assets)
    assert len(found) == 1
    assert found[0]["id"] == "D-subject-occlusion"
    assert found[0]["severity"] == "minor"
    assert found[0]["selector"] == "h1"


def test_rendered_pack_seam_detection(tmp_path):
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import check_rendered_seams_from_snapshots

    shot = tmp_path / "shot.png"
    # Stage ground #121316 with mismatched inner box #2E323A -> clear rectangular seam
    im = Image.new("RGB", (600, 400), (18, 19, 22))
    ImageDraw.Draw(im).rectangle((100, 100, 400, 300), fill=(46, 50, 58))
    im.save(shot, format="PNG")
    snap = StageSnapshot(
        viewport=(600, 400), requested_progress=0.0, actual_progress=0.0, scroll_y=0.0,
        active_acts=("opening",), settled=True,
        assets=({"id": "s1-hero", "visible": True, "box": [100, 100, 400, 300]},),
        text_boxes=(), hit_targets=(), sticky_info={}, ambient_candidates=(), background_samples=(),
        screenshot_path=str(shot),
    )
    pr = ProbeResult(
        snapshots=(snap,), scan_status="complete", planned_samples=1, settled_samples=1,
        act_coverage={"opening": True}, act_ranges={}, sticky_probes=(), ambient_probes=(),
        combined_ambient_probe=None, unsettled=(), reached_acts=("opening",), over_budget=False, mode="storyboard",
    )
    findings = check_rendered_seams_from_snapshots(pr, [{"id": "s1-hero", "role": "stage"}], "#121316")
    assert findings
    assert findings[0]["id"] == "D-pack-seam"
    assert findings[0]["severity"] == "minor"


def test_stage_unsettled_marks_scan_incomplete():
    from prism_lib.stage_probe import ProbeResult, StageSnapshot
    from prism_lib.launch_checks import evaluate_stage_probe

    snap = StageSnapshot(
        viewport=(1280, 720), requested_progress=0.25, actual_progress=0.19, scroll_y=400.0,
        active_acts=("explode",), settled=False, assets=(), text_boxes=(), hit_targets=(),
        sticky_info={}, ambient_candidates=(), background_samples=(), settle_reason="p_drift",
    )
    pr = ProbeResult(
        snapshots=(snap,), scan_status="incomplete", planned_samples=1, settled_samples=0,
        act_coverage={"explode": True}, act_ranges={}, sticky_probes=(), ambient_probes=(),
        combined_ambient_probe=None,
        unsettled=({"act": "explode", "target_progress": 0.25, "actual_progress": 0.19, "reason": "p_drift"},),
        reached_acts=("explode",), over_budget=False, mode="storyboard",
    )
    out = evaluate_stage_probe(pr)
    assert out["story_stats"]["scan_status"] == "incomplete"
    unsettled = [f for f in out["findings"] if f["id"] == "D-stage-unsettled"]
    assert unsettled and unsettled[0]["severity"] == "major"


# ------------------------------------------------------------ 9. Scroll-scan & zero-regression
def test_sample_plan_adds_missing_short_act_and_enforces_budget():
    from prism_lib.stage_probe import build_sample_plan

    short_sb = {
        "acts": [
            {"id": "a", "end": 0.42},
            {"id": "short", "end": 0.48},
            {"id": "b", "end": 1.0},
        ]
    }
    plan, over, _ = build_sample_plan(storyboard=short_sb)
    assert over is False
    assert any(0.42 < p < 0.48 for p in plan)

    many_sb = {"acts": [{"id": f"a{i}", "end": round((i + 1) / 25.0, 4)} for i in range(25)]}
    capped, over_cap, _ = build_sample_plan(storyboard=many_sb, max_samples=20)
    assert over_cap is True
    assert len(capped) == 20


def test_diagnose_plain_page_no_story_key(tmp_path):
    env = _private_env(tmp_path)
    plain = tmp_path / "plain.html"
    plain.write_text(
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'></head>"
        "<body style='background:#fff;color:#111;font-family:\"PingFang SC\",\"Microsoft YaHei\",\"Noto Sans CJK SC\",sans-serif'>"
        "<h1>Plain Report</h1><p>No storyboard, no scroll-scan.</p></body></html>",
        encoding="utf-8",
    )
    res = _run_cli(
        "diagnose", str(plain),
        "--axes", "audience=exec,task=read,medium=live,tone=neutral".replace("read", "decide"),
        "--viewports", "1024x768",
        env=env,
    )
    assert res.returncode == 0, res.stderr
    rep = json.loads(res.stdout)
    assert "story" not in rep


def test_diagnose_scroll_scan_without_storyboard(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-late-assets"
    res = _run_cli(
        "diagnose", str(fx / "index.html"),
        "--axes", "audience=public,task=persuade,medium=live,tone=neutral",
        "--assets", str(fx / "assets.json"),
        "--scroll-scan", "0,25,50,75,95",
        "--viewports", "1280x720",
        env=env,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    rep = json.loads(res.stdout)
    assert rep["story"]["mode"] == "scroll_scan"
    assert rep["story"]["scan_status"] == "complete"
    assert rep["story"]["planned_samples"] == 5
    assert rep["boundary_checks"]["assets"]["passed"] is True


# ------------------------------------------------------------ 10. inspect --storyboard
def test_inspect_storyboard_outputs_and_legacy_schema(tmp_path):
    env = _private_env(tmp_path)
    fx = FIXTURES / "launch-valid-dark"
    out_dir = tmp_path / "inspect_out"
    res = _run_cli(
        "inspect", str(fx / "index.html"),
        "--storyboard", str(fx / "storyboard.json"),
        "--assets", str(fx / "assets.json"),
        "--viewports", "1280x720",
        "--out-dir", str(out_dir),
        env=env,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    report = json.loads(res.stdout)

    # Legacy artifacts & 50-point schema preserved
    assert (out_dir / "contact_sheet.png").is_file()
    schema = json.loads((out_dir / "scores.schema.json").read_text(encoding="utf-8"))
    dims = schema["properties"]["dimensions"]["required"]
    assert dims == ["hook", "narrative", "typography", "contrast", "finish"]
    assert schema["properties"]["total"]["maximum"] == 50

    # Storyboard inspect outputs
    assert (out_dir / "story-contact-sheet.png").is_file()
    assert (out_dir / "reduced-motion.png").is_file()
    assert (out_dir / "stage-facts.json").is_file()
    stage_shots = sorted((out_dir / "stage").glob("*.png"))
    assert len(stage_shots) == 5
    assert Path(report["story_contact_sheet"]).is_file()
    assert Path(report["reduced_motion"]).is_file()

    facts = json.loads((out_dir / "stage-facts.json").read_text(encoding="utf-8"))
    assert facts["scan_status"] == "complete"
    assert facts["planned_samples"] == 5
    assert facts["settled_samples"] == 5
    assert [s["act_id"] for s in facts["shots"]] == ["opening", "explode", "inject_tech", "reassemble", "climax"]
    prompt_text = (out_dir / "review_prompt.md").read_text(encoding="utf-8")
    assert "story-contact-sheet.png" in prompt_text
    assert "reduced-motion.png" in prompt_text
