"""v4.4 Remaster Color Engine: `palette --from <deck.pptx|page.html>` extraction, jewel calibration, 4-layer schemes."""
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v44_engine", SCRIPT)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
color = engine.companion("prism_color")
LAYERS = ("anchor_dark", "anchor_ink", "recessed", "recessed_line", "recessed_ink")


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def run(*args, code=0):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, timeout=120)
    assert proc.returncode == code, proc.stderr.decode() or proc.stdout.decode()
    return proc


def rect(shapes, x, y, w, h, hex_value):
    shape = shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(hex_value)
    shape.line.fill.background()
    return shape


def lemon_grass_deck(path):
    """Acidic lemon lane + pastel grass lane on an off-white slide, with every shape kind the extractor must handle."""
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = RGBColor(0xFA, 0xFA, 0xF8)
    lane = rect(slide.shapes, .5, 1.2, 6, 2.5, "F6EC8E")
    run_ = lane.text_frame.paragraphs[0].add_run()
    run_.text = "Inbound lane"
    run_.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    group = slide.shapes.add_group_shape()
    rect(group.shapes, 7, 1.2, 5.5, 2.5, "1E9E5A")
    table = slide.shapes.add_table(2, 2, Inches(.5), Inches(4.2), Inches(6), Inches(2)).table
    for cell in (table.cell(0, 0), table.cell(0, 1)):
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor.from_string("F6EC8E")
    rect(slide.shapes, 0, 0, 13.333, .1, "D03030")  # thin full-width edge strip: ignored
    hidden = rect(slide.shapes, 7, 4.2, 2, 2, "2050D0")
    hidden._element.nvSpPr.cNvPr.set("hidden", "1")
    themed = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.5), Inches(4.2), Inches(2), Inches(2))
    themed.fill.solid()
    themed.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_2  # no .rgb: ignored
    png = path.with_suffix(".png")
    Image.new("RGB", (40, 40), (200, 20, 120)).save(png)
    slide.shapes.add_picture(str(png), Inches(11.6), Inches(4.2), Inches(1.5), Inches(1.5))  # raster: ignored
    deck.save(path)
    return path


def assert_scheme_physics(s, role_min=4.5):
    k = s["k"]
    assert len(s["hues"]) == k and s["focal"] == s["hues"][0]["hex"]
    for name in LAYERS:
        assert s[name].startswith("#") and s["css_vars"][f"--p-{name.replace('_', '-')}"] == s[name]
    for base in ("--p-ground", "--p-surface", "--p-ink", "--p-muted", "--p-line", "--p-focal"):
        assert base in s["css_vars"]
    assert color.contrast(s["anchor_ink"], s["anchor_dark"]) >= 7
    assert color.contrast(s["recessed_ink"], s["recessed"]) >= 4.5
    for g in (s["ground"], s["surface"]):
        assert color.contrast(s["ink"], g) >= 10.5 and color.contrast(s["ink_muted"], g) >= 4.8
    for x in s["hues"]:
        assert min(color.contrast(x["hex"], s["ground"]), color.contrast(x["hex"], s["surface"])) >= role_min
        assert color.contrast(x["on_fill"], x["hex"]) >= 4.5
        assert color.contrast(s["ink"], x["tint"]) >= 7.0
        for key in ("", "-tint", "-fill-ink"):
            assert f"--p-{x['role']}{key}" in s["css_vars"]
    for a, b in itertools.combinations([x["hex"] for x in s["hues"]], 2):
        assert color.cvd_delta(a, b) >= .06
    lightness = sorted(x["oklch"][0] for x in s["hues"])
    step = .05 if k <= 3 else .04  # engine steps .066 for k<=3, .045 for k=4
    assert all(b - a >= step for a, b in zip(lightness, lightness[1:])), lightness
    if k == 4:
        assert s["markers"] == color.MARKERS


