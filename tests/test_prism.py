"""Regression checks against real OOXML packages and headless Chromium."""
import base64
import importlib.util
import json
import subprocess
import sys
from io import BytesIO
from itertools import combinations
from pathlib import Path
from time import perf_counter

import pytest
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

SCRIPT = Path(__file__).resolve().parents[1] / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism", SCRIPT)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)


def cli(*args, expected=0):
    result = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                            capture_output=True, text=True, timeout=40)
    assert result.returncode == expected, result.stderr or result.stdout
    return json.loads(result.stdout) if result.stdout else None


def save_text_deck(path, text="Quarterly revenue", foreground="171717", background="FFE600", size=12):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(background)
    shape.text = text
    font = shape.text_frame.paragraphs[0].runs[0].font
    font.color.rgb = RGBColor.from_string(foreground)
    font.size = Pt(size)
    deck.save(path)
    return deck, shape


def swatch():
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "#ff0033").save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


@pytest.mark.parametrize("surface", ["ppt", "html"])
def test_lookup_latency_and_wire_size(surface):
    start = perf_counter()
    result = prism.lookup(surface, intent="delta attribution bridge", brand="keynote-signal")
    elapsed = perf_counter() - start
    assert elapsed < .050
    lenses = result["lenses"]
    assert len(lenses) == 3
    assert all(lens["when_not_to_use"] and lens["creative_springboard"] for lens in lenses)
    assert result["brand_rules"]["palette"]["accent"] == "#FFE600"
    if surface == "ppt":
        assert lenses[0]["id"] == "ppt-bridge-attribution"
    # Also bound the worst possible triple in the shipped catalog, in UTF-8 bytes.
    cards = prism.cards("deck-lenses" if surface == "ppt" else "html-lenses")
    for triple in combinations(cards, 3):
        projected = [{key: card[key] for key in lenses[0]} for card in triple]
        assert len((prism.compact({**result, "lenses": projected}) + "\n").encode()) < 2000


@pytest.mark.parametrize("flags", ["no_drivers", "two_periods_only"])
def test_inapplicable_lens_cannot_rank(flags):
    result = prism.lookup("ppt", "drivers attribution waterfall bridge kpi trend", flags)
    ids = {c["id"] for c in result["lenses"]}
    assert len(ids) == 3
    assert "ppt-bridge-attribution" not in ids
    if flags == "two_periods_only":
        assert "ppt-focal-metric-trend" not in ids


@pytest.mark.parametrize("surface", ["pptx", "html"])
@pytest.mark.parametrize(("fg", "bg", "passed"), [
    ("FFFFFF", "FFE600", False), ("FFE600", "FFFFFF", False), ("171717", "FFE600", True),
])
def test_yellow_contrast_boundary(tmp_path, surface, fg, bg, passed):
    path = tmp_path / f"contrast.{surface}"
    if surface == "pptx":
        save_text_deck(path, foreground=fg, background=bg)
    else:
        path.write_text(f'<section style="background:#{bg}"><p><span style="color:#{fg}">Price</span></p></section>')
    report = cli("verify", path, "--brand", "keynote-signal", expected=0 if passed else 1)
    check = report["boundary_checks"]["contrast_floor"]
    assert check["passed"] is passed
    assert report["all_passed"] is passed
    if not passed:
        issue, = check["issues"]
        assert (issue["foreground"], issue["background"]) == (f"#{fg}", f"#{bg}")
        assert issue["ratio"] < issue["minimum"]


@pytest.mark.parametrize(("size", "passed"), [(17.9, False), (18, True)])
def test_large_type_contrast_cutoff(tmp_path, size, passed):
    path = tmp_path / "large.pptx"
    save_text_deck(path, foreground="888888", background="FFFFFF", size=size)
    assert prism.verify(path)["boundary_checks"]["contrast_floor"]["passed"] is passed


def test_unoccluded_ui_area(tmp_path):
    path = tmp_path / "nested.html"
    photo = base64.b64encode(swatch().read()).decode()
    path.write_text(f'''<!doctype html><style>
        * {{ margin:0; padding:0; border:0 }}
        main,article {{ width:1000px; height:500px; background:white; position:relative }}
        button,aside {{ position:absolute; width:100px; height:50px }}
        aside {{ background:lime }} button {{ background:#ffe600 }}
        img,svg {{ position:absolute; left:200px; width:400px; height:400px }}
        </style><main><article><aside></aside><button>Go</button>
        <img src="data:image/png;base64,{photo}"><svg style="left:600px"><rect width="400" height="400" fill="blue"/></svg>
        </article></main>''')
    report = cli("deconstruct", path)
    shares = report["ui_color_shares"]
    assert shares["#FFE600"] == pytest.approx(.01, abs=.0002)
    assert shares["#FFFFFF"] == pytest.approx(.99, abs=.0002)
    assert report["ui_accent_share"] == pytest.approx(.01, abs=.0002)
    assert set(shares) == {"#FFE600", "#FFFFFF"}
    assert report["innerWidth"] == report["scrollWidth"] == 1440


