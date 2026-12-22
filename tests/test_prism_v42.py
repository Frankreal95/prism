"""Screen-state regressions using local synthetic documents and real Chromium layout."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v42", CLI)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)


@pytest.fixture(autouse=True)
def private_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


@pytest.fixture(scope="module")
def context():
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            yield browser.new_context(viewport={"width": 800, "height": 400}, reduced_motion="reduce")
        finally:
            browser.close()


@pytest.fixture
def page(context):
    tab = context.new_page()
    yield tab
    tab.close()


def write_page(tmp_path, body, css="", title="Observations", filename="sample.html"):
    path = tmp_path / filename
    path.write_text(f"<!doctype html><meta charset=utf-8><title>{title}</title>"
                    f"<style>body{{margin:0;color:#111;background:white}}{css}</style>{body}", encoding="utf-8")
    return path


def run(*args, code=0):
    result = subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)],
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == code, result.stderr or result.stdout
    return result


def report(action, path, *args, code=0):
    return json.loads(run(action, path, "--viewports", "800x400", *args, code=code).stdout)


def findings(result):
    return {f["id"]: f for f in result["findings"]}


def test_clipped_ranges_use_both_scrollports_and_keep_visible_collisions(page):
    page.set_content("""<style>
      *{box-sizing:content-box} body{margin:0;font:16px/20px monospace}
      .outer{position:absolute;top:20px;left:20px;width:105px;overflow-x:hidden;border:8px solid transparent}
      .inner{height:40px;overflow-y:auto;width:240px;border:5px solid transparent}
      .inner div{height:20px}.copy{position:absolute;left:35px}
      </style><div class=outer><div class=inner><div>First row</div>
      <div>Second row extends right</div><div>Third row</div><div>Fourth row</div></div></div>
      <span class=copy style="top:73px">Outside below</span>
      <span class=copy style="top:13px">Outside above</span>
      <span class=copy style="top:33px">Twin</span>
      <span class=copy style="top:33px;left:134px">Outside right</span>""")
    page.locator(".inner").evaluate("e=>e.scrollTop=20")
    pairs = {frozenset(pair) for pair in page.evaluate(prism.DOM_SCAN, False)["overlaps"]}
    assert pairs == {frozenset(("Second row extends right", "Twin"))}


@pytest.mark.parametrize("overflow", ["hidden", "clip", "auto", "scroll"])
def test_one_pixel_slice_and_nonclipping_inline_ancestors(page, overflow):
    page.set_content(f"""<style>body{{margin:0;font:16px/20px monospace}}
      .slit{{position:absolute;width:1px;height:24px;overflow:{overflow}}}
      .at{{position:absolute;top:0;left:0}}</style>
      <div class=slit>Tiny slice</div>
      <span class=at><span style="overflow:hidden"><i style="display:contents;overflow:clip">
      <b>Visible label</b></i></span></span><span class=at>Visible peer</span>""")
    pairs = page.evaluate(prism.DOM_SCAN, False)["overlaps"]
    assert [set(pair) for pair in pairs] == [{"Visible label", "Visible peer"}]


def test_boxless_text_is_painted_and_image_audit_indices_still_agree(page):
    page.set_content("""<style>body{margin:0}img{position:absolute;width:320px;height:90px;z-index:-1}
      .contents{display:contents;overflow:hidden}.at{position:absolute;left:0;top:0}</style>
      <img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==">
      <div class=at><span class=contents>3 3 marks</span></div><div class=at>Peer</div>""")
    scan = page.evaluate(prism.DOM_SCAN, True)
    assert [set(pair) for pair in scan["overlaps"]] == [{"3 3 marks", "Peer"}]
    assert "3 3 marks" in prism.copy_hygiene(scan["runs"], [], None)[0]
    image_scan = page.evaluate(CLI.with_name("asset_scan.js").read_text(), [])
    assert [(run["index"], run["text"]) for run in image_scan["runs"]] == [(0, "3 3 marks"), (1, "Peer")]


BAR_CSS = """html{scroll-behavior:smooth}main{height:1600px}
    #upper,#lower{z-index:2;width:100%;box-sizing:border-box;background:white}
    #upper{position:fixed;top:0;height:40px}
    #lower{position:sticky;top:var(--offset);height:30px}"""


