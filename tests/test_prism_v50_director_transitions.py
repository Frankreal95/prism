"""Prism v5.0 P0: director transitions, cross-act hand-off, D-hard-cut and transition film strips."""
import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
SCRIPTS_DIR = ROOT / "skill/scripts"
SCHEMA = ROOT / "skill/schemas/storyboard.v1.schema.json"
SCROLL_STAGE_JS = ROOT / "skill/cards/scroll-stage.js"
MOTION_CSS = ROOT / "skill/cards/motion.css"
LAUNCH_MD = ROOT / "skill/references/launch.md"
SKILL_MD = ROOT / "skill/SKILL.md"
VALID_DARK = ROOT / "tests/fixtures/v50/launch-valid-dark"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

AXES = "audience=public,task=persuade,medium=live,tone=neutral"
ACTS3 = [("intro", 0.34), ("detail", 0.67), ("finale", 1.0)]


def _env(tmp_path):
    env = os.environ.copy()
    env["PRISM_HOME"] = str(tmp_path / "prism_home")
    return env


def _cli(*args, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=180, env=env)


def _write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _by_id(report):
    out = {}
    for f in report.get("findings", []):
        out.setdefault(f["id"], []).append(f)
    return out


def _storyboard(transitions=None, bookend=None):
    sb = {
        "schema_version": 1,
        "profile": "launch",
        "driver": "native-scroll",
        "stage": {"root": "#journey", "pin": "#stage", "ground": "#121316", "polarity": "dark",
                  "forbidden_polarity_flips": True},
        "acts": [
            {"id": aid, "end": end, "hero": f"{aid}-hero", "intent": f"{aid} intent", "enter": verb}
            for (aid, end), verb in zip(ACTS3, ("present", "separate", "converge"))
        ],
        "continuity": ["主光来自左上方"],
        "reduced_motion": "static-summary",
    }
    if transitions is not None:
        sb["transitions"] = transitions
    if bookend is not None:
        sb["bookend"] = bookend
    return sb


def _edges(device_a="camera-push", device_b="morph"):
    return [
        {"from": "intro", "to": "detail", "device": device_a, "carrier": "字标 → 产品轮廓", "span": [0.29, 0.39]},
        {"from": "detail", "to": "finale", "device": device_b, "carrier": "产品轮廓 ↔ 双耳正面", "span": [0.62, 0.72]},
    ]


def _check(tmp_path, sb, name="sb.json", lock=None):
    from prism_lib.storyboard import check_storyboard
    return check_storyboard(_write(tmp_path / name, sb), lock_path=lock)


# ------------------------------------------------------------ 1. Contract: schema, checks, lock
def test_schema_accepts_sample_at_transitions_bookend(tmp_path):
    import jsonschema

    sb = _storyboard(_edges(), bookend={"opening_anchor": "VERA 字标", "closing_callback": "字标翻转回到双耳"})
    sb["acts"][0]["sample_at"] = 0.12
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(sb)
    res = _check(tmp_path, sb)
    assert res["all_passed"] is True, res["errors"]
    # device is open-ended, not a closed enum
    device_schema = schema["properties"]["transitions"]["items"]["properties"]["device"]
    assert "enum" not in device_schema
    custom = _storyboard(_edges(device_a="ink-bleed-handoff"), bookend="以字标开场并以字标收尾")
    assert _check(tmp_path, custom, "custom.json")["all_passed"] is True


def test_legacy_storyboard_without_transitions_still_passes_and_digest_stable(tmp_path):
    from prism_lib.storyboard import build_lock, verify_lock

    legacy = json.loads((VALID_DARK / "storyboard.json").read_text(encoding="utf-8"))
    res = _check(tmp_path, legacy, lock=tmp_path / "legacy.lock.json")
    assert res["all_passed"] is True and res["errors"] == []
    lock = json.loads((tmp_path / "legacy.lock.json").read_text(encoding="utf-8"))
    assert "transitions" not in lock["locked_fields"] and "bookend" not in lock["locked_fields"]
    assert lock["contract_digest"] == build_lock(legacy)["contract_digest"]
    assert verify_lock(legacy, lock)["status"] == "locked"
    # Adding transitions later is a contract change that must be reviewed and relocked.
    upgraded = copy.deepcopy(legacy)
    ends = [a["end"] for a in legacy["acts"]]
    ids = [a["id"] for a in legacy["acts"]]
    upgraded["transitions"] = [
        {"from": ids[i], "to": ids[i + 1], "device": d, "carrier": "暖钛外壳", "span": [ends[i] - 0.03, ends[i] + 0.03]}
        for i, d in zip(range(len(ids) - 1), ("camera-push", "morph", "mask-wipe", "rotate-handoff"))
    ]
    out = verify_lock(upgraded, lock)
    assert out["status"] == "contract_changed" and "transitions" in out["changed"]