def test_fact_tuples_notes_and_visible_cells(tmp_path):
    path = tmp_path / "facts.pptx"
    deck, shape = save_text_deck(path, "Revenue rose 12% in Q1 2026 (excluding returns)")
    slide = deck.slides[0]
    table = slide.shapes.add_table(1, 2, Inches(1), Inches(3), Inches(3), Inches(1)).table
    table.cell(0, 0).text, table.cell(0, 1).text = "Orders", "174"
    slide.notes_slide.notes_text_frame.text = "Source: audited ledger"
    deck.save(path)
    out = tmp_path / "ir.json"
    cli("extract-ir", path, "--out", out)
    ir = json.loads(out.read_text())
    fact = next(f for f in ir["fact_tuples"] if "Revenue" in f["text"])
    assert fact["unit"] == "%" and fact["period"] == "Q1 2026" and fact["qualifier"] == "(excluding returns)"
    assert fact["source_slide"] == 1
    assert cli("verify", path, "--facts", out)["boundary_checks"]["fact_coverage"]["coverage"] == 1
    locked = [fact, {"id": "row", "must_include": ["Orders", {"regex": r"\b174\b"}]},
              {"id": "note", "value": "audited ledger"}]
    out.write_text(json.dumps(locked))
    shape.text = "Revenue rose in Q1 2026"
    deck.save(path)
    report_path = tmp_path / "report.json"
    cli("verify", path, "--facts", out, "--out", report_path, expected=1)
    check = json.loads(report_path.read_text())["boundary_checks"]["fact_coverage"]
    assert not check["passed"] and check["coverage"] == pytest.approx(2/3)
    assert check["missing"] == [fact["id"]]


def test_native_content_and_raster_bounds(tmp_path):
    path = tmp_path / "inventory.pptx"
    deck = Presentation()
    for _ in range(2):
        slide = deck.slides.add_slide(deck.slide_layouts[5])
        slide.shapes.title.text = "Operating margin"
    chart = CategoryChartData()
    chart.categories = ["Q1", "Q2"]
    chart.add_series("Margin", (12, 15))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(3), Inches(2), chart)
    slide.shapes.add_picture(swatch(), -Pt(3), 0, deck.slide_width + Pt(3), deck.slide_height)
    deck.save(path)
    ir = prism.extract_ir(path)
    slide_ir = ir["slides"][1]
    series, = slide_ir["charts"][0]
    assert series["name"] == "Margin" and series["categories"] == ["Q1", "Q2"]
    assert list(map(float, series["values"])) == [12, 15]
    assert ir["duplicate_topics"] == {"operating margin": [1, 2]}
    assert ir["unparsed_media_count"] == len(slide_ir["media"]) == 1
    stats = prism.deconstruct(path)["slides"][1]
    assert (stats["shape_count"], stats["native_charts"], stats["media_images"]) == (3, 1, 1)
    assert stats["whitespace_estimate"] == 0
    checks = prism.verify(path)["boundary_checks"]
    assert not checks["editability_or_liveness"]["passed"]
    assert {i[1] for i in checks["geometry_integrity"]["issues"]} == {"out_of_bounds", "full_slide_raster"}


def test_cjk_declaration(tmp_path):
    path = tmp_path / "cjk.pptx"
    deck, shape = save_text_deck(path, "收入")
    assert not prism.verify(path)["boundary_checks"]["geometry_integrity"]["passed"]
    ea = OxmlElement("a:ea")
    ea.set("typeface", "PingFang SC")
    shape.text_frame.paragraphs[0].runs[0]._r.get_or_add_rPr().append(ea)
    deck.save(path)
    assert prism.verify(path)["all_passed"]