def test_seam_cli_evidence_exit_and_return_to_top(tmp_path):
    path = write_page(tmp_path, '<div id=upper></div><div style="height:260px"></div>'
                      '<div id=lower></div><main><button style="position:fixed;top:100px" '
                      'onclick="if(scrollY===0)this.textContent=\'Seen\'">Read</button></main>',
                      BAR_CSS + ":root{--offset:48px}")
    for action in ("verify", "diagnose"):
        result = report(action, path, code=1)
        checks = result["boundary_checks"]
        assert not result["all_passed"] and checks["editability_or_liveness"]["passed"]
        assert checks["fact_coverage"]["passed"] is None
        assert [k for k, v in checks.items() if v["passed"] is False] == ["sticky_seam"]
        issue, = checks["sticky_seam"]["issues"]
        assert (issue["prev"], issue["next"]) == ("#upper", "#lower")
        assert (issue["prev_top"], issue["prev_bottom"], issue["next_top"], issue["gap"]) == (0, 40, 48, 8)
        assert issue["scroll_y"] == int((260 + 30 + 1600) * .4)
        if action == "diagnose":
            f = findings(result)["B-sticky-seam"]
            assert f["tier"] == f["severity"] == "boundary" and not f["waivable"]
            assert all(s in f["measured"] for s in ("#upper", "#lower", "8"))
    assert "cannot be waived" in run("diagnose", path, "--waive", "B-sticky-seam:reviewed", code=2).stderr
    assert "sticky_seam" not in report("verify", path, "--medium", "print")["boundary_checks"]


@pytest.mark.parametrize("gap,expected", [(0, False), (1, False), (2, False), (3, True), (16, True), (17, False)])
def test_seam_gap_endpoints_and_capped_scroll(page, gap, expected):
    page.set_content(f"""<!doctype html><style>body{{margin:0;height:521px}}div{{position:fixed;width:100%}}
        #a{{top:0;height:20px}}#b{{top:{20 + gap}px;height:140px}}</style><div id=a></div><div id=b></div>""")
    issues = page.evaluate(prism.SCROLL_SCAN, False)["sticky_seam"]
    assert bool(issues) is expected
    if expected:
        assert issues[0]["scroll_y"] == 121
    assert page.evaluate("scrollY") == 0


def test_seam_excludes_nested_invisible_offscreen_and_short_pages(page):
    page.set_content("""<!doctype html><style>body{margin:0;height:521px}
      div{position:fixed;top:30px;width:100%;height:20px}#outer{top:0}
      </style><div id=outer><div id=inner></div></div><div style="opacity:0"></div>
      <div style="left:100vw"></div><div style="top:105vh"></div><div style="width:50%"></div>
      <div style="height:19px"></div><div style="height:141px"></div>""")
    assert not page.evaluate(prism.SCROLL_SCAN, False)["sticky_seam"]
    page.evaluate("document.body.style.height='520px';document.body.append(document.querySelector('#inner'))")
    assert not page.evaluate(prism.SCROLL_SCAN, False)["sticky_seam"]


def test_root_scrollport_and_selector_evidence_after_scroll(page):
    page.set_content("""<!doctype html><style>html{overflow-y:scroll}body{margin:0;height:3000px}
        nav,header{position:fixed;inset:0 0 auto;height:34px}nav{top:40px}
        </style><section id="part.1"><header></header></section><nav></nav>""")
    seam, = page.evaluate(prism.SCROLL_SCAN, False)["sticky_seam"]
    assert seam["scroll_y"] == 1200 and seam["gap"] == 6
    assert page.locator(seam["prev"]).evaluate("e=>e.localName") == "header"
    assert page.locator(seam["next"]).evaluate("e=>e.localName") == "nav"
    assert page.evaluate("scrollY") == 0


def test_disabled_encodings_do_not_consume_groups_or_mask_a_dead_control(tmp_path):
    disabled = ["disabled", 'aria-disabled="true"', 'style="pointer-events:none"',
                'class="disabled"', 'data-disabled="true"']
    body = "".join(f'<nav id="group{i}"><button {attr}>Unavailable</button></nav>'
                   for i, attr in enumerate(disabled))
    body += ('<nav id=ready><button class=disabled>Later</button>'
             '<button data-disabled=false onclick="this.textContent=\'Opened\'">Open</button></nav>'
             '<nav id=broken><button aria-disabled=false>Silent</button></nav>')
    checks = report("verify", write_page(tmp_path, body), code=1)["boundary_checks"]
    assert checks["editability_or_liveness"] == dict(control_groups=2, dead_controls=1,
                                                     dead_groups=["group-broken"], passed=False)


