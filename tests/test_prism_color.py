"""Dynamic palette engine: inference, physics guarantees, ledger repulsion, swatch and diagnose hand-off."""
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_color_test_engine", SCRIPT)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
color = engine.companion("prism_color")
ledger = engine.companion("prism_ledger")

INTENTS = ["四家云厂商竞品对比", "季度营收现状 vs 目标", "博物馆陶瓷器物三阶段展览", "climate policy brief for city council",
           "AI chip market share", "hospital patient wait times", "music festival launch", "untitled"]
AXES = [{}, {"task": "decide"}, {"task": "learn", "medium": "print"}, {"task": "persuade", "medium": "projector"},
        {"audience": "exec", "tone": "precise", "medium": "live"}]
REASON = "{\"action\":\"Choose the plan\",\"success\":\"Names the gap\",\"decision_basis\":\"Two quarters\"}"


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    home = tmp_path / "state"
    monkeypatch.setenv("PRISM_HOME", str(home))
    return home


def run(*args, code=0):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, timeout=60)
    assert proc.returncode == code, proc.stderr.decode() or proc.stdout.decode()
    return proc


def palette(*args):
    return json.loads(run("palette", *args).stdout)


def all_schemes():
    for intent in INTENTS:
        for axes in AXES:
            for k in ("auto", 2, 3, 4):
                yield intent, axes, k, color.generate(intent, axes, k=k)


@pytest.mark.parametrize("intent,expected", [
    ("四家云厂商竞品对比", 4), ("compare 5 competitors on price", 4), ("four regions side by side", 4),
    ("季度营收现状 vs 目标", 2), ("辟谣：三个流言的对账", 3), ("myth vs fact", 2),
    ("产品战略三支柱", 3), ("three stages of the rollout", 3)])
def test_k_inference_from_intent(intent, expected):
    result = color.generate(intent)
    assert result["k"] == expected and result["k_basis"].startswith("intent mentions")
    assert all(s["k"] == expected and len(s["hues"]) == expected for s in result["schemes"])


def test_k_inference_from_axes_and_brief():
    assert color.generate("", {"task": "decide"})["k"] == 2
    assert color.generate("", {"task": "scan"})["k"] == 2
    for task in ("learn", "persuade", "explore"):
        assert color.generate("", {"task": task})["k"] == 3
    result = color.generate("", {"task": "decide"}, {"competitors": ["a", "b", "c", "d"]})
    assert result["k"] == 4 and result["k_basis"] == "brief.competitors has 4 items"
    assert color.generate("", {"task": "learn"}, {"reader": {"action": "pick one of 4 vendors"}})["k"] == 4


@pytest.mark.parametrize("k,ratio,markers", [(2, "70:30", None), (3, "60:25:15", None), (4, "25:25:25:25", ["●", "▲", "■", "◆"])])
def test_explicit_k_shapes_every_scheme(k, ratio, markers):
    result = color.generate("quarterly review", k=k)
    assert result["k_basis"] == "set by --k" and result["brief_hint"] == {"palette_k": k}
    assert [s["id"] for s in result["schemes"]] == ["A", "B", "C"]
    assert [s["harmony"] for s in result["schemes"]] == ["counterpoint", "wada-analogous-clash", "stage-contrast"]
    assert [s["recommended"] for s in result["schemes"]] == [True, False, False]
    for s in result["schemes"]:
        assert s["ratio"] == ratio and s.get("markers") == markers and sum(h["share"] for h in s["hues"]) == 100
        assert [h["role"] for h in s["hues"]] == [f"c{i}" for i in range(1, k + 1)]
        assert s["focal"] in {h["hex"] for h in s["hues"]}
        names = {"--p-ground", "--p-surface", "--p-ink", "--p-muted", "--p-line"}
        names |= {f"--p-c{i}" for i in range(1, k + 1)} | {f"--p-c{i}-tint" for i in range(1, k + 1)}
        assert set(s["css_vars"]) == names
        assert s["css_vars"]["--p-ground"] == s["ground"] and s["css_vars"]["--p-c1"] == s["hues"][0]["hex"]


def test_wcag_grayscale_cvd_and_slop_guarantees():
    for intent, axes, k, result in all_schemes():
        for s in result["schemes"]:
            where = f"{intent}/{axes}/{k}/{s['id']}"
            g, surf = s["ground"], s["surface"]
            assert color.contrast(s["ink"], g) >= 10.5 and color.contrast(s["ink"], surf) >= 10.5, where
            assert color.contrast(s["ink_muted"], g) >= 4.8, where
            for h in s["hues"]:
                assert color.contrast(h["hex"], g) >= 4.5 and color.contrast(h["hex"], surf) >= 4.5, where
                assert h["contrast_on_ground"] == round(color.contrast(h["hex"], g), 2)
                assert color.contrast(s["ink"], h["tint"]) >= 7.0, where
                assert h["on_fill"] in ("#FFFFFF", "#111318") and color.contrast(h["on_fill"], h["hex"]) >= 4.5, where
                if s["polarity"] == "light":
                    assert not 250 <= color.hex_oklch(h["hex"])[2] <= 292, where
            hexes = [h["hex"] for h in s["hues"]]
            lightness = [color.hex_oklab(x)[0] for x in hexes]
            for i in range(len(hexes)):
                for j in range(i + 1, len(hexes)):
                    assert color.cvd_delta(hexes[i], hexes[j]) >= .06, where
                    for kind in color.CVD:
                        assert math.dist(color.simulate(hexes[i], kind), color.simulate(hexes[j], kind)) >= .06, where
                    if len(hexes) <= 3:
                        assert abs(lightness[i] - lightness[j]) >= .06, where


