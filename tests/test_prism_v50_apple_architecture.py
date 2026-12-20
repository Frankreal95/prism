"""Track C: a local stage between reading chapters, and real jump/scroll regressions."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from playwright.sync_api import sync_playwright

SKILL = Path(__file__).resolve().parents[1] / "skill"
SCRIPTS = SKILL / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import prism
from prism_lib import launch_checks, stage_probe, storyboard


def _board():
    return {
        "schema_version": 1, "profile": "launch", "driver": "native-scroll",
        "stage": {"root": "#story", "pin": "#pin", "ground": "#121316", "polarity": "dark"},
        "acts": [
            {"id": "coil", "end": 0.5, "hero": "ring", "intent": "线圈", "enter": "present"},
            {"id": "driver", "end": 1, "hero": "membrane", "intent": "振膜", "enter": "separate"},
        ],
        "continuity": ["沿线圈中轴展开"], "reduced_motion": "static-summary",
    }


def _html(nav="", script="", css=""):
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Sound</title>
<style>
{(SKILL / "cards/motion.css").read_text(encoding="utf-8")}
:root {{ --p-ground: #121316 }}
body {{ margin: 0; background: #121316; color: #fafafa; font-size: 22px;
       font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif }}
header, footer, #specs, [data-act] {{ box-sizing: border-box; padding: 150px 90px }}
header {{ height: 960px }} footer, #specs {{ height: 900px }}
#story {{ --story-travel: 2000px }}
#specs {{ background: #fafafa; color: #121316 }}
h1, h2 {{ font-size: 64px; margin: 0 }}
nav {{ position: fixed; top: 8px; left: 12px; z-index: 5; background: #121316 }}
nav a, button {{ display: inline-block; padding: 12px; font: inherit; color: white; background: #121316 }}
{css}
</style>
<nav>{nav}</nav>
<header><h1>听见弓弦的呼吸</h1></header>
<main>
  <div id="story" data-prism-story><div id="pin" data-prism-stage>
    <section data-act="coil"><div id="copy"><h2>线圈的力量</h2><p>电流推动音圈。</p></div></section>
    <section data-act="driver"><h2>振膜的响应</h2></section>
  </div></div>
  <section id="specs"><h2>全天续航</h2><p>佩戴与规格</p></section>
</main>
<footer><h2>回到音乐里</h2></footer>
<script type="module">
{(SKILL / "cards/scroll-stage.js").read_text(encoding="utf-8")}
const root = document.querySelector('#story'), pin = document.querySelector('#pin');
const acts = [...pin.querySelectorAll('[data-act]')];
function jump(p) {{
  document.querySelector('button').setAttribute('aria-current', 'step');
  if (!root.hasAttribute('data-enhanced')) return acts[0].scrollIntoView();
  scrollTo({{top: scrollY + root.getBoundingClientRect().top + 2000 * p, behavior: 'instant'}});
}}
mountScrollStage(root, pin, p => {{
  actTimeline(p, {json.dumps(_board()["acts"])}).forEach((s, i) => {{
    const el = acts[i];
    el.toggleAttribute('data-active', s.active);
    el.toggleAttribute('data-inactive', !s.active);
    el.toggleAttribute('data-transitioning', s.transitioning);
    el.inert = !s.active;
    el.style.opacity = s.v;
  }});
}}, () => {{}}, {{tau: .012}});
{script}
</script></html>"""


def _cli(tmp_path, *args):
    env = dict(os.environ, PRISM_HOME=str(tmp_path / "prism_home"))
    proc = subprocess.run([sys.executable, SCRIPTS / "prism.py", *args], env=env,
                          capture_output=True, text=True, timeout=90)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    return json.loads(proc.stdout)


def _diagnose(tmp_path, html, *args):
    page, board = tmp_path / "sound.html", tmp_path / "storyboard.json"
    page.write_text(html, encoding="utf-8")
    board.write_text(json.dumps(_board()), encoding="utf-8")
    return _cli(tmp_path, "diagnose", page, "--storyboard", board, "--viewports", "1280x720",
                "--axes", "audience=public,task=persuade,medium=live,tone=neutral", *args)


def _late_jump():
    return _html('<button data-jump="coil">线圈</button>',
                 "document.querySelector('button').onclick = () => jump(.46);")