def test_pptx_remaster_calibrates_hues_and_swatch_passes_diagnose(tmp_path):
    src = lemon_grass_deck(tmp_path / "lanes.pptx")
    out, swatch = tmp_path / "remaster.json", tmp_path / "swatch.html"
    run("palette", "--from", src, "--swatch", swatch, "--out", out)
    result = json.loads(out.read_text())
    assert result["mode"] == "remaster" and result["k"] == 2 and result["brief_hint"] == {"palette_k": 2}
    source = result["source_palette"]
    assert source["file"] == "lanes.pptx" and source["ground"] == "#FAFAF8"
    assert {e["hex"] for e in source["extracted"]} == {"#F6EC8E", "#1E9E5A"}
    assert abs(sum(e["weight_share"] for e in source["extracted"]) - 1) < .01
    yellow = next(e for e in source["extracted"] if e["hex"] == "#F6EC8E")
    assert yellow["oklch"] == [round(v, 3) if i < 2 else round(v, 1) for i, v in enumerate(color.hex_oklch("#F6EC8E"))]
    assert [s["id"] for s in result["schemes"]] == ["A", "B", "C"]
    a, b, c = result["schemes"]
    assert (a["recommended"], a["harmony"], a["polarity"], a["name_zh"]) == (True, "remaster-architectural", "light",
                                                                             "推荐 · 暖石深墨高管风")
    assert (a["ground"], a["surface"], a["anchor_dark"], a["recessed"]) == ("#F4F5F0", "#FFFFFF", "#0F172A", "#EEF1F4")
    assert (b["harmony"], b["polarity"], b["recommended"]) == ("remaster-mineral", "light", False)
    assert (c["harmony"], c["polarity"], c["ground"], c["surface"]) == ("remaster-obsidian", "dark", "#0B1220", "#131C2E")
    for s in result["schemes"]:
        assert_scheme_physics(s)
        hues = sorted(x["oklch"][2] for x in s["hues"])
        assert 72 <= hues[0] <= 82 and 156 <= hues[1] <= 176, hues  # amber-gold and jewel teal-emerald
    assert source["extracted"][0]["hex"] == "#F6EC8E" and 72 <= result["h0"] <= 82  # lane + table cells outweigh green
    page = swatch.read_text(encoding="utf-8")
    assert "原稿提取色（Source Baseline）" in page and "#F6EC8E" in page and "#1E9E5A" in page and "#FAFAF8" in page
    assert page.count("压舱色") == 3 and page.count("退避槽") >= 3 and "--p-anchor-dark" in page
    assert 'class="card"' not in page and 'class="rec"' not in page and "<script" not in page
    for s in result["schemes"]:
        assert all(f"{k}:{v}" in page for k, v in s["css_vars"].items())
    report = json.loads(run("diagnose", swatch, "--axes", "medium=static", "--viewports", "1440x900").stdout)
    assert report["all_passed"], report["boundary_checks"]
    assert not [f["id"] for f in report["findings"] if f["id"].startswith(("B-", "R-"))], report["findings"]


HTML_PAGE = """<!doctype html><html><head><style>
/* legacy accent #FF0000 lives only in this comment */
:root{--unused:1}
body{background:#FAFAFA;color:#222222}
.lead{color:#7C3AED}.rule{border:1px solid #7c3aed}.tag{outline-color:#7C3AED}
#f00{color:rgb(14, 116, 144)}
.chip{background:#0E7490}
@media print{.chip{background:#0E7490}}
</style></head><body>
<p class="lead" style="color:#73E;background:rgb(255,255,255)">Violet brand lead</p>
<p id="f00">Teal note</p></body></html>"""


def test_html_remaster_parses_tokens_and_keeps_user_violet(tmp_path):
    src = tmp_path / "brand.htm"
    src.write_text(HTML_PAGE, encoding="utf-8")
    source = color.extract_source_palette(src)
    assert source["ground"] == "#FAFAFA"
    assert [e["hex"] for e in source["extracted"]] == ["#7C3AED", "#0E7490"]
    assert source["extracted"][0]["weight_share"] == .571 and source["extracted"][1]["weight_share"] == .429
    result = color.generate_remaster(src)
    assert result["mode"] == "remaster" and result["k"] == 2 and "2 chromatic" in result["k_basis"]
    for s in result["schemes"]:
        assert_scheme_physics(s)
        assert min(color.hue_gap(x["oklch"][2], source["extracted"][0]["oklch"][2]) for x in s["hues"]) <= 15
    assert color.refine_remaster_hue(293.0) == 293.0


