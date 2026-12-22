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


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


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
              {"id": "note", "scope": "notes", "value": "audited ledger"}]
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
    assert not live["passed"] and live["control_groups"] == 4 and live["dead_controls"] == 2
    assert "group-0:DIV:" in live["dead_groups"]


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


# ---------------------------------------------------------------- v2 causal mode
import hashlib
import re
from itertools import product
from zipfile import ZipFile

REPO = SCRIPT.parents[2]
EXAMPLES = REPO / "examples"
GOLDEN = Path(__file__).resolve().parent / "golden"
CASES = {  # case -> (extension, brand, scenario axes the case was built for)
    "case1-saas-board-ppt": ("pptx", "keynote-signal",
                             "audience=exec,task=decide,medium=projector,density=medium,session=glance,tone=precise"),
    "case2-ai-pitch-html": ("html", "obsidian-precision",
                            "audience=exec,task=persuade,medium=live,density=sparse,session=glance,tone=precise"),
    "case3-market-report-html": ("html", "editorial-research",
                                 "audience=expert,task=learn,medium=live,density=dense,session=read,tone=neutral"),
}
SEVERITY_WEIGHT = {"boundary": 10, "major": 3, "minor": 1}
FINDING_KEYS = {"id", "tier", "severity", "mechanism", "measured", "why_it_hurts_scenario", "causal_fix", "waivable", "confidence"}
HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def wire(obj):
    return len((prism.compact(obj) + "\n").encode())


def ids(result, key="mechanisms"):
    return [item["id"] for item in result[key]]


def cli_raw(*args, expected=0):
    result = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, timeout=60)
    assert result.returncode == expected, result.stderr.decode() or result.stdout.decode()
    return result


@pytest.mark.parametrize("query", json.loads((GOLDEN / "lookup_v1_queries.json").read_text()), ids=lambda q: q["file"])
def test_v1_lookup_golden_bytes(query):
    args = ["lookup", "--surface", query["surface"]]
    for key in ("intent", "flags", "brand"):
        if query[key]:
            args += [f"--{key}", query[key]]
    assert cli_raw(*args).stdout == (GOLDEN / query["file"]).read_bytes()


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("stem", ["before", "after-prism"])
def test_verify_output_matches_committed_audit(case, stem):
    ext, brand, _ = CASES[case]
    audit = EXAMPLES / case / ("before-audit.json" if stem == "before" else "after-audit.json")
    assert prism.verify(EXAMPLES / case / f"{stem}.{ext}", EXAMPLES / case / "facts.json", brand) == json.loads(audit.read_text())


@pytest.mark.parametrize("with_recent", [False, True], ids=["no-ledger", "recent-ledger"])
def test_axes_exhaustive_budget_and_latency(with_recent):
    if with_recent:
        home = prism.companion("prism_env").state_home()
        home.mkdir()
        entry = {"bg_class": "warm-neutral", "headline_serif": True}
        (home / "ledger.jsonl").write_text((json.dumps(entry) + "\n") * 3)
    options = [[None, *values] for values in prism.AXES.values()]
    times, sizes, count, noted = [], [], 0, 0
    maxima = {}
    for brand in (None, *sorted(prism.BRANDS)):
        for surface in ("ppt", "html"):
            for combo in product(*options):
                axes = {k: v for k, v in zip(prism.AXES, combo) if v}
                start = perf_counter()
                result = prism.lookup_axes(surface, axes, brand=brand)
                times.append(perf_counter() - start)
                size = wire(result)
                sizes.append(size)
                count += 1
                assert size < 2048, (brand, surface, axes, size)
                hinted = "avoid_recent" in result
                noted += hinted
                if hinted not in maxima or size > maxima[hinted][0]:
                    maxima[hinted] = (size, surface, axes, brand)
                # The full payload fits: nothing had to be dropped.
                assert "omitted" not in result, (brand, surface, axes, result["omitted"])
                assert 1 <= len(result["mechanisms"]) <= 3 and len(result["lenses"]) == 2
                assert (result["brand"] is None) == (brand is None)
                assert len(ids(result)) == len(set(ids(result)))
    assert count == (len(prism.BRANDS) + 1) * 2 * 5 * 6 * 6 * 4 * 4 * 4
    times.sort()
    assert times[int(len(times) * .99)] < .005
    if with_recent:
        assert 0 < noted < count
    else:
        assert noted == 0
    for hinted, (size, surface, axes, brand) in maxima.items():
        args = ["lookup", "--surface", surface, "--axes", ",".join(f"{a}={v}" for a, v in axes.items())]
        if brand:
            args.extend(["--brand", brand])
        payload = cli_raw(*args).stdout
        assert len(payload) == size and payload.endswith(b"\n") and ("avoid_recent" in json.loads(payload)) == hinted
    print(f"recent={with_recent} axes_combos={count} max_wire_bytes={max(sizes)} hints={noted} "
          f"max_with_hint={maxima[True][0] if noted else None} p99_ms={times[int(len(times) * .99)] * 1000:.3f}")


def test_axes_cli_matches_in_process_and_newline_framing():
    out = cli_raw("lookup", "--surface", "ppt", "--axes", "audience=exec,task=decide,medium=projector",
                  "--brand", "keynote-signal").stdout
    assert out.endswith(b"\n") and len(out) < 2048
    expected = prism.lookup_axes("ppt", {"audience": "exec", "task": "decide", "medium": "projector"}, brand="keynote-signal")
    assert json.loads(out) == expected


def test_catalog_lint():
    rows = prism.causal()
    mechanisms = {m["id"] for m in rows["mechanisms"]}
    all_ids = [x["id"] for kind in ("mechanisms", "conflicts", "diagnostics") for x in rows[kind]]
    assert len(all_ids) == len(set(all_ids))
    assert len(mechanisms) >= 18 and len(rows["conflicts"]) >= 6 and len(rows["diagnostics"]) >= 12
    for m in rows["mechanisms"]:
        assert all(m[k].strip() for k in ("why", "move", "not_when", "tension")) and m["src"] and m["fires_when"]
        projection = {k: m[k] for k in ("id", "why", "move", "not_when")}
        assert len(prism.compact(projection).encode()) <= 310, m["id"]
    for rule in rows["conflicts"]:
        assert all(x in mechanisms or x.startswith("hard:") for x in rule["between"])
        assert all(c["winner"] in (*rule["between"], "both") for c in rule["cases"])
        assert set(rule["decide_by"]) <= set(prism.AXES)
    signal_keys = {"ui_accent_share", "chromatic_hue_count", "default_violet_share", "ground_luminance", "pure_black_share",
                   "font_scale_ratio", "boxed_per_view", "shadow_count", "gradient_count", "legend_charts",
                   "layout_repeat_run", "words_per_view", "topic_title_share", "emoji_heading_count", "primary_anchor_count"}
    for d in rows["diagnostics"]:
        assert d["mechanism"] in mechanisms and d["metric"] in signal_keys and d["op"] in prism.OPS
        assert d["severity"] in ("major", "minor") and d["confidence"] in ("measured", "heuristic")
        assert d["harm"].format(value=0.5) and d["fix"].strip()
        assert d["confidence"] == "measured" or d["severity"] == "minor"  # heuristics never block convergence
    for key in ("deck-lenses", "html-lenses"):
        for card in prism.cards(key):
            assert card["mechanisms"] and set(card["mechanisms"]) <= mechanisms, card["id"]