def test_cut_without_why_is_hard_failure_exit_2(tmp_path):
    env = _env(tmp_path)
    sb = _storyboard(_edges(device_b="cut"))
    path = _write(tmp_path / "cut.json", sb)
    res = _cli("storyboard", "check", str(path), "--lock", str(tmp_path / "cut.lock.json"), env=env)
    assert res.returncode == 2, res.stdout + res.stderr
    report = json.loads(res.stdout)
    assert any(e["id"] == "S-transition" and e["path"] == "transitions[1].why" for e in report["errors"])
    assert not (tmp_path / "cut.lock.json").exists()
    sb["transitions"][1]["why"] = "节拍落在鼓点上，硬切是刻意的情绪重音"
    ok = _cli("storyboard", "check", _write(tmp_path / "cut_ok.json", sb).as_posix(), env=env)
    assert ok.returncode == 0, ok.stdout


def test_transition_missing_edge_and_non_straddling_span_fail(tmp_path):
    missing = _storyboard(_edges()[:1])
    res = _check(tmp_path, missing, "missing.json")
    assert res["all_passed"] is False
    assert any(e["id"] == "S-transition" and "detail->finale" in e["message"] for e in res["errors"])

    off = _storyboard(_edges())
    off["transitions"][0]["span"] = [0.35, 0.45]  # starts after boundary 0.34
    res = _check(tmp_path, off, "off.json")
    assert any(e["id"] == "S-transition" and e["path"] == "transitions[0].span" for e in res["errors"])

    bad_shape = _storyboard(_edges())
    bad_shape["transitions"][1]["span"] = [0.7, 0.6]
    bad_shape["transitions"][0]["carrier"] = " "
    bad_shape["transitions"].append({"from": "intro", "to": "finale", "device": "morph", "carrier": "x", "span": [0.3, 0.9]})
    res = _check(tmp_path, bad_shape, "shape.json")
    paths = {e["path"] for e in res["errors"]}
    assert {"transitions[1].span", "transitions[0].carrier", "transitions[2]"} <= paths


def test_repeat_transition_advisory_is_soft(tmp_path):
    res = _check(tmp_path, _storyboard(_edges("morph", "morph")))
    assert res["all_passed"] is True
    assert [a["id"] for a in res["advisories"]].count("S-repeat-transition") == 1
    varied = _check(tmp_path, _storyboard(_edges()), "varied.json")
    assert not any(a["id"] == "S-repeat-transition" for a in varied["advisories"])


def test_lock_covers_transitions_and_bookend_but_not_why(tmp_path):
    from prism_lib.storyboard import verify_lock

    sb = _storyboard(_edges(), bookend={"opening_anchor": "字标", "closing_callback": "字标翻转"})
    sb["transitions"][0]["why"] = "推近建立尺度"
    res = _check(tmp_path, sb, lock=tmp_path / "t.lock.json")
    assert res["all_passed"] is True
    lock = json.loads((tmp_path / "t.lock.json").read_text(encoding="utf-8"))
    assert lock["locked_fields"]["transitions"][0] == {
        "from": "intro", "to": "detail", "device": "camera-push", "carrier": "字标 → 产品轮廓", "span": [0.29, 0.39]}
    assert lock["locked_fields"]["bookend"]["closing_callback"] == "字标翻转"

    reworded = copy.deepcopy(sb)
    reworded["transitions"][0]["why"] = "换一种说法"
    assert verify_lock(reworded, lock)["status"] == "locked"
    for mutate, changed in (
        (lambda d: d["transitions"][1].__setitem__("device", "mask-wipe"), "transitions[1].device"),
        (lambda d: d["transitions"][0].__setitem__("carrier", "别的物体"), "transitions[0].carrier"),
        (lambda d: d["transitions"][0].__setitem__("span", [0.3, 0.4]), "transitions[0].span[0]"),
        (lambda d: d.__setitem__("bookend", "只写一句"), "bookend"),
    ):
        drift = copy.deepcopy(sb)
        mutate(drift)
        out = verify_lock(drift, lock)
        assert out["status"] == "contract_changed" and changed in out["changed"], out