@pytest.mark.parametrize("embedded,flag,expected", [
    ("view=grid&part=one", "", "view=grid&part=one"),
    ("", "view=grid&part=two", "view=grid&part=two"),
    ("view=grid&path=a//b", "part=one%2Ftwo&part=two", "view=grid&path=a//b&part=one%2Ftwo&part=two"),
])
def test_query_reaches_file_uri_in_order(tmp_path, embedded, flag, expected):
    path = write_page(tmp_path, "<main></main><script>document.querySelector('main').textContent="
                      "location.search.slice(1)</script>", filename="two words.html")
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps([{"id": "route", "value": expected}]))
    target = str(path) + ("?" + embedded if embedded else "")
    args = ["--query", flag] if flag else []
    assert report("diagnose", target, *args, "--facts", facts)["all_passed"]


def test_literal_question_mark_and_query_output_alias(tmp_path):
    path = write_page(tmp_path, "<main>Literal file</main><p></p>"
                      "<script>document.querySelector('p').textContent=location.search</script>",
                      filename="entry.html?literal.html")
    write_page(tmp_path, "<main>Different file</main>", filename="entry.html")
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps([{"id": "file", "value": "Literal file"}, {"id": "tab", "value": "part=one"}]))
    for target in (str(path), str(path) + "?view=grid"):
        assert report("verify", target, "--query", "part=one", "--facts", facts)["all_passed"]
    plain = write_page(tmp_path, "<main>Protected</main>")
    before = plain.read_bytes()
    alias = tmp_path / "alias.html"
    alias.symlink_to(plain)
    msg = run("diagnose", str(plain) + "?view=grid", "--out", alias, code=2).stderr
    assert "refusing to overwrite" in msg and plain.read_bytes() == before


def test_query_is_applied_at_secondary_viewports(tmp_path):
    path = write_page(tmp_path, '<main>Notes</main><script>if(location.search==="?wide=1")'
                      'document.body.className="wide"</script>',
                      '@media(min-width:900px){.wide main{width:1500px}}')
    result = json.loads(run("verify", path, "--query", "wide=1", "--viewports", "800x400,1000x400", code=1).stdout)
    assert [v["passed"] for v in result["boundary_checks"]["viewport_fit"]["viewports"]] == [True, False]


def test_scroll_clip_masks_overlays_thresholds_and_both_states(tmp_path):
    css = """.wrap{position:relative;width:180px}
      .cell{overflow-y:auto;height:40px}.cell>section{height:80px}
      .fade,.wrap::after,.cell::before{background-image:linear-gradient(transparent,white)}
      .fade{position:absolute;left:0;right:0;height:6px}
      .pseudo::after,.pseudo-cell::before{content:'';position:absolute;bottom:0;height:5px;width:100%}
      .mask{mask-image:linear-gradient(black,transparent)}
      .webkit{-webkit-mask-image:linear-gradient(black,transparent)}"""
    def cell(name, *, wrapper="", attrs="", extra="", inside=""):
        return (f'<div class="wrap {wrapper}"><div class="cell {attrs}" id="{name}">'
                f'<section></section>{inside}</div>{extra}</div>')
    body = (cell("first") + cell("masked", attrs="mask") + cell("parent-mask", wrapper="webkit")
            + cell("wrapper-after", wrapper="pseudo") + cell("own-before", attrs="pseudo-cell")
            + cell("sibling-fade", extra='<i class=fade style="bottom:0"></i>')
            + cell("child-fade", inside='<i class=fade style="bottom:0"></i>')
            + cell("top-gradient", extra='<i class=fade style="top:0"></i>')
            + cell("at-end") + '<div style="height:410px"></div>' + cell("middle")
            + '<div style="height:1000px"></div><script>'
              "document.querySelector('#at-end').scrollTop=38</script>")
    path = write_page(tmp_path, body, css)
    result = report("diagnose", path)
    measured = findings(result)["D-scroll-clip"]["measured"]
    assert all(s in measured for s in ("#first", "#middle", "#top-gradient", "40px"))
    assert measured.count("#first") == 1
    assert not any("#" + s in measured for s in ("masked", "parent-mask", "at-end", "sibling-fade",
                                                  "child-fade", "wrapper-after", "own-before"))


def test_scroll_clip_ignores_small_overflow_hidden_and_root(page):
    page.set_content("""<!doctype html><style>html,body{overflow-y:auto;height:100%}
      .cell{height:20px;overflow-y:scroll}.cell i{display:block;height:28px}
      #nine i,#hidden i,#off i{height:29px}</style>
      <div class=cell id=eight><i></i></div><div class=cell id=nine><i></i></div>
      <div class=cell id=hidden style="visibility:hidden"><i></i></div>
      <div class=cell id=off style="position:absolute;left:120vw"><i></i></div>
      <div style="height:600px"></div>""")
    result = page.evaluate(prism.SCROLL_SCAN, True)["scroll_clip"]
    assert len(result) == 1 and "#nine" in result[0] and "9px" in result[0]