def test_causal_files_carry_no_palette():
    for path in (SCRIPT.parents[1] / "principles").glob("causal-*.jsonl"):
        assert not HEX.search(path.read_text()), path.name


@pytest.mark.parametrize(("axes", "present", "absent", "rule", "winner"), [
    ("task=scan,session=daily", "luminance-ladder", "focal-isolation", "R1", "luminance-ladder"),
    ("task=decide,session=glance", "focal-isolation", "luminance-ladder", "R1", "focal-isolation"),
    ("medium=live,session=daily,tone=precise", "instrument-ground", None, "R2", "instrument-ground"),
    ("medium=projector,session=daily,tone=precise,audience=operator", None, "instrument-ground", None, None),
    ("medium=print,tone=precise,density=dense,task=scan", "hairline-structure", "tonal-elevation", None, None),
    ("medium=print,task=decide", "precomputed-scenarios", "live-proof", "R4", "precomputed-scenarios"),
    ("medium=live,task=learn", "live-proof", "precomputed-scenarios", "R4", "live-proof"),
])
def test_conflict_resolution(axes, present, absent, rule, winner):
    parsed = prism.parse_axes(axes)
    kept, resolved = prism.resolve_conflicts(parsed, prism.rank_mechanisms(parsed))
    kept = {m["id"] for m in kept}
    if present:
        assert present in kept
    if absent:
        assert absent not in kept
    if rule:
        assert {"rule": rule, "winner": winner} in [{k: r[k] for k in ("rule", "winner")} for r in resolved]


def test_undecidable_conflict_asks_instead_of_guessing():
    _, resolved = prism.resolve_conflicts({"task": "decide"}, prism.rank_mechanisms({"task": "decide"}))
    assert {"rule": "R4", "winner": None, "ask": "medium"} in resolved


def test_hard_boundary_rule_keeps_mechanism():
    kept, resolved = prism.resolve_conflicts({"density": "dense"}, prism.rank_mechanisms({"density": "dense"}))
    assert "progressive-disclosure" in {m["id"] for m in kept}
    assert any(r["rule"] == "R5" and r["winner"] == "hard:fact_coverage" for r in resolved)


def test_dark_brand_on_print_gets_explicit_override():
    result = prism.lookup_axes("html", {"medium": "print", "task": "decide"}, brand="obsidian-precision")
    assert "light ground" in result["brand"]["override"]
    assert "override" not in prism.lookup_axes("html", {"medium": "print"}, brand="editorial-research")["brand"]


def test_unknown_axis_or_value_exits_2_with_valid_list():
    bad_value = cli_raw("lookup", "--surface", "html", "--axes", "task=meh", expected=2).stderr.decode()
    assert "decide|scan|explore|learn|persuade" in bad_value
    bad_axis = cli_raw("lookup", "--surface", "html", "--axes", "mood=happy", expected=2).stderr.decode()
    assert "audience" in bad_axis and "tone" in bad_axis
    cli_raw("lookup", "--axes", "task=decide", expected=2)  # --surface still required outside --explain


def test_axes_and_explain_without_optional_dependencies():
    for args in (["lookup", "--surface", "ppt", "--axes", "task=decide,medium=print"], ["lookup", "--explain", "R2"]):
        result = subprocess.run([sys.executable, "-S", str(SCRIPT), *args], capture_output=True, text=True, timeout=5, check=True)
        assert json.loads(result.stdout)


def test_fit_drops_whole_items_and_never_truncates():
    long_text = "A complete sentence that must never be cut in half. " * 16
    result = {"mechanisms": [{"id": f"m{i}", "why": long_text} for i in range(3)], "lenses": [{"id": "l0", "w": long_text}]}
    fitted = prism.fit(json.loads(json.dumps(result)), [prism.pop_at("mechanisms", 2), prism.pop_at("mechanisms", 1)])
    assert wire(fitted) <= 2048 and fitted["omitted"] == ["m2", "m1"]
    assert all(m["why"] == long_text for m in fitted["mechanisms"]) and fitted["lenses"][0]["w"] == long_text
    with pytest.raises(ValueError):
        prism.fit({"x": long_text * 10}, [prism.pop_at("mechanisms", 0)])


def test_explain_every_record_is_complete_and_small():
    rows = prism.causal()
    for rule_id in [*rows["index"], *(f"brand:{b}" for b in prism.BRANDS)]:
        record = prism.explain(rule_id)
        assert wire(record) < 2048, rule_id
        assert record["kind"] in ("mechanism", "conflict", "diagnostic", "brand")
        assert not any(k.startswith("_") for k in record)
    focal = prism.explain("focal-isolation")
    assert focal["why"] and focal["not_when"] and focal["fires_when"]
    assert "R1" in focal["conflicts"] and "D-accent-dilution" in focal["diagnostics"]
    assert "ppt-focal-metric-trend" in focal["lenses"]
    assert prism.explain("R4")["cases"][0] == {"when": "medium=live", "winner": "live-proof", "note": "print swaps controls for presets"}
    assert "valid:" in cli_raw("lookup", "--explain", "no-such-rule", expected=2).stderr.decode()