def test_sample_at_validated_and_honoured_by_probe_plan(tmp_path):
    from prism_lib.stage_probe import build_sample_plan

    sb = _storyboard()
    sb["acts"][1]["sample_at"] = 1.5
    res = _check(tmp_path, sb, "bad_sample.json")
    assert any(e["path"] == "acts[1].sample_at" for e in res["errors"])
    sb["acts"][1]["sample_at"] = 0.41
    assert _check(tmp_path, sb, "ok_sample.json")["all_passed"] is True
    plan, over, ranges = build_sample_plan(storyboard=sb)
    assert 0.41 in plan and ranges["detail"][2] == 0.41 and over is False


def test_sample_plan_adds_boundary_frames_within_budget():
    from prism_lib.stage_probe import MAX_SAMPLES_DEFAULT, build_sample_plan, compute_transition_windows

    sb = json.loads((VALID_DARK / "storyboard.json").read_text(encoding="utf-8"))
    windows = compute_transition_windows(sb)
    assert [w["edge"] for w in windows] == [
        "opening->explode", "explode->inject_tech", "inject_tech->reassemble", "reassemble->climax"]
    assert windows[0]["span"] == [0.15, 0.21] and windows[0]["declared"] is False
    plan, over, _ = build_sample_plan(storyboard=sb)
    assert over is False and len(plan) <= MAX_SAMPLES_DEFAULT
    for w in windows:
        inside = [p for p in plan if w["span"][0] < p < w["span"][1]]
        assert len(inside) >= 3, (w["edge"], inside)
    declared = _storyboard(_edges())
    assert compute_transition_windows(declared)[1]["span"] == [0.62, 0.72]


# ------------------------------------------------------------ 2. Runtime: actTimeline / carry / motion.css
def _runtime_inline():
    return re.sub(r"^export ", "", SCROLL_STAGE_JS.read_text(encoding="utf-8"), flags=re.M)