def test_missing_polarity_option_locks_true_and_rejects_ground_conflict(tmp_path):
    board = _board()
    assert storyboard.build_locked_fields(board)["stage"]["forbidden_polarity_flips"] is True
    sb, assets = tmp_path / "board.json", tmp_path / "assets.json"
    sb.write_text(json.dumps(board))
    assets.write_text(json.dumps({"assets": [], "pack_spec": {"ground": "#fafafa"}}))
    assert "S-ground-conflict" in {e["id"] for e in storyboard.check_storyboard(sb, assets)["errors"]}


def test_default_detects_a_flip_inside_the_stage_and_explicit_false_opts_out(tmp_path):
    html = _html(css='[data-act="driver"] { background: #fafafa; color: #121316 }')
    page = tmp_path / "flip.html"
    page.write_text(html, encoding="utf-8")
    board = _board()
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            tab = browser.new_page(viewport={"width": 1280, "height": 720})
            tab.goto(page.as_uri())
            probe = stage_probe.probe_stage(tab, (1280, 720), storyboard=board)
        finally:
            browser.close()
    hits = launch_checks.check_stage_polarity(probe, board)
    assert [(h["id"], h["acts"]) for h in hits] == [("D-stage-polarity", ["coil", "driver"])]
    board["stage"]["forbidden_polarity_flips"] = False
    assert not launch_checks.check_stage_polarity(probe, board)


def test_mixed_natural_flow_and_sticky_stage_diagnose_clean(tmp_path):
    report = _diagnose(tmp_path, _html())
    assert report["all_passed"] and report["findings"] == []
    assert report["story"]["scan_status"] == "complete"
    assert report["story"]["act_coverage"] == {"coil": True, "driver": True}


def test_midpage_samples_use_exact_local_travel_and_exclude_foreign_acts():
    html = _html().replace("<footer>", '<footer data-enhanced><div data-act="outside" data-active>音乐</div>')
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.set_content(html)
            page.wait_for_selector("#story[data-enhanced]")
            probe = stage_probe.probe_stage(page, (1280, 720), storyboard=_board(), scroll_scan="0,19,50,81,100")
            assert page.locator("footer div").evaluate("el => getComputedStyle(el).position") == "static"
        finally:
            browser.close()
    assert probe.reached_acts == ("coil", "driver")
    for sample in probe.snapshots:
        assert sample.scroll_y == pytest.approx(960 + 2000 * sample.requested_progress, abs=0.5)
        assert sample.actual_progress == pytest.approx(sample.requested_progress, abs=.0005)
    assert [p["scroll_y"] for p in probe.sticky_probes] == [1360, 1960, 2560]
    assert all(p["observed_top"] == 0 and p["travel"] == 2000 for p in probe.sticky_probes)
    assert not launch_checks.check_sticky_travel(probe)


def test_late_act_jump_reports_major_even_when_the_next_act_is_readable(tmp_path):
    report = _diagnose(tmp_path, _late_jump())
    hit, = [f for f in report["findings"] if f["id"] == "D-read-stability"]
    assert hit["severity"] == "major" and hit["waivable"] is True
    assert hit["target"] == "coil" and hit["scroll_delta"] == 120
    assert hit["opacity_before"] >= .99 and hit["opacity_after"] < .5


def test_natural_specs_anchor_is_clicked_and_remains_readable(tmp_path):
    report = _diagnose(tmp_path, _html('<a href="#specs">规格</a>'))
    assert "D-read-stability" not in {f["id"] for f in report["findings"]}
    sample, = report["story"]["read_probes"]
    assert sample["target"] == "specs" and sample["scroll_y"] == 3680
    assert sample["scroll_delta"] == 120 and sample["opacity_after"] == 1


def test_data_target_detects_nested_copy_fade_while_act_stays_opaque(tmp_path):
    html = _html('<button data-target="coil">声音</button>', """
      document.querySelector('button').onclick = () => jump(.30);
      addEventListener('scroll', () => {
        const fading = scrollY > 1600 && scrollY < 1700;
        document.querySelector('#copy').style.opacity = fading ? '.6' : '1';
        document.querySelector('#copy h2').style.opacity = fading ? '.75' : '1';
      });""")
    report = _diagnose(tmp_path, html)
    hit, = [f for f in report["findings"] if f["id"] == "D-read-stability"]
    assert hit["opacity_after"] == pytest.approx(.45)