@pytest.mark.parametrize("case", CASES)
def test_diagnose_before_vs_after_examples(case, tmp_path):
    ext, brand, axes = CASES[case]
    reports = {}
    for stem, code in (("before", 1), ("after-prism", 0)):
        out = cli_raw("diagnose", EXAMPLES / case / f"{stem}.{ext}", "--axes", axes, "--facts", EXAMPLES / case / "facts.json",
                      "--brand", brand, expected=code).stdout
        report = reports[stem] = json.loads(out)
        assert report["omitted"] == []  # The byte budget applies to lookup; diagnose returns every finding.
        assert report["axes"] == prism.parse_axes(axes)
        for finding in report["findings"]:
            assert set(finding) == FINDING_KEYS
            assert finding["tier"] == {"B": "boundary", "R": "reflex", "D": "diagnostic"}[finding["id"][0]]
            assert finding["waivable"] is (finding["severity"] != "boundary")
            assert finding["measured"] and finding["why_it_hurts_scenario"] and finding["causal_fix"]
        severities = [f["severity"] for f in report["findings"]]
        assert severities == sorted(severities, key=["boundary", "major", "minor"].index)
    before, after = reports["before"], reports["after-prism"]
    assert not before["all_passed"] and before["findings"][0]["severity"] == "boundary"
    assert after["all_passed"] and all(f["severity"] != "boundary" for f in after["findings"])
    score = lambda r: sum(SEVERITY_WEIGHT[f["severity"]] for f in r["findings"]) + len(r["omitted"])
    assert score(after) < score(before)


def bordered_cards_html(path, cards=9, accent_share=None):
    accent = (f'<div style="position:absolute;top:0;left:0;width:1440px;height:{round(900 * accent_share)}px;'
              f'background:#FFE600"></div>') if accent_share else ""
    boxes = "".join(f'<div style="border:1px solid #D9DADC;padding:8px;margin:4px;width:400px;color:#171717">Card {i}</div>'
                    for i in range(cards))
    path.write_text(f'<!doctype html><body style="margin:0;background:#FFFFFF">{accent}'
                    f'<main style="position:relative;top:{round(900 * (accent_share or 0))}px">{boxes}</main></body>')
    return path


def test_diagnose_is_scenario_sensitive(tmp_path):
    path = bordered_cards_html(tmp_path / "cards.html")
    persuade = prism.diagnose(path, prism.parse_axes("audience=exec,task=persuade"))
    scan = prism.diagnose(path, prism.parse_axes("audience=operator,task=scan,medium=live,density=dense"))
    assert "D-carditis" in {f["id"] for f in persuade["findings"]}
    assert "D-carditis" not in {f["id"] for f in scan["findings"]}
    assert persuade["all_passed"] == scan["all_passed"] == prism.verify(path)["all_passed"]


def test_diagnose_accent_dilution_and_waiver(tmp_path):
    path = bordered_cards_html(tmp_path / "yellow.html", cards=1, accent_share=.25)
    report = prism.diagnose(path, prism.parse_axes("task=decide,density=sparse"))
    finding = next(f for f in report["findings"] if f["id"] == "D-accent-dilution")
    assert finding["measured"].startswith("ui_accent_share=0.2") and "task=decide" in finding["why_it_hurts_scenario"]
    waived = prism.diagnose(path, prism.parse_axes("task=decide,density=sparse"), waive=["D-accent-dilution:brand launch"])
    assert "D-accent-dilution" not in {f["id"] for f in waived["findings"]}
    assert waived["waived"] == [{"id": "D-accent-dilution", "reason": "brand launch"}]
    assert "hard boundary" in cli_raw("diagnose", path, "--axes", "task=decide", "--waive", "B-contrast:taste",
                                      expected=2).stderr.decode()


def test_diagnose_boundary_first_and_exit_code(tmp_path):
    path = tmp_path / "low.html"
    path.write_text('<body style="background:#FFFFFF"><p style="color:#BBBBBB">Price 12%</p></body>')
    report = json.loads(cli_raw("diagnose", path, "--axes", "medium=projector", expected=1).stdout)
    assert report["findings"][0]["id"] == "B-contrast" and "projector" in report["findings"][0]["why_it_hurts_scenario"]


# ---------------------------------------------------------------- privacy & third-party palette guard
# Private terms are stored as SHA-256 prefixes so the guard itself never publishes them.
PRIVATE_TOKEN_HASHES = {"77646f5a4f316663", "fdd0bda7ded4cc43", "28239e9be103b4c0", "11488771e1e314ec", "0dc9d88b4cc22f51"}
# Well-known brand colors of the schools Prism learns from; causal knowledge must never import them.
THIRD_PARTY_BRAND_HEX = {"#D97757", "#CC785C", "#5E6AD2", "#635BFF", "#0A2540", "#6750A4", "#0071E3", "#FFF1E5",
                         "#990F3D", "#051C2C", "#0070F3"}
TEXT_SUFFIXES = {".py", ".js", ".md", ".json", ".jsonl", ".yaml", ".yml", ".html", ".toml", ".sh", ".txt", ".css", ".xml", ".rels"}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
HOME_PATH = re.compile(r"/(?:Users|home)/[^/\s\"']+")


def repo_texts():
    """Every shipped text, including parts inside OOXML packages (walked via infolist, recursing into embeddings)."""
    def walk_zip(label, data):
        with ZipFile(BytesIO(data)) as package:
            for info in package.infolist():
                if info.is_dir():
                    continue
                inner = package.read(info)
                name = f"{label}!{info.filename}"
                if info.filename.endswith((".xlsx", ".docx", ".pptx")):
                    yield from walk_zip(name, inner)
                elif Path(info.filename).suffix in TEXT_SUFFIXES:
                    yield name, inner.decode("utf-8", "replace")
    for path in sorted(REPO.rglob("*")):
        parts = set(path.relative_to(REPO).parts)
        if not path.is_file() or parts & {".git", "__pycache__", ".pytest_cache", ".venv"}:
            continue
        if path.suffix == ".pptx":
            yield from walk_zip(str(path.relative_to(REPO)), path.read_bytes())
        elif path.suffix in TEXT_SUFFIXES or path.name in ("LICENSE", ".gitignore"):
            yield str(path.relative_to(REPO)), path.read_text(encoding="utf-8")


def test_privacy_guard_no_private_terms_emails_or_home_paths():
    leaks = []
    for name, text in repo_texts():
        for token in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.casefold()):
            if hashlib.sha256(token.encode()).hexdigest()[:16] in PRIVATE_TOKEN_HASHES:
                leaks.append((name, "private-term"))
        leaks += [(name, m) for m in EMAIL.findall(text) if not m.startswith("noreply@")]
        leaks += [(name, m) for m in HOME_PATH.findall(text)]
    assert not leaks, leaks[:10]