def test_html_liveness_geometry_and_visible_facts(tmp_path):
    path = tmp_path / "app.html"
    path.write_text('''<div role="tablist"><button role="tab">Active</button>
       <button role="tab" onclick="document.querySelector('output').textContent='Updated'">Other</button></div>
       <output>Ready</output><details><summary>More</summary>Expanded</details>
       <input type="range" oninput="document.querySelector('output').textContent=value">
       <button onclick="document.querySelector('[hidden]').textContent='Invisible'">Dead</button>
       <div hidden>Secret</div><div style="width:1600px;margin-left:-3px">Overflow</div>
       <p style="position:absolute;top:200px">Collision</p><p style="position:absolute;top:200px">Collision</p>''')
    facts = tmp_path / "locked.json"
    facts.write_text('[{"id":"invisible","value":"Secret"}]')
    checks = cli("verify", path, "--facts", facts, expected=1)["boundary_checks"]
    assert checks["fact_coverage"]["missing"] == ["invisible"]
    geometry = checks["geometry_integrity"]
    assert geometry["scrollWidth"] > geometry["innerWidth"]
    assert not geometry["passed"] and geometry["negative_margins"] and geometry["overlaps"]
    live = checks["editability_or_liveness"]
    assert not live["passed"] and live["control_groups"] == 4 and live["dead_controls"] == 1


@pytest.mark.parametrize("ext", ["txt", "md", "html"])
def test_document_ir(tmp_path, ext):
    path = tmp_path / f"brief.{ext}"
    path.write_text("<h1>Sales</h1><ul><li>Growth 15%</li></ul>" if ext=="html" else "# Sales\n- Growth 15%\n")
    ir = prism.extract_ir(path)
    assert ir["headings"] == ["Sales"] and ir["bullet_points"] == ["Growth 15%"]
    assert "15%" in ir["metric_tokens"] and ir["fact_tuples"][0]["text"] == "Growth 15%"


def test_design_system_directory(tmp_path):
    (tmp_path / "manifest.json").write_text('{"name":"Example"}')
    (tmp_path / "tokens.css").write_text(":root { --ink: #171717; }")
    (tmp_path / "DESIGN.md").write_text("# Example\nUse strong contrast.")
    info = cli("deconstruct", tmp_path)
    assert info["manifest"]["name"] == "Example"
    assert "--ink" in info["tokens_css"] and "strong contrast" in info["design_summary"]


def test_fact_spans_and_effective_opacity(tmp_path):
    path = tmp_path / "inline.html"
    path.write_text('<main style="background:white"><p style="opacity:.15">Growth <b>12.0%</b> YoY</p></main>')
    ir = prism.extract_ir(path)
    assert ir["fact_tuples"][0]["text"] == "Growth 12.0% YoY"
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps(ir))
    checks = prism.verify(path, facts)["boundary_checks"]
    assert checks["fact_coverage"]["passed"]
    assert not checks["contrast_floor"]["passed"]
    assert all(issue["ratio"] < 2 for issue in checks["contrast_floor"]["issues"])


def test_rotated_group_bounds_and_hidden_fact(tmp_path):
    path = tmp_path / "group.pptx"
    deck, caption = save_text_deck(path, "Draft 420")
    caption._element.xpath("./p:nvSpPr/p:cNvPr")[0].set("hidden", "1")
    group = deck.slides[0].shapes.add_group_shape()
    group.shapes.add_textbox(Inches(1), Inches(.2), Inches(4), Inches(.4)).text = "Wide label"
    group.rotation = 90
    deck.save(path)
    facts = tmp_path / "facts.json"
    facts.write_text('[{"id":"draft","value":"420"}]')
    checks = prism.verify(path, facts)["boundary_checks"]
    assert checks["geometry_integrity"]["issues"][0][1] == "out_of_bounds"
    assert checks["fact_coverage"]["missing"] == ["draft"]


def test_unbranded_lookup_without_optional_dependencies():
    result = subprocess.run([sys.executable, "-S", str(SCRIPT), "lookup", "--surface", "html"],
                            capture_output=True, text=True, timeout=5, check=True)
    assert len(json.loads(result.stdout)["lenses"]) == 3


def test_spa_rerender_controls(tmp_path):
    html_file = tmp_path / "spa.html"
    html_file.write_text("""<!doctype html><html><body>
      <div id="bar" role="group">
        <button class="active" onclick="render('A')">Tab A</button>
        <button onclick="render('B')">Tab B</button>
      </div>
      <div id="out">State: A</div>
      <script>
        function render(v) {
          document.getElementById('bar').innerHTML =
            '<button class="'+(v==='A'?'active':'')+'" onclick="render(\\'A\\')">Tab A</button>' +
            '<button class="'+(v==='B'?'active':'')+'" onclick="render(\\'B\\')">Tab B</button>';
          document.getElementById('out').innerText = 'State: ' + v;
        }
      </script>
    </body></html>""", encoding="utf-8")
    out = prism.verify(html_file)
    assert out["boundary_checks"]["editability_or_liveness"]["passed"] is True
    assert out["boundary_checks"]["editability_or_liveness"]["dead_controls"] == 0