def test_aria_current_navigation_follows_landed_act_and_hidden_text(tmp_path):
    html = _html('<button aria-current="false">声音</button>', """
      document.querySelector('button').onclick = () => jump(.30);
      addEventListener('scroll', () => {
        document.querySelector('#copy').style.visibility = scrollY > 1600 && scrollY < 1700 ? 'hidden' : '';
      });""")
    report = _diagnose(tmp_path, html)
    hit, = [f for f in report["findings"] if f["id"] == "D-read-stability"]
    assert hit["target"] == "coil" and hit["opacity_after"] == 0


def test_jump_waits_for_text_fade_in_before_testing_visibility(tmp_path):
    html = _html('<a href="#specs">规格</a>', """
      addEventListener('scroll', () => {
        document.querySelector('#specs h2').style.visibility = scrollY > 3780 ? 'hidden' : '';
      });""", """
      #specs h2 { opacity: 0; transition: opacity 400ms linear }
      #specs:target h2 { opacity: 1 }
      """)
    hit, = [f for f in _diagnose(tmp_path, html)["findings"] if f["id"] == "D-read-stability"]
    assert hit["element"] == "h2" and hit["opacity_before"] == 1 and hit["opacity_after"] == 0


def test_caption_fade_and_body_at_exact_half_opacity_are_not_read_failures(tmp_path):
    html = _html('<a href="#specs">规格</a>', """
      addEventListener('scroll', () => {
        document.querySelector('figcaption').style.opacity = scrollY > 3780 ? '0' : '1';
        document.querySelector('#specs p').style.opacity = scrollY > 3780 ? '.5' : '1';
      });""").replace("全天续航</h2>", "全天续航</h2><figure><figcaption>外观示意</figcaption></figure>")
    report = _diagnose(tmp_path, html)
    assert not [f for f in report["findings"] if f["id"] == "D-read-stability"]
    assert report["story"]["read_probes"][0]["opacity_after"] == .5


def test_bad_targets_and_bottom_do_not_borrow_a_visible_act_or_fake_travel():
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            page = browser.new_page()
            page.set_content("""<body style="margin:0"><nav style="position:fixed;z-index:1">
              <button data-target="[=">残缺</button><a href="#missing">缺失</a>
              <a href="#end">尾声</a></nav>
              <section data-act="other" style="height:200vh">无关正文</section>
              <footer id="end" style="height:100vh">结束</footer>""")
            samples = stage_probe._probe_read_stability(page, None, None, 1500)
        finally:
            browser.close()
    assert [s["status"] for s in samples] == ["invalid_target", "no_visible_target", "scroll_unavailable"]
    assert samples[-1]["scroll_delta"] == 0


def test_read_stability_explain_matches_waivable_launch_rule(tmp_path):
    rule = _cli(tmp_path, "lookup", "--explain", "D-read-stability")
    assert rule["kind"] == "diagnostic" and rule["severity"] == "major"
    assert rule["waivable"] and "120" in rule["harm"] and rule["fix"]
    assert prism.LAUNCH_RULES[rule["id"]] == launch_checks.LAUNCH_RULES[rule["id"]]


def test_waive_suppresses_measured_read_failure_without_dropping_evidence(tmp_path):
    report = _diagnose(tmp_path, _late_jump(), "--waive", "D-read-stability:短促的节拍交接已确认")
    assert [w["id"] for w in report["waived"]] == ["D-read-stability"]
    assert "D-read-stability" not in {f["id"] for f in report["findings"]}
    assert report["story"]["read_probes"][0]["opacity_after"] < .5


def test_track_c_local_stage_guidance_and_byte_budgets():
    for name, limit in (("references/launch.md", 6144), ("cards/scroll-stage.js", 4096), ("SKILL.md", 12198)):
        assert (SKILL / name).stat().st_size <= limit
    guide = (SKILL / "references/launch.md").read_text(encoding="utf-8")
    for term in ("自然文档流", "局部 sticky", "跨章", "最大字号", "按需展开", "D-read-stability"):
        assert term in guide