def test_no_third_party_brand_palette_in_skill_or_outputs():
    for path in SCRIPT.parents[1].rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and "__pycache__" not in path.parts:
            assert not {h.upper() for h in HEX.findall(path.read_text())} & THIRD_PARTY_BRAND_HEX, path.name
    own = {h.upper() for b in prism.BRANDS for h in HEX.findall(prism.BRANDS[b])}
    for surface, brand in product(("ppt", "html"), (None, *prism.BRANDS)):
        result = prism.lookup_axes(surface, {"task": "decide", "medium": "print", "tone": "precise"}, brand=brand)
        assert {h.upper() for h in HEX.findall(prism.compact(result))} <= own
        if brand is None:
            assert not HEX.search(prism.compact(result))


# ---------------------------------------------------------------- v3 material, reader and medium
def write_brief(tmp_path, *, axes=None, evidence=None, facts=()):
    path = tmp_path / "brief.json"
    path.write_text(json.dumps({
        "reader": {"action": "Select a period", "success": "Cite the change and its basis",
                   "decision_basis": "The two dated ledger entries"},
        "axes": axes or {}, "evidence": evidence or {}, "facts": list(facts),
        "unknowns": ["Eligibility of pending entries"],
    }))
    return path


def test_brief_requires_positive_evidence_for_every_lens_precondition(tmp_path):
    def lookup(evidence, *args):
        brief = write_brief(tmp_path, axes={"task": "decide"}, evidence=evidence)
        raw = cli_raw("lookup", "--surface", "ppt", "--intent", "waterfall bridge attribution",
                      "--brief", brief, "--axes", "medium=print", *args).stdout
        report = json.loads(raw)
        assert report["axes"] == {"task": "decide", "medium": "print"}
        assert len(raw) < 2048
        return ids(report, "lenses")
    baseline = {"has_start_end_baseline": "Ledger, rows 1 and 8"}
    assert lookup({}) == lookup(baseline) == []
    assert lookup({**baseline, "has_additive_drivers": False}, "--flags", "has_additive_drivers") == []
    complete = {**baseline, "has_additive_drivers": "Reconciliation, rows 2 through 7"}
    assert lookup(complete) == ["ppt-bridge-attribution"]
    assert lookup([{"feature": key, "source": value} for key, value in complete.items()]) == ["ppt-bridge-attribution"]
    assert lookup(complete, "--flags", "no_drivers") == []


def test_brief_validates_reader_and_axes_before_use(tmp_path):
    path = write_brief(tmp_path)
    data = json.loads(path.read_text())
    data["reader"]["action"] = " "
    path.write_text(json.dumps(data))
    assert "reader.action" in cli_raw("lookup", "--surface", "html", "--brief", path, expected=2).stderr.decode()
    path = write_brief(tmp_path, axes={"medium": "unknown"})
    assert "medium" in cli_raw("diagnose", tmp_path / "absent.html", "--brief", path, expected=2).stderr.decode()


def test_injected_winners_and_both_survive_final_lookup():
    for axes, rule, contenders in [
        ("task=learn,medium=projector", "R4", ["precomputed-scenarios"]),
        ("task=persuade,medium=live", "R4", ["live-proof"]),
        ("task=decide,session=daily,density=dense,medium=live,tone=precise", "R1",
         ["focal-isolation", "luminance-ladder"]),
        ("medium=live,tone=precise", "R3", ["tonal-elevation", "hairline-structure"]),
    ]:
        parsed = prism.parse_axes(axes)
        kept, _ = prism.resolve_conflicts(parsed, prism.rank_mechanisms(parsed))
        assert set(contenders) <= {m["id"] for m in kept}
        out = cli_raw("lookup", "--surface", "ppt", "--axes", axes, "--brand", "obsidian-precision").stdout
        result = json.loads(out)
        assert len(out) < 2048 and len(result["mechanisms"]) <= 3
        ruling = next(r for r in result["resolved"] if r["rule"] == rule)
        if len(contenders) == 1:
            assert ruling["winner"] == contenders[0]
            assert not (set(prism.explain(rule)["between"]) - set(contenders)) & set(ids(result))
        else:
            assert ruling["winner"] == "both" and set(ruling["ids"]) == set(contenders)
        for mid in contenders:
            assert cli("lookup", "--explain", mid)["kind"] == "mechanism"
    result = cli("lookup", "--surface", "html", "--axes", "task=decide")
    assert {"rule": "R4", "winner": None, "ask": "medium"} in result["resolved"]


def test_negative_indices_and_strict_wire_boundary():
    for items, index in [([], -1), (["keep"], -2), (["keep"], 1)]:
        data = {"items": items.copy()}
        assert prism.pop_at("items", index)(data) is None and data["items"] == items
    data = {"items": ["界" * 670, "x"]}
    limit = 2048 - len((prism.compact(data) + "\n").encode())
    data["items"][1] += "x" * limit
    assert wire(data) == 2048
    assert wire(prism.fit(data, [prism.pop_at("items", -1, label=None)])) < 2048


def test_print_media_before_navigation_and_single_scan(tmp_path, monkeypatch):
    path = tmp_path / "dual.html"
    path.write_text("""<!doctype html><style>
      .paper {display:none}
      @media print { .screen {display:none} .paper {display:block;color:#bbb;width:1800px} }
      </style><p class="screen">Screen caption</p><p class="paper">Printed schedule</p>
      <p id="initial"></p><button>Inert</button>
      <script>document.getElementById('initial').textContent =
          matchMedia('print').matches ? 'Started on paper' : 'Started live';</script>""")
    facts = [{"id": "screen", "value": "Screen caption"}, {"id": "paper", "value": "Printed schedule"},
             {"id": "initial", "value": "Started on paper"}]
    brief = write_brief(tmp_path, axes={"medium": "print"}, facts=facts)
    report = cli("diagnose", path, "--brief", brief, expected=1)
    findings = {f["id"]: f for f in report["findings"]}
    assert {"B-facts", "B-contrast", "B-geometry"} <= findings.keys() and "B-liveness" not in findings
    assert "screen" in findings["B-facts"]["measured"] and "paper" not in findings["B-facts"]["measured"]
    assert "initial" not in findings["B-facts"]["measured"]
    checks = report["boundary_checks"]
    assert checks["editability_or_liveness"]["applicable"] is False
    assert checks["fact_coverage"]["missing"] == ["screen"]
    assert checks["contrast_floor"]["issues"][0]["text"] == "Printed schedule"
    assert checks["geometry_integrity"]["scrollWidth"] >= 1800

    from playwright.sync_api import BrowserType
    launches = []
    launch = BrowserType.launch
    def count_launch(self, *args, **kwargs):
        browser = launch(self, *args, **kwargs)
        launches.append(browser)
        return browser
    monkeypatch.setattr(BrowserType, "launch", count_launch)
    def no_clicks(page):
        pytest.fail("static media must not exercise controls")
    monkeypatch.setattr(prism, "test_controls", no_clicks)
    assert prism.diagnose(path, {"medium": "static"})["all_passed"]
    if getattr(launches[0], "_prism_single_process", False):
        assert 1 <= len(launches) <= len(prism.SCREEN_VIEWPORTS)
    else:
        assert len(launches) == 1
    check = cli("verify", path, "--medium", "print", expected=1)["boundary_checks"]["editability_or_liveness"]
    assert check["applicable"] is False
    assert "B-liveness" in ids(cli("diagnose", path, "--axes", "medium=live", expected=1), "findings")