def test_scroll_clip_takes_the_panel_edge_inside_a_larger_wrapper(page):
    page.set_content("""<style>.wrap{position:relative;width:140px;padding-bottom:36px}
      .cell{height:20px;overflow-y:auto;border:10px solid white}
      .fade{position:absolute;bottom:46px;width:100%;height:8px;background:linear-gradient(transparent,white)}
      </style><div class=wrap><div class=cell><section style="height:60px"></section></div>
      <div class=fade></div></div>""")
    assert not page.evaluate(prism.SCROLL_SCAN, True)["scroll_clip"]


def test_top_chrome_counts_visible_fills_and_each_painted_border(tmp_path):
    css = """header span,footer span{display:inline-block;width:30px;height:20px}
      #red{background:#ee1919}#green{border-right:2px solid #20df20}
      #blue{border-bottom:2px solid #304afa}#gold{background:rgb(245 181 0 / .8)}
      #pale{background:#ddd}#faint{background:rgb(255 0 255 / .1)}
      #invisible{opacity:.05;background:cyan}#edge{position:absolute;top:160px;background:cyan}
      #outside{position:fixed;left:110vw;background:cyan}
      #zero{border:0 solid cyan}"""
    chips = "".join(f'<span id="{k}"></span>' for k in
                    ("red", "green", "blue", "gold", "pale", "faint", "invisible", "edge", "outside", "zero"))
    path = write_page(tmp_path, '<header>' + chips + '<svg width=20 height=20>'
                      '<rect width=20 height=20 fill="cyan"/></svg></header>', css)
    result = report("diagnose", path)
    measured = findings(result)["D-chrome-chroma"]["measured"]
    assert "4 " in measured and "°" in measured
    assert all("#" + k in measured for k in ("red", "green", "blue", "gold"))
    assert "#EE1919" in measured.upper()
    assert not any("#" + k in measured for k in ("pale", "faint", "invisible", "edge", "outside", "zero"))
    path.write_text(path.read_text().replace('id="gold"', 'id="neutral"'))
    assert "D-chrome-chroma" not in findings(report("diagnose", path))


def test_circular_oklch_wrap_and_low_chroma():
    color = prism.companion("prism_color")
    samples = {color.oklch_hex(.65, c, h): [str(h)] for c, h in
               [(.18, 352), (.18, 7), (.18, 120), (.18, 240), (.08, 60)]}
    assert not prism.chrome_chroma(samples)
    samples[color.oklch_hex(.65, .17, 55)] = ["Fourth hue"]
    evidence, = prism.chrome_chroma(samples)
    assert "4 " in evidence and "Fourth hue" in evidence


def test_radius_tiers_round_positive_card_corners_and_skip_hidden(tmp_path):
    body = "".join(f'<article style="border-radius:{r}px">Tile</article>' for r in (0, 3, 3.3, 6, 9))
    path = write_page(tmp_path, body + '<article hidden style="border-radius:12px">Hidden</article>'
                      '<div style="border-radius:15px">Plain label</div>', "article{border:1px solid #bbb}")
    assert "R-nested-card" not in findings(report("diagnose", path))
    path.write_text(path.read_text().replace("<article hidden", "<article"))
    measured = findings(report("diagnose", path))["R-nested-card"]["measured"]
    assert "4 border-radius tiers" in measured and all(f"{r}px" in measured for r in (3, 6, 9, 12))


def test_copy_matches_stay_in_visible_text_nodes(tmp_path):
    body = ('<p>8 8通道</p><p>5 5 items</p><p>18 8通道</p><p>5 50 items</p>'
            '<p>12\t12 labels</p><p>v3 3 sides</p><p hidden>7 7 days</p>'
            '<table><tr><td>9</td><td>9 units</td></tr></table>'
            '<div style="height:20px;overflow:hidden"><div style="height:40px"></div>6 6 leaves</div>')
    evidence = findings(report("diagnose", write_page(tmp_path, body)))["D-copy-hygiene"]["measured"]
    assert all(s in evidence for s in ("8 8通道", "5 5 items", "12\t12 labels"))
    assert all(s not in evidence for s in ("18 8通道", "50 items", "3 sides", "days", "units", "leaves"))


