"""Exercise v4 through its public CLI, local state files and real rendered pixels."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import perf_counter

from PIL import Image
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v4_test_engine", SCRIPT)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
ledger = engine.companion("prism_ledger")


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    home = tmp_path / "state"
    monkeypatch.setenv("PRISM_HOME", str(home))
    return home


def run(*args, code=0):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, timeout=35)
    assert proc.returncode == code, proc.stderr.decode() or proc.stdout.decode()
    return proc


def cli(*args):
    return json.loads(run(*args).stdout)


def diagnose(path, *args, code=0):
    return json.loads(run("diagnose", path, "--axes", "medium=static", "--viewports", "1440x900", *args, code=code).stdout)


def test_env_is_fast_read_only_and_reports_only_presence(state, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "ephemeral-probe-value")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("PRISM_RUNTIME", "WorkBuddy")
    start = perf_counter()
    out = run("env", "--json").stdout
    assert perf_counter() - start < 1
    result = json.loads(out)
    assert b"ephemeral-probe-value" not in out
    assert result["api_keys"] == {"OPENAI_API_KEY": True, "GEMINI_API_KEY": False}
    assert result["runtime"] == "WorkBuddy" and "watermark" in result["watermark_caution"]
    assert result["image_provider"] == "unset"
    assert set(result["dependencies"]) == {"playwright", "chromium", "python-pptx", "Pillow", "PyYAML", "jsonschema", "libreoffice", "pdftoppm", "node"}
    assert all(isinstance(v, bool) for v in result["dependencies"].values())
    assert cli("env") == result and not state.exists()


def test_prefs_persist_filter_and_fail_cleanly(state):
    assert cli("pref", "list") == {"settings": {}, "preferences": []} and not state.exists()
    cli("pref", "set", "image_provider", "licensed")
    cli("pref", "set", "density", "high")
    env = cli("env")
    assert env["image_provider"] == "licensed" and env["image_route"]["provider"] == "licensed"
    run("pref", "set", "image_provider", "unsupported", code=2)
    assert json.loads((state / "preferences.json").read_text()) == {"image_provider": "licensed", "density": "high"}
    cli("pref", "add", "Print the units", "--scope", "tables", "--evidence", "Show metres on the drawing.")
    cli("pref", "add", "Use wide gutters", "--scope", "print")
    entries = cli("pref", "list", "--scope", "tables")
    assert entries["preferences"] == [{"text": "Print the units", "scope": "tables", "evidence": "Show metres on the drawing."}]
    assert entries["settings"]["density"] == "high" and len(cli("pref", "list")["preferences"]) == 2
    cli("pref", "unset", "image_provider")
    assert cli("env")["image_provider"] == "unset"
    assert cli("pref", "list")["settings"] == {"density": "high"}
    (state / "preferences.json").write_text("{")
    assert run("pref", "set", "density", "low", code=2).stderr
    assert (state / "preferences.json").read_text() == "{"


def test_card_and_legacy_projections():
    cid = "html-benchmark-hunting-workbench"
    result = cli("lookup", "--explain", cid)
    original = next(c for c in engine.cards("html-lenses") if c["id"] == cid)
    assert {k: result[k] for k in original} == original and len(result["skeleton"]) >= 3
    assert result["exemplar_source"] == "Competitive Two-Entity Benchmark & Opportunity Workbench pattern"
    for catalog in ("deck-lenses", "html-lenses"):
        for card in engine.cards(catalog):
            assert engine.explain(card["id"])["id"] == card["id"]
    for extra in [(), ("--axes", "task=explore")]:
        out = run("lookup", "--surface", "html", "--intent", "competitive benchmark opportunity shortlist", *extra).stdout
        assert len(out) < 2048 and b'"skeleton"' not in out


def direction(path, background="#fafafa", ink="#191919", other=False):
    layout = (".field{inset:48px auto 70px 9%;width:12%}.bar{top:60%;left:35%;width:60%;height:15%}"
              if other else ".field{inset:12% 5% 15% 56%}.bar{top:58%;left:5%;width:39%;height:4%}")
    path.write_text(f"""<!doctype html><style>*{{box-sizing:border-box}}body{{margin:0;background:{background};color:{ink};font:18px Arial,sans-serif}}
      main{{height:900px;position:relative}}h1{{position:absolute;top:16%;left:5%;margin:0;font-size:48px}}
      p{{position:absolute;top:40%;left:5%}}.field,.bar{{position:absolute;background:{ink}}}{layout}</style>
      <main><h1>Annual volume</h1><p>Measured output</p><div class="field"></div><div class="bar"></div></main>""")
    return path


def test_rendered_pairwise_clone_reskin_and_different_layout(tmp_path, state):
    a = direction(tmp_path / "a.html")
    b = direction(tmp_path / "b.html", "#2646bf", "#f4d548")
    c = direction(tmp_path / "c.html", "#2646bf", "#f4d548", other=True)
    items = cli("compare", a, b, c)["comparisons"]
    assert [(p["a"], p["b"]) for p in items] == [(str(a), str(b)), (str(a), str(c)), (str(b), str(c))]
    assert items[0]["same_skeleton"] and not items[0]["same_palette"] and items[0]["is_reskin"]
    assert not items[0]["is_clone"]
    assert not items[1]["is_reskin"] and items[1]["layout_corr"] <= .75
    assert not items[2]["same_skeleton"]
    assert not state.exists()


def test_ledger_roundtrip_hint_and_sibling_exclusions(tmp_path, state):
    assert cli("ledger", "list") == {"entries": []} and not state.exists()
    a = direction(tmp_path / "a.html")
    twin = tmp_path / "other.html"
    twin.write_bytes(a.read_bytes())
    entry = cli("ledger", "add", a, "--project", "annual", "--mode", "read")
    assert set(entry) == {"date", "project", "path", "surface", "mode", "bg_hex", "bg_class", "display_font",
                          "body_font", "headline_serif", "accent_hexes", "palette", "layout_vec"}
    assert entry["project"] == "annual" and entry["mode"] == "read" and entry["surface"] == "html"
    assert entry["path"] == str(a) and not entry["headline_serif"]
    assert len(entry["layout_vec"]) == 640 and len(entry["palette"]) == 6
    assert sum(s["share"] for s in entry["palette"]) == pytest.approx(1)
    assert json.loads((state / "ledger.jsonl").read_text()) == entry
    assert cli("ledger", "list")["entries"] == [entry]
    match, = cli("ledger", "check", twin)["comparisons"]
    assert match["is_clone"] and match["palette_distance"] == 0 and match["layout_corr"] == pytest.approx(1)
    self_findings = diagnose(a)["findings"]
    assert "R-sibling-clone" not in {f["id"] for f in self_findings}
    cloned = next(f for f in diagnose(twin)["findings"] if f["id"] == "R-sibling-clone")
    assert cloned["tier"] == "reflex" and cloned["waivable"] and str(a) in cloned["measured"]
    query = ("lookup", "--surface", "html", "--axes", "task=scan")
    assert "avoid_recent" not in cli(*query)
    cli("ledger", "add", twin)
    assert "avoid_recent" not in cli(*query)
    cli("ledger", "add", a)
    assert [e["path"] for e in cli("ledger", "list", "--last", 2)["entries"]] == [str(a), str(twin)]
    out = run(*query).stdout
    assert out.endswith(b"\n") and len(out) < 2048 and len(json.loads(out)["avoid_recent"].encode()) <= 120
    assert "avoid_recent" not in cli("lookup", "--surface", "html")
    dark = direction(tmp_path / "d.html", "#12151f", "#eee9d8")
    cli("ledger", "add", dark)
    assert "avoid_recent" not in cli(*query)
    run("ledger", "list", "--last", 0, code=2)


def test_perceptual_metrics_and_strict_thresholds(monkeypatch):
    assert ledger.oklab([255, 0, 0]) == pytest.approx((.627955, .224863, .125846), abs=1e-5)
    p = [{"rgb": [255, 0, 0], "share": .9}, {"rgb": [0, 0, 255], "share": .1}]
    q = [{"rgb": [255, 0, 0], "share": 1}]
    assert ledger.palette_distance(p, q) == pytest.approx(ledger.palette_distance(q, p))
    assert ledger.palette_distance(p, q) == pytest.approx(.05 * ledger.palette_distance([p[1]], q))
    assert ledger.layout_corr([0]*640, [0]*640) == 0
    fp = {"palette": p, "layout_vec": [0]*640}
    monkeypatch.setattr(ledger, "palette_distance", lambda *_: .06)
    monkeypatch.setattr(ledger, "layout_corr", lambda *_: .75)
    result = ledger.compare_pair(fp, fp)
    assert not any(result[k] for k in ("same_palette", "same_skeleton", "is_clone", "is_reskin"))


def test_hint_loses_to_mechanisms_and_handles_utf8_history(state, monkeypatch):
    bare = engine.lookup_axes("html", {"task": "scan"})
    core = {k: v for k, v in bare.items() if k != "craft_directives"}
    state.mkdir()
    (state / "ledger.jsonl").write_text((json.dumps({"bg_class": "陶"*80}, ensure_ascii=False) + "\n") * 3)
    note = ledger.avoid_recent(state)
    assert note and len(note.encode()) <= 120
    monkeypatch.setattr(engine, "WIRE_LIMIT", engine.wire_size(core))
    assert engine.lookup_axes("html", {"task": "scan"}) == core
    core_hinted = {**core, "avoid_recent": note}
    monkeypatch.setattr(engine, "WIRE_LIMIT", engine.wire_size(core_hinted))
    assert engine.lookup_axes("html", {"task": "scan"}) == core_hinted
    hinted = {**bare, "avoid_recent": note}
    monkeypatch.setattr(engine, "WIRE_LIMIT", engine.wire_size(hinted))
    assert engine.lookup_axes("html", {"task": "scan"}) == hinted


def test_hidden_at_rest_and_its_exemptions(tmp_path):
    path = tmp_path / "at-rest.html"
    html = """<style>.stuck{opacity:0}.gone{display:none}.clipped{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
    @media(prefers-reduced-motion:reduce){#lead{opacity:0}}</style><main>
    <h1 id="lead">Forecast</h1><section hidden class="stuck">Hidden</section><div class="gone"><h2 class="stuck">Gone</h2></div>
    <details><summary>More</summary><article class="stuck">Secret</article></details><dialog><h3 class="stuck">Dialog</h3></dialog>
    <div role="tab" aria-controls="panel" aria-selected="false">Closed</div><div id="panel" role="tabpanel"><h2 class="stuck">Panel</h2></div>
    <article class="stuck sr-only">Screen reader</article><h2 class="clipped stuck">Clip</h2>
    <section class="stuck"><span aria-hidden="true">Decoration</span></section><article class="stuck"></article>
    <div aria-hidden="true"><section class="stuck">Decor</section></div></main>"""
    path.write_text(html)
    result = diagnose(path, code=1)
    assert result["boundary_checks"]["hidden_at_rest"] == {"passed": False, "issues": ["#lead"]}
    hit = next(f for f in result["findings"] if f["id"] == "B-hidden-at-rest")
    assert hit["tier"] == "boundary" and not hit["waivable"] and not result["all_passed"]
    assert b"cannot be waived" in run("diagnose", path, "--waive", "B-hidden-at-rest:Always visible", code=2).stderr
    path.write_text(html.replace("#lead{opacity:0}", "#lead{opacity:1}"))
    assert diagnose(path)["boundary_checks"]["hidden_at_rest"]["passed"]


@pytest.mark.parametrize("cover,expected", [
    ("position:absolute;background:white;pointer-events:none", True),
    ("position:absolute;background:rgba(0,0,0,.85)", False),
    ("position:absolute;opacity:.5;background:black", False),
    ("position:fixed;background:white", False),
    ("position:sticky;background:white", False),
])
def test_text_occlusion(tmp_path, cover, expected):
    path = tmp_path / "layers.html"
    path.write_text(f"""<style>body,p{{margin:0}}body{{position:relative}}#cover{{inset:0 auto auto 0;width:360px;height:60px;{cover}}}
      </style><p>Visible cell label</p><div id="cover"></div>""")
    result = diagnose(path, code=int(expected))
    geometry = result["boundary_checks"]["geometry_integrity"]
    assert geometry["passed"] is not expected
    assert geometry["occlusions"] == ([{"text":"Visible cell label","covered_by":"#cover"}] if expected else [])
    if expected:
        finding = next(f for f in result["findings"] if f["id"] == "B-geometry")
        assert "#cover" in finding["measured"] and finding["tier"] == "boundary"


@pytest.mark.parametrize("alpha,expected", [(255, True), (100, False)])
def test_occlusion_uses_rendered_image_alpha(tmp_path, alpha, expected):
    img = Image.new("RGBA", (360, 60), (30, 50, 80, alpha))
    img.save(tmp_path / "layer.png")
    path = tmp_path / "image-cover.html"
    path.write_text('<style>*{margin:0}img{position:absolute;top:0;left:0;pointer-events:none}</style>'
                    '<p>Overlaid caption</p><img id="ink" src="layer.png">')
    result = diagnose(path, code=int(expected))
    assert bool(result["boundary_checks"]["geometry_integrity"]["occlusions"]) is expected


REFLEX_PAGE = """<style>*{margin:0}body{font:16px Arial,sans-serif;color:#181818;background:rgb(244,241,234)}
h1{font:50px Georgia,serif}h1 em{color:#314334}.eye{font-size:12px;letter-spacing:1px}.box{padding:8px;border:1px solid}
h2{margin-bottom:32px}.tag{font:12px monospace}.swatch{width:140px;height:14px;background:rgb(217,119,87)}</style>
<main><div class="eye">FIELD REPORT</div><h1>Observations on <em>ice</em></h1>
<p>Week · Station · Source</p><div class="swatch"></div>
<div><span>01</span> <span>02</span> <span>03</span></div>
<div class="box"><div class="box">Station notes</div></div>
<p>First observation</p><h2>Bluff</h2><p>Surface thickness</p><h2>Channel</h2><p>Flow speed</p>
<div class="tag">Coast</div><div class="tag">Gulf</div><div class="tag">Reef</div></main>"""
STYLES = {"R-eyebrow", "R-template-punct", "R-accent-word", "R-nonseq-num", "R-nested-card", "R-crowded-head",
          "R-mono-costume", "R-claude-default"}


def test_reflex_rules_are_advisory_and_specific_waivers_leave_other_findings(tmp_path):
    path = tmp_path / "field.html"
    path.write_text(REFLEX_PAGE)
    report = diagnose(path)
    hits = {f["id"] for f in report["findings"] if f["tier"] == "reflex"}
    assert report["all_passed"] and hits == STYLES
    for f in report["findings"]:
        assert f["tier"] in {"reflex", "diagnostic"} and f["waivable"]
    reason = "Station codes identify the source of each field measurement."
    waived = diagnose(path, "--waive", "R-eyebrow:" + reason)
    assert waived["all_passed"] and waived["waived"] == [{"id": "R-eyebrow", "reason": reason}]
    assert {f["id"] for f in waived["findings"]} == {f["id"] for f in report["findings"]} - {"R-eyebrow"}
    branded = diagnose(path, "--brand", "editorial-research")
    assert "R-claude-default" not in {f["id"] for f in branded["findings"]}
    path.write_text(REFLEX_PAGE.replace("Georgia,serif", "Arial,Georgia,serif"))
    assert "R-claude-default" not in {f["id"] for f in diagnose(path)["findings"]}


def test_clean_fixture_with_legitimate_labels_does_not_trigger_reflexes(tmp_path):
    page = tmp_path / "clean.html"
    page.write_text("""<style>*{margin:0}body{font:16px Arial,sans-serif;color:black;background:white}
      nav a,label,.wordmark,th{font-size:12px;letter-spacing:2px}code{font:12px monospace}
      .compact{width:145px}.compact h3{margin-bottom:22px}</style>
      <header><span class="wordmark">FIELD STATION</span><h1>River samples</h1></header>
      <nav><a href="#notes">REPORT NOTES</a></nav><h2>Overview</h2><p>One · Two</p>
      <ol><li>01</li><li>02</li><li>03</li></ol><div class="steps"><span>01</span><span>02</span><span>03</span></div>
      <label>WATER LEVEL</label><h2>Readings</h2><code>alpha</code> <code>beta</code> <code>gamma</code>
      <div class="compact"><p>Start</p><h3>East</h3><p>Bank</p><h3>West</h3><p>Bank</p></div>""")
    assert not [f for f in diagnose(page)["findings"] if f["tier"] == "reflex"]


@pytest.mark.parametrize("reason", ["ok", "looks good", " approved ", "x"*23,
                                    "intentional and approved by design", "looks good " * 4])
def test_reflex_waivers_reject_short_or_generic_reasons(tmp_path, reason):
    assert b"24" in run("diagnose", tmp_path / "never-opened.html", "--waive", "R-eyebrow:" + reason, code=2).stderr


def test_reflex_waiver_length_boundary_and_duplicate_reason(tmp_path):
    path = tmp_path / "heading.html"
    path.write_text("<h1>Reach</h1>")
    reason = "Use the station register"
    assert len(reason) == 24
    assert diagnose(path, "--waive", "R-eyebrow:" + reason)["waived"][0]["reason"] == reason
    result = run("diagnose", path, "--waive", "R-eyebrow:" + reason, "--waive", "R-accent-word:" + reason, code=2)
    assert b"reuse" in result.stderr
    assert diagnose(path, "--waive", "D-cjk-fonts:approved")["waived"][0]["reason"] == "approved"


@pytest.mark.parametrize("html,rule", [
    ('<a href="#notes">Read notes →</a>', "R-template-punct"),
    ("<style>.dot::before{content:'•'}</style>" + "<p class='dot'>Record</p>" * 3, "R-template-punct"),
    ("<div><span>●</span> Record</div>" * 3, "R-template-punct"),
    ("<style>.card{border-radius:8px;box-shadow:0 1px 4px #777}</style>" + "<section class='card'>Record</section>" * 6, "R-nested-card"),
])
def test_reflex_alternative_triggers(tmp_path, html, rule):
    path = tmp_path / "variant.html"
    path.write_text(html)
    assert rule in {f["id"] for f in diagnose(path)["findings"] if f["tier"] == "reflex"}


@pytest.fixture
def review(tmp_path):
    (tmp_path / "delivery").mkdir()
    html = tmp_path / "delivery/study.html"
    html.write_text("""<style>*{margin:0}body{font:22px Arial,sans-serif}section{height:900px;background:#194457;color:white}
      section+section{background:#ccdfef;color:black}</style><section><h1>Water depth</h1><p>Daily measurements</p></section>
      <section><p>Methods and instruments</p></section>""")
    folder = tmp_path / "review"
    result = cli("inspect", html, "--out-dir", folder)
    return html, folder, result


def scores(report, doc_path, disposition, number=8, **fields):
    doc = {"sheet_id": report["sheet_id"], "reviewer": "blind", "round": 1, "disposition": disposition,
           "binding_id": report["binding_id"],
           "final_independent_pass": disposition == "ship" and number >= 9 and fields.get("brand_swap_passed", True),
           "preserve": ["Keep the sounding profile aligned with the depth readings."], "brand_swap_passed": True,
           "dimensions": {d: {"score": number, "evidence": [{"cell": "C2", "page": 1,
                           "observation": "The depth profile and its caption share a column.",
                           "action": "Align the next reading to the profile."}]} for d in
                           ("hook", "narrative", "typography", "contrast", "finish")}, **fields}
    doc_path.write_text(json.dumps(doc))
    return doc


def test_squint_is_480_pixels_and_page_facts_are_measured(review):
    _, folder, report = review
    assert [f["word_count"] for f in report["page_facts"]] == [4, 3]
    assert all(.95 < f["blank_ratio"] < 1 for f in report["page_facts"])
    assert report["prompt"].endswith("review_prompt.md")
    prompt = Path(report["prompt"]).read_text()
    for term in ("3s Squint (480px)", "Brand-Swap Test", "brand_swap_passed", "preserve", "ship", "fix", "rebuild", "recapture"):
        assert term in prompt
    assert (folder / "inspect_prompt.md").read_text() == prompt
    with Image.open(report["contact_sheet"]) as sheet:
        row = [sheet.getpixel((x, 210)) for x in range(sheet.width)]
        assert row.count((25, 68, 87)) == 480 and (204, 223, 239) not in row
        assert sheet.getpixel((55, 32+300+100)) == (25, 68, 87)
    schema = json.loads(Path(report["schema"]).read_text())
    assert {"disposition", "preserve"} <= set(schema["required"])


@pytest.mark.parametrize("decision,number,swap,final", [
    ("ship", 9, True, "ship"), ("ship", 8, True, "fix"), ("fix", 9, True, "fix"),
    ("rebuild", 9, True, "rebuild"), ("fix", 5, True, "rebuild"), ("ship", 9, False, "rebuild"),
    ("fix", 6, True, "fix"),
])
def test_inspect_enforces_disposition_and_preserve(review, decision, number, swap, final):
    _, folder, report = review
    path = folder / "scores.json"
    doc = scores(report, path, decision, number, brand_swap_passed=swap)
    result = cli("inspect", "--scores", path)
    assert result["disposition"] == final and result["preserve"] == doc["preserve"] and result["round_consumed"]
    assert result["final_independent_pass"] is (final == "ship")
    if final == "fix":
        group, = result["rework_by_page"]
        assert group["page"] == 1 and list(group["cells"]) == ["C2"] and len(group["cells"]["C2"]) == 5
        if decision == "ship":
            assert "42" in result["directive"]
    if final == "rebuild":
        assert "skeleton" in result["directive"] and result["rework_checklist"] == result["rework_by_page"] == []


def test_recapture_reuses_round_and_high_scoring_rebuild_can_advance(review):
    html, folder, report = review
    path = folder / "scores.json"
    scores(report, path, "recapture", 2, brand_swap_passed=False)
    result = cli("inspect", "--scores", path)
    assert result["status"] == result["disposition"] == "recapture" and not result["round_consumed"]
    assert result["next_round"] == 1 and not (folder / ".prism-review.sqlite3").exists()
    scores(report, path, "ship", 9, brand_swap_passed=False)
    assert cli("inspect", "--scores", path)["disposition"] == "rebuild"
    scores(report, path, "ship", 9, round=2)
    assert b"revised artifact" in run("inspect", "--scores", path, code=2).stderr
    html.write_text(html.read_text().replace("Water depth", "Depth at high tide"))
    revised = cli("inspect", html, "--out-dir", folder)
    scores(revised, path, "ship", 9, round=2)
    passed = cli("inspect", "--scores", path)
    assert passed["status"] == "independent_pass" and passed["round"] == 2
    assert cli("inspect", "--scores", path) == passed
    with sqlite3.connect(folder / ".prism-review.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM reviews").fetchone() == (2,)


def test_review_schema_rejects_missing_strengths_disposition_or_invalid_brand_swap(review):
    _, folder, report = review
    path = folder / "scores.json"
    doc = scores(report, path, "ship", 9)
    invalid = [{k:v for k,v in doc.items() if k != field} for field in ("disposition", "preserve")]
    invalid += [{**doc, **change} for change in (
        {"preserve":[]}, {"preserve":["   "]}, {"preserve":["a", "b", "c"]}, {"brand_swap_passed":"yes"},
        {"disposition":"maybe"})]
    for value in invalid:
        path.write_text(json.dumps(value))
        assert run("inspect", "--scores", path, code=2).stderr
    assert not (folder / ".prism-review.sqlite3").exists()