def test_visible_and_notes_are_distinct_fact_sources(tmp_path):
    path = tmp_path / "scope.pptx"
    deck, _ = save_text_deck(path, "Visible total 32")
    deck.slides[0].notes_slide.notes_text_frame.text = "Reference 71"
    deck.save(path)
    records = [
        {"id": "on-slide", "value": "Visible total 32"},
        {"id": "notes-only", "value": "71"},
        {"id": "source", "scope": "notes", "must_include": ["Reference", {"regex": r"\b71\b"}]},
        {"id": "not-in-notes", "scope": "notes", "value": "Visible total 32"},
        {"id": "split", "scope": "visible", "must_include": ["Visible", "Reference"]},
    ]
    path_facts = tmp_path / "facts.json"
    path_facts.write_text(json.dumps(records))
    coverage = cli("verify", path, "--facts", path_facts, expected=1)["boundary_checks"]["fact_coverage"]
    assert coverage["missing"] == ["notes-only", "not-in-notes", "split"]
    assert coverage["coverage"] == pytest.approx(2 / 5)
    path_facts.write_text(json.dumps([records[0]]))
    brief = write_brief(tmp_path, facts=[records[1]])
    result = cli("diagnose", path, "--brief", brief, "--facts", path_facts, expected=1)
    assert "notes-only" in result["findings"][0]["measured"]
    # Unscoped facts require visible evidence even when every record omits scope.
    path_facts.write_text(json.dumps([records[1]]))
    assert cli("verify", path, "--facts", path_facts, expected=1)["boundary_checks"]["fact_coverage"]["missing"] == ["notes-only"]
    extracted = cli("extract-ir", path)["fact_tuples"]
    assert next(f for f in extracted if f["text"] == "Reference 71")["scope"] == "notes"


def test_extracted_visible_fact_cannot_migrate_to_notes(tmp_path):
    path = tmp_path / "visible.pptx"
    deck, shape = save_text_deck(path, "Margin 45%")
    facts = tmp_path / "ir.json"
    cli("extract-ir", path, "--out", facts)
    assert cli("verify", path, "--facts", facts)["all_passed"]
    shape.text = "Margin"
    deck.slides[0].notes_slide.notes_text_frame.text = "Margin 45%"
    deck.save(path)
    check = cli("verify", path, "--facts", facts, expected=1)["boundary_checks"]["fact_coverage"]
    assert check["missing"] == ["s1-f1"]


def test_visible_ppt_fact_excludes_hidden_slide_and_unlabelled_chart_cache(tmp_path):
    path = tmp_path / "chart.pptx"
    deck, _ = save_text_deck(path, "Read the plotted value")
    series = CategoryChartData()
    series.categories = ["Baseline"]
    series.add_series("Series", (7123,))
    chart = deck.slides[0].shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                            Inches(5), Inches(3), series).chart
    hidden = deck.slides.add_slide(deck.slide_layouts[5])
    hidden.shapes.title.text = "Appendix only"
    hidden._element.set("show", "0")
    brief = write_brief(tmp_path, facts=[{"id": "chart", "value": "7123"}, {"id": "hidden", "value": "Appendix only"}])
    for labelled, missing in [(False, ["chart", "hidden"]), (True, ["hidden"])]:
        chart.plots[0].has_data_labels = labelled
        if labelled:
            chart.plots[0].data_labels.show_value = True
        deck.save(path)
        check = cli("diagnose", path, "--brief", brief, expected=1)["boundary_checks"]["fact_coverage"]
        assert check["missing"] == missing


def test_table_grid_counts_once_and_standalone_cards_still_count(tmp_path):
    path = tmp_path / "grid.html"
    rows = "".join(f"<tr><th>Row {i}</th><td>Open</td></tr>" for i in range(20))
    path.write_text(f"<style>table,tr,th,td{{border:1px solid}}</style><table>{rows}</table>")
    assert prism.html(path, "verify")["boxed_count"] == 1
    assert "D-carditis" not in ids(prism.diagnose(path, {"task": "decide"}), "findings")
    assert "D-carditis" in ids(prism.diagnose(bordered_cards_html(path), {"task": "decide"}), "findings")


@pytest.mark.parametrize(("markup", "anchor"), [
    ('<h1 style="font:18px sans-serif;color:navy">A decision</h1>', True),
    ('<div class="metric" style="font-size:52px">42%</div>', True),
    ('<svg aria-label="Trend"><rect x="8" y="12" width="84" height="28" fill="teal"/></svg>', True),
    ('<h1 style="font:16px sans-serif">Summary</h1>', False),
    ('<h1 style="color:#eee">Indistinct</h1>', False),
    ('<h1 style="position:absolute;top:1200px">Below the fold</h1>', False),
    ('<svg aria-hidden="true"><rect width="90" height="90" fill="navy"/></svg>', False),
    ('<svg width="150" height="75"><rect width="150" height="75" fill="navy"/>'
     '<rect x="12" y="12" width="80" height="18" fill="navy"/></svg>', False),
])
def test_primary_foreground_anchor_is_independent_of_ui_area(tmp_path, markup, anchor):
    path = tmp_path / "anchor.html"
    path.write_text(f'<body style="background:white">{markup}<p>Body text.</p></body>')
    report = prism.diagnose(path, {"task": "decide", "session": "glance"})
    hits = [f for f in report["findings"] if f["id"] == "D-no-anchor"]
    assert bool(hits) is not anchor
    if hits:
        assert hits[0]["confidence"] == "heuristic"
    assert prism.verify(path)["aesthetic_telemetry"]["ui_accent_share"] == 0