def test_viénot_simulation_collapses_red_green_but_keeps_luminance_axis():
    red, green = "#D62728", "#2CA02C"
    assert math.dist(color.hex_oklab(red), color.hex_oklab(green)) > .2
    assert math.dist(color.simulate(red, "deuteranopia"), color.simulate(green, "deuteranopia")) < .15
    assert color.contrast("#FFFFFF", "#000000") == pytest.approx(21)
    assert color.hex_oklab("#FF0000") == pytest.approx(ledger.oklab([255, 0, 0]), abs=1e-6)
    assert color.oklch_hex(*color.hex_oklch("#3A7D44")) == "#3A7D44"


def test_schemes_differ_and_b_avoids_the_default_paper_cluster():
    for intent, axes, k, result in all_schemes():
        a, b, c = result["schemes"]
        assert len({a["ground"], b["ground"], c["ground"]}) == 3 or axes.get("medium") in ("print", "projector")
        assert len({tuple(h["hex"] for h in s["hues"]) for s in (a, b, c)}) == 3
        assert c["polarity"] == ("light" if axes.get("medium") in ("print", "projector") else "dark")
        assert a["ground"] in ("#FFFFFF", "#F8F9FA") and b["ground"] not in ("#FFFFFF", "#F8F9FA")
        assert not ledger.default_palette({"headline_serif": True, "bg_hex": b["ground"],
                                           "accent_hexes": [h["hex"] for h in b["hues"]]})


def test_dynamic_seeding_and_determinism():
    hues = {color.generate(intent)["h0"] for intent in INTENTS}
    assert len(hues) >= 6
    assert color.generate("AI chip market share") == color.generate("AI chip market share")
    assert color.generate("finance revenue")["seed"]["theme"] == "finance"
    assert color.generate("医院患者等待时间")["seed"]["theme"] == "health"
    assert all(abs(color.generate(i)["seed"].get("offset", 0)) <= 22 for i in INTENTS)


@pytest.mark.parametrize("medium", ["print", "projector"])
def test_print_and_projector_keep_every_scheme_light(medium):
    for k in (2, 3, 4):
        result = palette("--intent", "季度复盘", "--axes", f"medium={medium}", "--k", k)
        assert result["medium"] == medium
        assert all(s["polarity"] == "light" and color.hex_oklch(s["ground"])[0] > .9 for s in result["schemes"])
        c = result["schemes"][2]
        assert c["ground"] == "#FFFFFF" and c["name_zh"].startswith("脆白正交")
    dark = palette("--intent", "季度复盘", "--axes", "medium=live")["schemes"][2]
    assert dark["polarity"] == "dark" and color.hex_oklch(dark["ground"])[0] < .2
    assert all(.7 <= h["oklch"][0] <= .9 for h in dark["hues"])


def test_anchor_seeds_hue_and_bypasses_guards(state):
    result = palette("--anchor", "0f766e", "--k", "3")
    anchor_hue = color.hex_oklch("#0F766E")[2]
    assert result["seed"] == {"source": "anchor", "anchor": "#0F766E", "hue": round(anchor_hue, 1)}
    assert result["h0"] == round(anchor_hue, 1) and result["schemes"][0]["name_zh"].endswith("品牌锚色")
    assert color.hue_gap(result["schemes"][0]["hues"][0]["oklch"][2], anchor_hue) < 6
    violet = color.generate(anchor="#7C3AED", k=2)
    assert 250 <= violet["h0"] <= 300 and 250 <= violet["schemes"][0]["hues"][0]["oklch"][2] <= 300
    clash = [{"palette": [{"rgb": list(color.hex_rgb("#0F766E")), "share": .5}], "bg_class": "neutral"}] * 3
    assert not color.generate(anchor="#0F766E", recent=clash)["ledger"]["repelled"]
    assert b"#RRGGBB" in run("palette", "--anchor", "teal", code=2).stderr
    assert b"chromatic" in run("palette", "--anchor", "#777777", code=2).stderr
    assert b"--count" in run("palette", "--count", "4", code=2).stderr


def ledger_entry(hex_value, bg_class="neutral"):
    return {"palette": [{"rgb": [250, 250, 250], "share": .8}, {"rgb": list(color.hex_rgb(hex_value)), "share": .2}],
            "bg_class": bg_class, "path": "/tmp/x.html", "project": "p"}