def _stage_html(mode, carrier=False):
    """mode: 'hard' (opacity = active ? 1 : 0) or 'overlap' (actTimeline-driven crossfade)."""
    acts_js = json.dumps([{"id": a, "end": e} for a, e in ACTS3])
    if mode == "hard":
        paint = """
      const idx = Math.max(0, ACTS.findIndex(a => p <= a.end));
      els.forEach((el, i) => {
        const on = i === idx;
        el.toggleAttribute('data-active', on); el.toggleAttribute('data-inactive', !on);
        el.inert = !on; el.setAttribute('aria-hidden', on ? 'false' : 'true');
        el.style.opacity = on ? '1' : '0';
      });"""
    else:
        paint = """
      actTimeline(p, ACTS, TRANSITIONS).forEach((s, i) => {
        const el = els[i];
        el.toggleAttribute('data-active', s.active); el.toggleAttribute('data-inactive', !s.active);
        el.toggleAttribute('data-transitioning', s.transitioning);
        el.inert = !s.active; el.setAttribute('aria-hidden', s.active ? 'false' : 'true');
        el.style.opacity = s.v.toFixed(3);
      });"""
    sections = "\n".join(
        f'<section data-act="{a}"{" data-active" if i == 0 else " data-inactive inert aria-hidden=\"true\""}>'
        f'<h2>{a.title()} 篇章</h2><p>第 {i + 1} 幕的核心信息在静态模式下完整可读。</p></section>'
        for i, (a, _) in enumerate(ACTS3)
    )
    carrier_el = '<div data-carrier="logo" style="position:absolute;left:40px;top:40px;width:80px;height:24px;background:#C9A27A"></div>' if carrier else ""
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Transition fixture</title>
<style>{MOTION_CSS.read_text(encoding="utf-8")}</style>
<style>
  :root {{ --p-ground: #121316; }}
  html, body {{ margin: 0; background: #121316; color: #F2EFE9;
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; }}
  #journey {{ --story-travel: 2400px; }}
  section {{ padding: 120px 96px; box-sizing: border-box; }}
  h2 {{ font-size: 56px; margin: 0 0 16px; }} p {{ font-size: 20px; max-width: 32em; }}
</style></head><body>
<main id="journey" data-prism-story><div id="stage" data-prism-stage>{carrier_el}
{sections}
</div></main>
<script>
{_runtime_inline()}
const ACTS = {acts_js};
const TRANSITIONS = [];
const root = document.getElementById('journey');
const els = [...root.querySelectorAll('[data-act]')];
mountScrollStage(root, document.getElementById('stage'), p => {{{paint}
}}, () => els.forEach(el => {{
  ['data-active', 'data-inactive', 'data-transitioning', 'aria-hidden'].forEach(a => el.removeAttribute(a));
  el.inert = false; el.style.opacity = '';
}}));
</script></body></html>"""


def test_act_timeline_and_carry_in_chromium(tmp_path):
    from playwright.sync_api import sync_playwright
    import prism

    page_html = tmp_path / "rt.html"
    page_html.write_text(f"<!doctype html><html><body><script>{_runtime_inline()}\nwindow.__rt = {{actTimeline, carry}};</script></body></html>", encoding="utf-8")
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            page = browser.new_page()
            page.goto(page_html.as_uri())
            out = page.evaluate("""() => {
              const acts = [{id:'a', end:0.3}, {id:'b', end:0.6}, {id:'c', end:1}];
              const tr = [{from:'b', to:'c', span:[0.55, 0.7]}];
              const at = p => window.__rt.actTimeline(p, acts, tr);
              const owners = [0, 0.29, 0.3, 0.31, 0.5, 0.6, 0.65, 1].map(p => at(p).filter(s => s.active).map(s => s.id));
              return {
                owners,
                mid: at(0.3), hold: at(0.45), lateB: at(0.6), end: at(1),
                carryHalf: window.__rt.carry({left:0, top:0, width:100, height:50}, {x:100, y:20, width:200, height:100}, 0.5),
                carryClamp: window.__rt.carry({x:10, y:10, width:10, height:10}, {x:30, y:30, width:20, height:20}, 7),
              };
            }""")
        finally:
            browser.close()
    assert all(len(o) == 1 for o in out["owners"]), out["owners"]  # exactly one interaction owner
    assert [o[0] for o in out["owners"]] == ["a", "a", "b", "b", "b", "c", "c", "c"]
    a, b, _ = out["mid"]
    assert a["transitioning"] and b["transitioning"] and abs(a["v"] - 0.5) < 1e-6 and abs(b["v"] - 0.5) < 1e-6
    assert set(a) >= {"id", "active", "transitioning", "inProgress", "holdProgress", "outProgress", "t"}
    hb = out["hold"][1]
    assert not hb["transitioning"] and hb["v"] == 1 and 0 < hb["holdProgress"] < 1
    lb, lc = out["lateB"][1], out["lateB"][2]  # declared span [0.55,0.7] instead of default ±0.04
    assert lb["transitioning"] and lc["transitioning"] and 0.05 < lc["v"] < 0.95
    assert out["end"][2]["v"] == 1 and out["end"][2]["t"] == 1
    ch = out["carryHalf"]
    assert (ch["x"], ch["y"], ch["scaleX"], ch["scaleY"]) == (50, 10, 1.5, 1.5)
    assert ch["transform"] == "translate(50px,10px) scale(1.5,1.5)"
    cc = out["carryClamp"]
    assert (cc["x"], cc["y"], cc["scaleX"]) == (20, 20, 2)


def test_act_timeline_short_act_clips_overlapping_windows():
    from playwright.sync_api import sync_playwright
    import prism

    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            page = browser.new_page()
            page.add_script_tag(content=_runtime_inline())
            results = page.evaluate("""() => {
              const acts = [{id:'A', end:0.4}, {id:'B', end:0.45}, {id:'C', end:1}];
              const spans = [{from:'A', to:'B', span:[0.35, 0.49]}, {from:'B', to:'C', span:[0.4, 0.55]}];
              const points = [0.41, 0.425, 0.44];
              return [points.map(p => actTimeline(p, acts)), points.map(p => actTimeline(p, acts, spans))];
            }""")
        finally:
            browser.close()
    for frames in results:
        moving = [[s["id"] for s in frame if s["transitioning"]] for frame in frames]
        assert all(len(pair) <= 2 for pair in moving), moving
        assert moving[0] == ["A", "B"] and moving[-1] == ["B", "C"]
        hold = [frame[1]["holdProgress"] for frame in frames]
        assert hold == sorted(hold), hold


def test_motion_css_transitioning_overlaps_visibility_but_not_interaction(tmp_path):
    from playwright.sync_api import sync_playwright
    import prism

    html = tmp_path / "css.html"
    html.write_text(f"""<!doctype html><html><head><style>{MOTION_CSS.read_text(encoding="utf-8")}</style></head><body>
<main data-prism-story data-enhanced><div data-prism-stage>
<section id="out" data-act="a" data-inactive data-transitioning inert style="opacity:.4"><button>a</button></section>
<section id="in" data-act="b" data-active data-transitioning style="opacity:.6"><button>b</button></section>
<section id="gone" data-act="c" data-inactive inert><button>c</button></section>
</div></main></body></html>""", encoding="utf-8")
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            ctx = browser.new_context(reduced_motion="no-preference")
            page = ctx.new_page()
            page.goto(html.as_uri())
            st = page.evaluate("""() => Object.fromEntries(['out','in','gone'].map(id => {
              const s = getComputedStyle(document.getElementById(id));
              return [id, {visibility: s.visibility, opacity: s.opacity, pe: s.pointerEvents}];
            }))""")
        finally:
            browser.close()
    assert st["out"]["visibility"] == "visible" and st["out"]["opacity"] == "0.4" and st["out"]["pe"] == "none"
    assert st["in"]["visibility"] == "visible" and st["in"]["pe"] == "auto"
    assert st["gone"]["visibility"] == "hidden" and st["gone"]["opacity"] == "0"
    css = MOTION_CSS.read_text(encoding="utf-8")
    assert "[data-enhanced] [data-act][data-inactive]:not([data-transitioning]) { opacity: 0; visibility: hidden; }" in css
    assert "[data-enhanced] [data-act][data-transitioning] { visibility: visible; }" in css


# ------------------------------------------------------------ 3. D-hard-cut
def _diagnose(tmp_path, html, sb, name):
    page = tmp_path / f"{name}.html"
    page.write_text(html, encoding="utf-8")
    sb_path = _write(tmp_path / f"{name}.storyboard.json", sb)
    res = _cli("diagnose", str(page), "--axes", AXES, "--storyboard", str(sb_path), "--viewports", "1280x720",
               env=_env(tmp_path))
    assert res.returncode == 0, res.stderr + res.stdout
    return json.loads(res.stdout)


def test_hard_cut_negative_fixture_reports_major_per_boundary(tmp_path):
    rep = _diagnose(tmp_path, _stage_html("hard"), _storyboard(), "hard")
    cuts = _by_id(rep).get("D-hard-cut", [])
    assert sorted(f["boundary"] for f in cuts) == ["detail->finale", "intro->detail"]
    assert all(f["severity"] == "major" and f["waivable"] is True for f in cuts)
    assert rep["story"]["scan_status"] == "complete"


def test_overlap_positive_fixture_passes_without_hard_cut(tmp_path):
    rep = _diagnose(tmp_path, _stage_html("overlap"), _storyboard(), "overlap")
    ids = _by_id(rep)
    assert "D-hard-cut" not in ids
    assert "D-stage-unsettled" not in ids
    assert rep["boundary_checks"]["hidden_at_rest"]["passed"] is True
    assert rep["story"]["settled_samples"] == rep["story"]["planned_samples"]


@pytest.fixture
def boundary_samples():
    from prism_lib.stage_probe import ProbeResult, StageSnapshot

    def snap(p, a_op, b_op, carriers=()):
        return StageSnapshot(
            viewport=(1280, 720), requested_progress=p, actual_progress=p, scroll_y=0.0, active_acts=(),
            settled=True, assets=(), text_boxes=(), hit_targets=(), sticky_info={}, ambient_candidates=(),
            background_samples=(), act_opacities=(
                {"id": "intro", "opacity": a_op}, {"id": "detail", "opacity": b_op}, {"id": "finale", "opacity": 0.0}),
            carrier_boxes=tuple(carriers), transition_edge="intro->detail",
        )

    def probe(snaps):
        return ProbeResult(snapshots=tuple(snaps), scan_status="complete", planned_samples=len(snaps),
                           settled_samples=len(snaps), act_coverage={}, act_ranges={}, sticky_probes=(),
                           ambient_probes=(), combined_ambient_probe=None, unsettled=(), reached_acts=(),
                           over_budget=False, mode="storyboard")

    return snap, probe


def test_declared_cut_with_why_and_persistent_carrier_not_flagged(boundary_samples):
    from prism_lib.launch_checks import check_hard_cut

    snap, probe = boundary_samples
    hard = probe([snap(0.3, 1, 0), snap(0.34, 1, 0), snap(0.37, 0, 1)])
    assert [f["boundary"] for f in check_hard_cut(hard, _storyboard())] == ["intro->detail"]

    cut_sb = _storyboard(_edges(device_a="cut"))
    cut_sb["transitions"][0]["why"] = "节拍重音"
    assert check_hard_cut(hard, cut_sb) == []

    logo = [{"carrier": "logo", "opacity": 1.0, "rect": [0, 0, 10, 10]}]
    carried = probe([snap(0.3, 1, 0, logo), snap(0.34, 1, 0, logo), snap(0.37, 0, 1, logo)])
    assert check_hard_cut(carried, _storyboard()) == []

    partial = probe([snap(0.3, 1, 0), snap(0.34, 0.6, 0.4), snap(0.37, 0, 1)])
    assert check_hard_cut(partial, _storyboard()) == []


def test_hard_cut_rejects_persistent_offscreen_carrier(boundary_samples):
    from prism_lib.launch_checks import check_hard_cut

    snap, probe = boundary_samples
    logo = [{"carrier": "logo", "opacity": 1.0, "rect": [-500, -50, -490, -40]}]
    hard = probe([snap(0.32, 1, 0, logo), snap(0.34, 1, 0, logo), snap(0.36, 0, 1, logo)])
    assert [(f["id"], f["boundary"]) for f in check_hard_cut(hard, _storyboard())] == [
        ("D-hard-cut", "intro->detail")]


def test_hard_cut_rejects_single_sided_partial_opacity(boundary_samples):
    from prism_lib.launch_checks import check_hard_cut

    snap, probe = boundary_samples
    hard = probe([snap(0.32, 1, 0), snap(0.34, 0.0, 0.94), snap(0.36, 0, 1)])
    assert [(f["id"], f["boundary"]) for f in check_hard_cut(hard, _storyboard())] == [
        ("D-hard-cut", "intro->detail")]


# ------------------------------------------------------------ 4. D-gradient-chrome zero-delta
def test_gradient_zero_delta_is_not_studio_ambient():
    from prism_lib.launch_checks import classify_ambient_lights
    from prism_lib.stage_probe import ProbeResult, StageSnapshot

    def ambient(ab):
        cand = {"selector": "#light", "light_type": "ambient", "in_stage": True, "has_radial_gradient": True,
                "has_repeating": False, "area_ratio": 0.6, "has_text_or_interactive": False,
                "pointer_events": "none", "layout_changed": False, "ab": ab}
        snap = StageSnapshot(viewport=(1280, 720), requested_progress=0.0, actual_progress=0.0, scroll_y=0.0,
                             active_acts=(), settled=True, assets=(), text_boxes=(), hit_targets=(), sticky_info={},
                             ambient_candidates=(), background_samples=(),
                             gradient_elements=({"selector": "#light"},))
        pr = ProbeResult(snapshots=(snap,), scan_status="complete", planned_samples=1, settled_samples=1,
                         act_coverage={}, act_ranges={}, sticky_probes=(), ambient_probes=(cand,),
                         combined_ambient_probe=None, unsettled=(), reached_acts=(), over_budget=False,
                         mode="storyboard")
        return classify_ambient_lights(pr)

    zero = ambient({"inconclusive": False, "sample_count": 5000, "p95_delta_l": 0.0, "p95_delta_ab": 0.0})
    assert zero["all_gradients_ambient"] is False and zero["info_findings"] == []
    assert zero["classifications"][0]["classification"] == "inconclusive"
    blocked = zero["blocked_findings"][0]
    assert blocked["id"] == "D-gradient-chrome" and blocked["classification"] == "inconclusive"
    assert "p95_dL=0" in blocked["measured"]

    subtle = ambient({"inconclusive": False, "sample_count": 5000, "p95_delta_l": 0.02, "p95_delta_ab": 0.004})
    assert subtle["all_gradients_ambient"] is True
    assert subtle["info_findings"][0]["classification"] == "studio_ambient"


# ------------------------------------------------------------ 5. inspect --storyboard transition strips
def test_inspect_storyboard_writes_transition_film_strips(tmp_path, launch_bundle):
    bundle = launch_bundle()
    out_dir = tmp_path / "inspect_out"
    res = _cli("inspect", str(bundle / "index.html"),
               "--storyboard", str(bundle / "storyboard.json"), "--assets", str(bundle / "assets.json"),
               "--viewports", "1280x720", "--out-dir", str(out_dir), env=_env(tmp_path))
    assert res.returncode == 0, res.stderr + res.stdout
    report = json.loads(res.stdout)
    strips = sorted((out_dir / "transitions").glob("*.png"))
    assert [p.name for p in strips] == [
        "01-opening_to_explode.png", "02-explode_to_inject_tech.png",
        "03-inject_tech_to_reassemble.png", "04-reassemble_to_climax.png"]
    assert report["transition_strips"] == [str(p.resolve()) for p in strips]
    with Image.open(strips[0]) as im:
        assert im.width > im.height * 3  # 5 frames side by side
    facts = json.loads((out_dir / "stage-facts.json").read_text(encoding="utf-8"))
    first = facts["transitions"][0]
    assert first["edge"] == "opening->explode" and first["boundary"] == 0.18
    assert [f["progress"] for f in first["frames"]] == [0.15, 0.165, 0.18, 0.195, 0.21]
    assert set(first["frames"][0]["acts"]) == {"opening", "explode"}
    prompt = (out_dir / "review_prompt.md").read_text(encoding="utf-8")
    assert "跨幕转场是否有连续衔接与巧思" in prompt
    assert "结尾是否回收开头建立的对象" in prompt
    assert "五环读者测试（" not in prompt and "事件/结论 → 机制" not in prompt


# ------------------------------------------------------------ 6. Registry & budgets
def test_d_hard_cut_registered_explain_and_waivable(tmp_path):
    env = _env(tmp_path)
    res = _cli("lookup", "--explain", "D-hard-cut", env=env)
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["id"] == "D-hard-cut" and data["kind"] == "diagnostic"
    assert data["severity"] == "major" and data["waivable"] is True
    import prism
    from prism_lib import launch_checks
    assert prism.LAUNCH_RULES["D-hard-cut"] == launch_checks.LAUNCH_RULES["D-hard-cut"]


def test_waive_d_hard_cut_on_negative_fixture(tmp_path):
    page = tmp_path / "hard.html"
    page.write_text(_stage_html("hard"), encoding="utf-8")
    sb_path = _write(tmp_path / "hard.storyboard.json", _storyboard())
    res = _cli("diagnose", str(page), "--axes", AXES, "--storyboard", str(sb_path), "--viewports", "1280x720",
               "--waive", "D-hard-cut:刻意的鼓点硬切，导演已确认", env=_env(tmp_path))
    assert res.returncode == 0, res.stderr + res.stdout
    rep = json.loads(res.stdout)
    assert "D-hard-cut" not in _by_id(rep)
    assert any(w["id"] == "D-hard-cut" for w in rep["waived"])


def test_size_budgets_runtime_launch_and_skill():
    assert len(SCROLL_STAGE_JS.read_bytes()) <= 4096
    assert len(LAUNCH_MD.read_bytes()) <= 6144
    assert len(SKILL_MD.read_bytes()) <= 12198
    js = SCROLL_STAGE_JS.read_text(encoding="utf-8")
    for name in ("mountScrollStage", "clamp01", "phase", "smooth", "actTimeline", "carry"):
        assert re.search(rf"export (const|function) {name}\b", js), name
    launch = LAUNCH_MD.read_text(encoding="utf-8")
    for token in ("导演台本与跨幕转场", "carrier", "rotateY", "示范范式", "actTimeline", "data-transitioning", "inert",
                  "D-hard-cut", "S-transition"):
        assert token in launch, token