def test_action_title_only_when_the_material_supports_a_number(tmp_path):
    path = tmp_path / "claims.html"
    for proof, numeric in [("Both parties must consent.", False), ("Plate 2, edition 2026.", False),
                           ("Approval reached 76% of replies.", True)]:
        path.write_text(f"<h1>Agreement requires consent</h1><p>{proof}</p>")
        report = prism.diagnose(path, {"audience": "exec", "task": "decide"})
        assert ("D-topic-titles" in ids(report, "findings")) is numeric


@pytest.mark.parametrize("hard_failure", [False, True])
def test_long_waiver_keeps_full_reason_and_all_unwaived_findings(tmp_path, hard_failure):
    path = bordered_cards_html(tmp_path / "waiver.html", cards=8, accent_share=.25)
    if hard_failure:
        with path.open("a") as out:
            out.write('<p style="color:#eee">Unreadable</p>')
    args = ["diagnose", path, "--axes", "task=decide"]
    original = cli(*args, expected=int(hard_failure))
    reason = "保留用于区分已批准的事项。 " * 400
    assert len(reason.encode()) > 4096
    waived = cli(*args, "--waive", "D-accent-dilution:" + reason, expected=int(hard_failure))
    assert waived["waived"] == [{"id": "D-accent-dilution", "reason": reason}]
    assert waived["findings"] == [f for f in original["findings"] if f["id"] != "D-accent-dilution"]
    assert "D-carditis" in ids(waived, "findings")
    assert ("B-contrast" in ids(waived, "findings")) is hard_failure
    assert waived["omitted"] == []


def test_only_finding_waived_with_long_reason(tmp_path):
    path = bordered_cards_html(tmp_path / "accent.html", cards=1, accent_share=.25)
    reason = "The reader needs this distinction. " * 180
    report = cli("diagnose", path, "--axes", "task=decide", "--waive", f"D-accent-dilution:{reason}")
    assert report["findings"] == [] and report["waived"] == [{"id": "D-accent-dilution", "reason": reason}]


def test_every_winning_id_is_retrievable_past_the_three_expansions():
    axes = "audience=operator,task=persuade,medium=live,density=dense,session=daily,tone=precise"
    out = cli_raw("lookup", "--surface", "ppt", "--axes", axes, "--brand", "keynote-signal").stdout
    report = json.loads(out)
    assert len(out) < 2048
    assert {r["rule"] for r in report["resolved"]} == {f"R{i}" for i in range(1, 7)}
    winners = {mid for r in report["resolved"] for mid in r.get("ids", [r["winner"]])}
    assert {"focal-isolation", "luminance-ladder", "instrument-ground", "live-proof", "tonal-elevation",
            "hairline-structure", "pacing-rhythm", "hard:fact_coverage"} == winners
    assert len(winners - set(ids(report))) >= 5
    for mid in winners:
        assert cli("lookup", "--explain", mid)["id"] == mid


# v3.1 · motion, platform fonts, offline review and asset provenance
CJK_STACK = '"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif'


def test_motion_is_guarded_per_rule_and_pseudo_element(tmp_path):
    page = tmp_path / "motion.html"
    css = """@keyframes reveal {from {opacity:.5} to {opacity:1}}
    @media (prefers-reduced-motion: no-preference) {
      @supports (display:grid) {h1 {animation:reveal .5s}}
    }
    @media print {* {animation:none!important}}
    """
    page.write_text(f"<style>{css}</style><h1>News</h1>")
    assert "D-motion" not in ids(cli("diagnose", page), "findings")
    page.write_text(page.read_text() + '<style>p:hover::after{animation:reveal 1s}</style><p>Story</p>')
    finding = next(f for f in cli("diagnose", page)["findings"] if f["id"] == "D-motion")
    assert finding["severity"] == "major" and "p:hover::after" in finding["measured"]


def test_cjk_safety_checks_each_effective_voice_including_svg(tmp_path):
    page = tmp_path / "voices.html"
    page.write_text(f"""<html lang="zh"><style>body{{font-family:{CJK_STACK}}}
        h1{{font-family:"Songti SC",SimSun,"Noto Serif CJK SC",serif}}
        .date{{font-family:Menlo,"PingFang SC","Microsoft YaHei",monospace}}</style>
        <h1>机柜去向</h1><p>问询记录</p><svg><text class="date" x="5" y="35">12.01</text></svg>""")
    finding = next(f for f in cli("diagnose", page)["findings"] if f["id"] == "D-cjk-fonts")
    assert "Linux" in finding["measured"] and "12.01" in finding["measured"]
    page.write_text(page.read_text().replace('YaHei",monospace', 'YaHei","Noto Sans Mono CJK SC",monospace'))
    assert "D-cjk-fonts" not in ids(cli("diagnose", page), "findings")


def test_ppt_diagnosis_requires_latin_and_ea_on_the_same_run(tmp_path):
    path = tmp_path / "voices.pptx"
    deck, shape = save_text_deck(path, "码 42")
    run = shape.text_frame.paragraphs[0].runs[0]
    ea = OxmlElement("a:ea")
    ea.set("typeface", "Microsoft YaHei")
    run._r.get_or_add_rPr().append(ea)
    deck.save(path)
    finding = next(f for f in cli("diagnose", path)["findings"] if f["id"] == "D-cjk-fonts")
    assert "Latin" in finding["measured"]
    run.font.name = "Aptos"
    deck.save(path)
    assert "D-cjk-fonts" not in ids(cli("diagnose", path), "findings")


def review_scores(path, reviewer="blind", score=8, round_number=1):
    schema = json.loads((path.parent / "scores.schema.json").read_text())
    dimensions = {}
    for n, key in enumerate(schema["properties"]["dimensions"]["required"]):
        evidence = {"page": 1, "cell": ["H6", "F4", "D3", "B2", "A1"][n],
                    "observation": "The pale label sits against the rule.", "action": "Move the label below the rule."}
        dimensions[key] = {"score": score, "evidence": [evidence]}
    doc = {"sheet_id": schema["properties"]["sheet_id"]["const"], "round": round_number,
           "binding_id": schema["properties"]["binding_id"]["const"],
           "final_independent_pass": reviewer == "blind" and score >= 9,
           "reviewer": reviewer, "dimensions": dimensions, "disposition": "ship" if score >= 9 else "fix",
           "preserve": ["Keep the shared alignment of the rule and heading."], "brand_swap_passed": True}
    path.write_text(json.dumps(doc))
    return doc