def test_ledger_repulsion_rotates_away_from_recent_hues(state):
    intent = "AI chip market share"
    base = palette("--intent", intent)
    assert base["ledger"] == {"checked": 0, "recent_hues": [], "repelled": False, "rotation": 0, "reasons": []}
    near = color.oklch_hex(.6, .12, base["h0"] + 10)
    state.mkdir()
    (state / "ledger.jsonl").write_text(json.dumps(ledger_entry(near)) + "\n")
    moved = palette("--intent", intent)
    assert moved["ledger"]["repelled"] and moved["ledger"]["checked"] == 1
    assert 55 <= moved["ledger"]["rotation"] <= 95 or color.hue_gap(moved["h0"], base["h0"]) > 32
    assert color.hue_gap(moved["h0"], base["h0"] + 10) > 32
    far = color.oklch_hex(.6, .12, base["h0"] + 180)
    (state / "ledger.jsonl").write_text(json.dumps(ledger_entry(far)) + "\n")
    assert not palette("--intent", intent)["ledger"]["repelled"]


def test_ledger_repulsion_on_three_same_polarity_grounds(state):
    intent = "AI chip market share"
    base = color.generate(intent)
    grey = [{"palette": [{"rgb": [20, 22, 26], "share": 1}], "bg_class": "dark"}] * 3
    moved = color.generate(intent, recent=grey)
    assert moved["ledger"]["repelled"] and "same dark ground" in moved["ledger"]["reasons"][0]
    assert color.hue_gap(moved["h0"], base["h0"]) >= 55 - 1
    mixed = [{**grey[0], "bg_class": c} for c in ("dark", "neutral", "dark")]
    assert not color.generate(intent, recent=mixed)["ledger"]["repelled"]


def test_swatch_is_offline_and_passes_hard_boundaries(tmp_path):
    out, swatch = tmp_path / "palettes.json", tmp_path / "swatch.html"
    run("palette", "--intent", "四家云厂商竞品对比", "--axes", "task=decide", "--swatch", swatch, "--out", out)
    result = json.loads(out.read_text())
    assert result["swatch"] == str(swatch.resolve())
    page = swatch.read_text()
    assert "http://" not in page and "https://" not in page and "<script" not in page and "@media" not in page
    for s in result["schemes"]:
        assert f"方案 {s['id']}" in page and all(h["hex"] in page for h in s["hues"])
        assert all(f"{k}:{v}" in page for k, v in s["css_vars"].items())
    assert page.count("◆") >= 3 and "推荐" in page
    report = json.loads(run("verify", swatch, "--medium", "static", "--viewports", "1440x900").stdout)
    checks = report["boundary_checks"]
    assert all(checks[k]["passed"] for k in ("contrast_floor", "geometry_integrity", "hidden_at_rest", "viewport_fit")), checks


HUE_PAGE = """<!doctype html><style>body{{margin:0;background:#fff;color:#16181d;font:18px Arial,sans-serif}}
main{{padding:48px 96px}}.row{{display:flex;gap:24px}}.row div{{width:200px;height:120px}}</style><main>
<h1>Five series</h1><p>Each block is one series.</p><div class="row">{blocks}</div></main>"""


@pytest.mark.parametrize("extra,fires", [({}, True), ({"palette_k": 2}, True), ({"palette_k": 3}, False),
                                         ({"palette_k": 4}, False), ({"palette": {"hues": [{}, {}, {}, {}]}}, False)])
def test_diagnose_hue_noise_respects_declared_palette(tmp_path, extra, fires):
    blocks = "".join(f'<div style="background:{c}"></div>' for c in ("#C62828", "#8A7A00", "#2E7D32", "#00838F", "#1565C0"))
    page = tmp_path / "hues.html"
    page.write_text(HUE_PAGE.format(blocks=blocks))
    brief = tmp_path / "brief.json"
    brief.write_text(json.dumps({"reader": json.loads(REASON), "axes": {"task": "decide", "tone": "precise", "medium": "static"},
                                 **extra}))
    result = json.loads(run("diagnose", page, "--brief", brief, "--viewports", "1440x900").stdout)
    hit = [f for f in result["findings"] if f["id"] == "D-hue-noise"]
    assert bool(hit) == fires
    if hit:
        limit = max(3, extra.get("palette_k", 0) + 2) if extra.get("palette_k", 0) >= 2 else 3
        assert hit[0]["measured"] == f"chromatic_hue_count=5; flagged when > {limit}"


def test_brief_rejects_malformed_palette_fields(tmp_path):
    page = tmp_path / "p.html"
    page.write_text("<h1>x</h1>")
    for bad in ({"palette_k": 7}, {"palette_k": "3"}, {"palette": []}):
        brief = tmp_path / "brief.json"
        brief.write_text(json.dumps({"reader": json.loads(REASON), **bad}))
        assert b"palette" in run("diagnose", page, "--brief", brief, code=2).stderr