def test_hue_calibration_bounds():
    assert color.refine_remaster_hue(88.0) == 72.0 and color.refine_remaster_hue(118.0) == 82.0
    assert color.refine_remaster_hue(136.0) == 156.0 and color.refine_remaster_hue(164.0) == 176.0
    assert 156 <= color.refine_remaster_hue(color.hex_oklch("#1E9E5A")[2]) <= 176
    assert color.refine_remaster_hue(445.0) == 85.0 and color.refine_remaster_hue(30.0) == 30.0


def test_single_zero_cluster_synthesis_and_explicit_k(tmp_path):
    single = tmp_path / "single.html"
    single.write_text("<style>body{background:#FFFFFF}h1{color:#0F766E}</style><h1>One hue</h1>", encoding="utf-8")
    result = color.generate_remaster(single)
    assert result["k"] == 2 and "synthesized harmonically" in result["k_basis"]
    for s in result["schemes"]:
        assert_scheme_physics(s)
    grey = tmp_path / "grey.html"
    grey.write_text("<style>body{background:#111111;color:#EEEEEE}p{border-color:#777}</style><p>x</p>", encoding="utf-8")
    result = color.generate_remaster(grey, intent="hospital patient wait times")
    assert result["source_palette"]["extracted"] == [] and result["source_palette"]["ground"] == "#111111"
    assert result["k"] == 2 and "no chromatic source hues" in result["k_basis"]
    deck = lemon_grass_deck(tmp_path / "lanes.pptx")
    for k in (3, 4):
        result = color.generate_remaster(deck, k=str(k))
        assert result["k"] == k and result["k_basis"].startswith("set by --k (remastered from lanes.pptx)")
        assert "synthesized" in result["k_basis"]
        for s in result["schemes"]:
            assert_scheme_physics(s)
    assert color.generate_remaster(deck, k=2, count=1)["schemes"][0]["id"] == "A"
    with pytest.raises(ValueError):
        color.generate_remaster(deck, count=4)
    with pytest.raises(ValueError):
        color.generate_remaster(deck, k=5)


def test_print_medium_gives_crisp_light_scheme_c(tmp_path):
    deck = lemon_grass_deck(tmp_path / "lanes.pptx")
    result = json.loads(run("palette", "--from", deck, "--axes", "medium=print").stdout)
    c = result["schemes"][2]
    assert (c["harmony"], c["polarity"], c["name_zh"], c["ground"]) == ("remaster-print", "light", "脆白高反差打印风", "#FFFFFF")
    assert_scheme_physics(c, role_min=5.5)


def test_cli_guards(tmp_path):
    deck = lemon_grass_deck(tmp_path / "lanes.pptx")
    assert b"exclusive" in run("palette", "--from", deck, "--anchor", "#0F766E", code=2).stderr
    assert b"not found" in run("palette", "--from", tmp_path / "missing.pptx", code=2).stderr
    notes = tmp_path / "notes.txt"
    notes.write_text("#FF0000", encoding="utf-8")
    assert b".pptx, .html or .htm" in run("palette", "--from", notes, code=2).stderr
    with pytest.raises(ValueError):
        color.extract_source_palette(notes)
    before = deck.read_bytes()
    for flag in ("--swatch", "--out"):
        assert b"refusing to overwrite" in run("palette", "--from", deck, flag, deck, code=2).stderr
    assert deck.read_bytes() == before


def test_fresh_mode_is_tagged():
    result = color.generate("季度复盘")
    assert result["mode"] == "fresh" and "source_palette" not in result
    assert "anchor_dark" not in result["schemes"][0] and "--p-anchor-dark" not in result["schemes"][0]["css_vars"]


def test_skill_documents_remaster():
    skill = ROOT / "skill/SKILL.md"
    assert skill.stat().st_size <= 12288
    content = skill.read_text(encoding="utf-8")
    assert any(v in content for v in ("v4.4", "v4.5")) and "--from" in content