def test_inspect_two_viewports_and_rework_round_limit(tmp_path):
    (tmp_path / "delivery").mkdir()
    page, output = tmp_path / "delivery/news.html", tmp_path / "review"
    page.write_text('<style>body{margin:0}section{height:900px}section+section{background:navy;color:white}</style><section>First</section><section>Second</section>')
    report = cli("inspect", page, "--out-dir", output)
    assert report["pages"] == 2 and {p.name for p in output.iterdir()} == {
        "contact_sheet.png", "review_prompt.md", "inspect_prompt.md", "scores.schema.json",
        "page-001.png", "page-002.png"}
    with Image.open(output / "contact_sheet.png") as sheet:
        assert sheet.width > 1400 and sheet.height > 470
        assert sheet.getpixel((sheet.width*3//4, sheet.height//2))[2] > 90
    scores = output / "scores.json"
    review_scores(scores)
    review = cli("inspect", "--scores", scores)
    assert review["total"] == 40 and review["next_round"] == 2 and not review["final_independent_pass"]
    assert [e["cell"] for e in review["rework_checklist"]] == ["A1", "B2", "D3", "F4", "H6"]
    assert cli("inspect", "--scores", scores) == review
    page.write_text(page.read_text().replace("Second", "Revised evidence"))
    cli("inspect", page, "--out-dir", output)
    doc = review_scores(scores, round_number=2)
    result = cli("inspect", "--scores", scores)
    assert result["status"] == "needs_human_review" and result["next_round"] is None and len(result["rework_checklist"]) == 5
    scores.write_text(json.dumps({**doc, "round": 3}))
    cli_raw("inspect", "--scores", scores, expected=2)


def test_inspect_evidence_scope_and_reviewer_identity(tmp_path):
    (tmp_path / "delivery").mkdir()
    page = tmp_path / "delivery" / "one.html"
    page.write_text("<h1>One page</h1>")
    cli("inspect", page, "--out-dir", tmp_path)
    path = tmp_path / "scores.json"
    doc = review_scores(path, "self", 9)
    result = cli("inspect", "--scores", path)
    assert result["total"] == 45 and not result["final_independent_pass"]
    path.write_text(json.dumps({**doc, "final_independent_pass": True}))
    cli_raw("inspect", "--scores", path, expected=2)
    for update in ({"cell": "I7"}, {"page": 2}, {"observation": "   "}):
        invalid = json.loads(json.dumps(doc))
        invalid["dimensions"]["hook"]["evidence"][0].update(update)
        path.write_text(json.dumps(invalid))
        cli_raw("inspect", "--scores", path, expected=2)
    path.write_text(json.dumps({k: v for k, v in doc.items() if k != "reviewer"}))
    cli_raw("inspect", "--scores", path, expected=2)
    doc = review_scores(path, "blind", 9)
    assert cli("inspect", "--scores", path)["final_independent_pass"]


def test_inspect_renders_real_pptx_slides(tmp_path):
    path = tmp_path / "deck.pptx"
    deck, _ = save_text_deck(path)
    second = deck.slides.add_slide(deck.slide_layouts[6])
    second.background.fill.solid()
    second.background.fill.fore_color.rgb = RGBColor(12, 72, 110)
    deck.save(path)
    out = tmp_path / "review"
    inspection = cli("inspect", path, "--out-dir", out)
    assert inspection["pages"] == 2 and len(inspection["page_facts"]) == 2
    assert inspection["page_facts"][1]["blank_ratio"] == 1
    if inspection["page_facts"][0]["word_count"] is not None:
        assert [p["word_count"] for p in inspection["page_facts"]] == [2, 0]
    with Image.open(out / "contact_sheet.png") as sheet:
        assert sheet.getpixel((sheet.width*3//4, sheet.height//2)) == (12, 72, 110)


def asset_manifest(path, **changes):
    asset = {"id": "portrait", "kind": "licensed", "role": "evidence", "license": "CC BY 4.0", "credit": "Studio Sample"}
    path.write_text(json.dumps({"assets": [{**asset, **changes}]}))
    return path


def test_photo_gate_uses_visible_credit_and_real_image_pixels(tmp_path):
    page = tmp_path / "asset.html"
    pic = tmp_path / "photo.png"
    Image.new("RGB", (320, 130), "white").save(pic)
    assets = asset_manifest(tmp_path / "assets.json")
    page.write_text("""<style>figure{position:relative;margin:0}img{display:block}
        strong{position:absolute;left:12px;top:15px;font:16px Arial;color:#888}</style>
        <figure><img id="portrait" src="photo.png" alt="Photo"><strong>Image label</strong>
        <figcaption>Studio Sample</figcaption></figure>""")
    report = cli("diagnose", page, "--assets", assets, expected=1)
    audit = report["boundary_checks"]["assets"]
    assert any(i["issue"] == "overlay_contrast" and 3 < i["ratio"] < 4.5 for i in audit["issues"])
    assert "B-assets" in ids(report, "findings")
    Image.new("RGB", (320, 130), "#080808").save(pic)
    page.write_text(page.read_text().replace("#888", "white"))
    assert cli("diagnose", page, "--assets", assets)["all_passed"]
    page.write_text(page.read_text().replace("<figcaption>", "<figcaption hidden>"))
    codes = {i["issue"] for i in cli("diagnose", page, "--assets", assets, expected=1)["boundary_checks"]["assets"]["issues"]}
    assert codes == {"missing_visible_credit"}


@pytest.mark.parametrize(("changes", "caption", "issue"), [
    ({"license": " "}, "Studio Sample", "missing_license"),
    ({"kind": "generated", "caption": "Concept illustration"}, "Concept illustration", "generated_evidence"),
    ({"kind": "generated", "role": "concept", "caption": "光线示意"}, "Unlabelled", "missing_visible_illustration_caption"),
    ({"kind": "generated", "role": "concept", "real_person": True, "caption": "人物示意"}, "人物示意", "generated_real_person"),
    ({"kind": "generated", "role": "concept", "caption": "Lighting illustration"}, "Lighting illustration", None),
    ({"id": "absent"}, "Studio Sample", "asset_not_found"),
])
def test_asset_routes_are_bound_to_the_artifact(tmp_path, changes, caption, issue):
    (tmp_path / "photo.png").write_bytes(swatch().getvalue())
    page = tmp_path / "asset.html"
    page.write_text(f'<figure><img id="portrait" src="photo.png"><figcaption>{caption}</figcaption></figure>')
    result = cli("diagnose", page, "--assets", asset_manifest(tmp_path / "assets.json", **changes), expected=int(bool(issue)))
    issues = {i["issue"] for i in result["boundary_checks"]["assets"]["issues"]}
    assert issue in issues if issue else not issues


def test_ppt_asset_credit_cannot_live_only_in_notes(tmp_path):
    path = tmp_path / "image.pptx"
    deck, _ = save_text_deck(path, "Sales")
    slide = deck.slides[0]
    photo = slide.shapes.add_picture(swatch(), Inches(6), Inches(1))
    photo.name = "portrait"
    slide.notes_slide.notes_text_frame.text = "Studio Sample"
    deck.save(path)
    assets = asset_manifest(tmp_path / "assets.json", slide=1)
    result = cli("diagnose", path, "--assets", assets, expected=1)
    assert [i["issue"] for i in result["boundary_checks"]["assets"]["issues"]] == ["missing_visible_credit"]
    slide.shapes.add_textbox(Inches(1), Inches(5), Inches(3), Inches(.6)).text = "Studio Sample"
    deck.save(path)
    assert cli("diagnose", path, "--assets", assets)["boundary_checks"]["assets"]["passed"]


def test_ppt_text_over_photo_uses_rendered_background(tmp_path):
    path = tmp_path / "overlay.pptx"
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    picture = BytesIO()
    Image.new("RGB", (300,100), "white").save(picture, format="PNG")
    picture.seek(0)
    slide.shapes.add_picture(picture, Inches(1), Inches(1), Inches(4), Inches(2)).name = "portrait"
    box = slide.shapes.add_textbox(Inches(1.1), Inches(1.1), Inches(3), Inches(.8))
    box.text = "Image label"
    font = box.text_frame.paragraphs[0].runs[0].font
    font.name, font.size, font.color.rgb = "Arial", Pt(14), RGBColor(136,136,136)
    slide.shapes.add_textbox(Inches(1), Inches(4), Inches(4), Inches(1)).text = "Studio Sample"
    deck.save(path)
    result = cli("diagnose", path, "--assets", asset_manifest(tmp_path / "assets.json"), expected=1)
    assert any(i["issue"] == "overlay_contrast" and 3 < i["ratio"] < 4.5
               for i in result["boundary_checks"]["assets"]["issues"])


def test_assets_skip_clipped_credit_and_report_broken_background(tmp_path):
    (tmp_path / "photo.png").write_bytes(swatch().getvalue())
    page = tmp_path / "clipped.html"
    assets = asset_manifest(tmp_path / "assets.json")
    page.write_text('<figure><div id="portrait" style="width:120px;height:60px;background:url(photo.png)"></div>'
                    '<figcaption style="clip-path:inset(50%)">Studio Sample</figcaption></figure>')
    report = cli("diagnose", page, "--assets", assets, expected=1)
    assert [i["issue"] for i in report["boundary_checks"]["assets"]["issues"]] == ["missing_visible_credit"]
    page.write_text(page.read_text().replace("photo.png", "missing.png"))
    report = cli("diagnose", page, "--assets", assets, expected=1)
    assert [i["issue"] for i in report["boundary_checks"]["assets"]["issues"]] == ["broken_asset"]


def test_inspect_does_not_silently_render_missing_styles(tmp_path):
    (tmp_path / "delivery").mkdir()
    page = tmp_path / "delivery" / "offline.html"
    page.write_text('<link rel="stylesheet" href="https://example.invalid/bundle.css"><h1>Report</h1>')
    result = cli_raw("inspect", page, "--out-dir", tmp_path / "review", expected=2)
    assert b"stylesheet" in result.stderr and not (tmp_path / "review/contact_sheet.png").exists()


def test_exact_threshold_and_reviewer_declined_signoff(tmp_path):
    (tmp_path / "delivery").mkdir()
    page = tmp_path / "delivery" / "edition.html"
    page.write_text("<h1>Edition</h1>")
    cli("inspect", page, "--out-dir", tmp_path)
    scores = tmp_path / "scores.json"
    doc = review_scores(scores, reviewer="self")
    doc["dimensions"]["hook"]["score"] = 10
    doc["disposition"] = "ship"
    scores.write_text(json.dumps(doc))
    first = cli("inspect", "--scores", scores)
    assert first["total"] == 42 and not first["rework_checklist"] and not first["final_independent_pass"]
    scores.write_text(json.dumps({**doc, "reviewer": "blind", "final_independent_pass": False}))
    assert not cli("inspect", "--scores", scores)["final_independent_pass"]


def test_oversized_custom_lens_keeps_the_legacy_cli_within_budget(monkeypatch):
    record = {"id": "custom", "when_not_to_use": "x"*2050, "creative_springboard": "Use evidence",
              "rhetorical_intent": "sample", "title": "Example"}
    monkeypatch.setattr(prism, "eligible_cards", lambda *args: [record])
    result = prism.lookup("html")
    assert result["omitted"] == ["custom"] and wire(result) < 2048


def test_real_reduced_motion_overrides_and_negated_query(tmp_path):
    path = tmp_path / "reduced.html"
    path.write_text("""<style>@keyframes slide{from{transform:translateX(5px)}to{transform:none}}
    .move{animation:slide 1s}@media (prefers-reduced-motion:reduce){.move,.other{animation-duration:0s}}
    @media not (prefers-reduced-motion:reduce){article{animation:slide 1s}}</style>
    <article><p class="move">Appears</p></article>""")
    assert "D-motion" not in ids(cli("diagnose", path), "findings")


def test_legacy_brand_text_budget_preserves_values_without_mutating_the_pack(monkeypatch):
    old = {"id":"local-editorial", "mode":"print", "palette":{"bg":"#f8f8f8","ink":"#161616","accent":"#405660",
           "on_accent":"#ffffff"}, "accent_budget":"Text and marks <= 8.5% of area.", "hard_prohibitions":["No glow"]}
    monkeypatch.setattr(prism, "brand_rules", lambda name: old)
    result = prism.lookup_axes("html", {"task":"explore"}, brand="local-editorial")
    assert result["brand"]["accent_max"] == .085 and result["brand"]["ground"] == old["palette"]["bg"]
    assert result["brand"]["ink_on_accent"] == old["palette"]["on_accent"]
    assert old["accent_budget"].startswith("Text") and "ground" not in old["palette"] and wire(result) < 2048