def test_currency_tokens_are_literal_longest_first_and_case_insensitive():
    mapping = prism.parse_locale_currency("AA:A$/ABC/$,BB:B$/$,CC:CCX")
    runs = [{"text": text} for text in ("A$25", "$3", "abc14", "ABCD", "9b$")] + [{"text": "CCX12"}]
    samples = prism.copy_hygiene(runs, ["AA sample"], mapping)
    assert len(samples) == 2
    assert "9b$" in samples[0] and "CCX12" in samples[1]
    assert not prism.copy_hygiene(runs, ["AA sample"], None)


@pytest.mark.parametrize("title,heading,locked", [
    ("br overview", "<h1>Counts</h1>", True), ("Counts", '<div role=heading aria-level=1>BR</div>', True),
    ("BR and MX", "<h1>Counts</h1>", False), ("BR", "<h1>MX</h1>", False),
    ("BRisk", "<h1>Notes</h1><h2>BR</h2>", False), ("Counts", "<h1 hidden>BR</h1>", False),
])
def test_locale_currency_is_scoped_to_one_standalone_primary_locale(tmp_path, title, heading, locked):
    path = write_page(tmp_path, heading + '<p>BRL 7 · R$2 · 8 credits</p><p>MXN9</p>'
                      '<p>AMXNZ</p><p hidden>MX$6</p>', title=title)
    hit = findings(report("diagnose", path, "--locale-currency", "BR:BRL/R$/credits,MX:MXN/MX$/credits"))
    assert ("D-copy-hygiene" in hit) is locked
    if locked:
        measured = hit["D-copy-hygiene"]["measured"]
        assert all(k in measured for k in ("BR", "MXN", "MXN9"))
        assert all(k not in measured for k in ("BRL", "R$", "credits", "AMXNZ", "MX$"))


@pytest.mark.parametrize("mapping", ["", "BR", ":BRL", "BR:", "BR:BRL/", "BR:BRL//USD",
                                     "BR:BRL,,MX:MXN", "BR:BRL,br:R$", "BR:BRL:USD", "B R:BRL"])
def test_bad_locale_mapping_is_a_value_error(mapping):
    with pytest.raises(ValueError, match="locale-currency"):
        prism.parse_locale_currency(mapping)


def test_invalid_cli_mapping_is_rejected_before_navigation(tmp_path):
    assert "locale-currency" in run("diagnose", tmp_path / "missing.html",
                                    "--locale-currency", "BR:BRL,", code=2).stderr


def test_diagnostic_metadata_waivers_and_explanation(tmp_path):
    diagnostics = ("D-scroll-clip", "D-chrome-chroma", "D-copy-hygiene")
    chips = "".join(f'<span style="display:inline-block;width:24px;height:20px;background:{color}"></span>'
                    for color in ("red", "lime", "blue", "gold"))
    path = write_page(tmp_path, f'<header>{chips}</header><p>2 2 notes</p><p>样本</p>'
                      '<div style="height:20px;overflow-y:auto"><div style="height:50px"></div></div>',
                      "p{font-family:sans-serif}p:hover{animation:pulse 1s}@keyframes pulse{to{opacity:.95}}")
    result = report("diagnose", path)
    assert result["all_passed"]
    for rule in diagnostics:
        f = findings(result)[rule]
        assert (f["tier"], f["severity"], f["waivable"], f["confidence"]) == ("diagnostic", "minor", True, "measured")
        exp = json.loads(run("lookup", "--explain", rule).stdout)
        assert exp["kind"] == "diagnostic" and exp["severity"] == "minor" and exp["fix"]
    flags = [arg for rule in diagnostics for arg in ("--waive", rule + ":sample checked")]
    waived = report("diagnose", path, *flags)
    assert {w["id"] for w in waived["waived"]} == set(diagnostics)
    assert set(findings(waived)) == set(findings(result)) - set(diagnostics)
    for rule in ("D-motion", "D-cjk-fonts"):
        assert findings(result)[rule]["severity"] == "major"
        assert json.loads(run("lookup", "--explain", rule).stdout)["severity"] == "major"
    seam = json.loads(run("lookup", "--explain", "hard:sticky_seam").stdout)
    assert seam["kind"] == "boundary" and seam["finding"] == "B-sticky-seam" and not seam["waivable"]


def test_skill_size_and_track_r_instructions():
    skill = ROOT / "skill/SKILL.md"
    assert skill.stat().st_size <= 12288
    content = skill.read_text(encoding="utf-8")
    assert all(s in content for s in ("--query", "--locale-currency", "B-sticky-seam",
                                      "D-scroll-clip", "D-chrome-chroma", "D-copy-hygiene"))
    assert "首屏" in content and "中段" in content and "截图" in content
