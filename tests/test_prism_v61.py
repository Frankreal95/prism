"""v6.1 delivery receipts and browser regressions, including negative controls."""
import json
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image
from playwright.sync_api import sync_playwright
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill/scripts"
sys.path.insert(0, str(SCRIPTS))
import prism
import prism_review
import prism_env
from prism_lib import stage_probe


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def cli(*args, code=0):
    p = subprocess.run([sys.executable, SCRIPTS / "prism.py", *args], capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == code, p.stderr or p.stdout
    return p.stderr if code == 2 else json.loads(p.stdout)


@pytest.fixture
def entry(tmp_path):
    folder = tmp_path / "delivery"
    folder.mkdir()
    page = folder / "index.html"
    page.write_text('<link rel="stylesheet" href="style.css"><h1>Ocean depth</h1>')
    (folder / "style.css").write_text("h1{color:navy}")
    return page


def receipt(report, **changes):
    return dict(sheet_id=report["sheet_id"], binding_id=report["binding_id"], round=1,
                reviewer="blind", disposition="ship", preserve=["Keep the depth heading."],
                dimensions={k: dict(score=9, evidence=[dict(page=1, cell="A1",
                            observation="The heading stands out.")]) for k in prism_review.DIMENSIONS}) | changes


def test_default_inspect_and_binding(entry, tmp_path):
    manifest = tmp_path / "assets.json"
    manifest.write_text('{"assets":[]}')
    report = cli("inspect", entry, "--assets", manifest)
    folder = Path(report["schema"]).parent
    assert not folder.is_relative_to(entry.parent)
    assert "outside" in cli("inspect", entry, "--out-dir", entry.parent / "review", code=2)
    scores = folder / "scores.json"
    doc = receipt(report, brand_swap_passed=True, final_independent_pass=True)
    scores.write_text(json.dumps(doc))
    assert prism_review.assess(scores)["final_independent_pass"]
    for file in (entry, entry.with_name("style.css"), manifest, folder / "page-001.png",
                 folder / "contact_sheet.png"):
        before = file.read_bytes()
        file.write_bytes(before + b" ")
        with pytest.raises(ValueError, match="changed|differ"):
            prism_review.assess(scores)
        file.write_bytes(before)
    (entry.parent / "extra.js").write_text("// new dependency")
    with pytest.raises(ValueError, match="Delivery changed"):
        prism_review.assess(scores)


@pytest.mark.parametrize("mode,flag", [("replicate", "--reference"), ("modify", "--before")])
def test_fidelity_requires_bound_baseline(entry, tmp_path, mode, flag):
    folder = tmp_path / "audit"
    assert flag in cli("inspect", entry, "--mode", mode, "--out-dir", folder, code=2)
    assert flag in cli("diagnose", entry, "--mode", mode, code=2)
    baseline = tmp_path / "original.png"
    Image.new("RGB", (100, 100)).save(baseline)
    report = cli("inspect", entry, "--mode", mode, flag, baseline, "--out-dir", folder)
    scores = folder / "scores.json"
    scores.write_text(json.dumps(receipt(report, final_independent_pass=True)))
    assert prism_review.assess(scores)["final_independent_pass"]
    Image.new("RGB", (101, 101)).save(baseline)
    with pytest.raises(ValueError, match="changed"):
        prism_review.assess(scores)


def test_signoff_is_explicit(entry, tmp_path):
    report = cli("inspect", entry, "--out-dir", tmp_path / "audit")
    scores = Path(report["schema"]).with_name("scores.json")
    for change in ({}, dict(final_independent_pass=True), dict(binding_id="stale", brand_swap_passed=True)):
        scores.write_text(json.dumps(receipt(report, **change)))
        with pytest.raises(ValueError):
            prism_review.assess(scores)
    scores.write_text(json.dumps(receipt(report, brand_swap_passed=True)))
    assert prism_review.assess(scores)["final_independent_pass"] is False


def test_machine_scope_and_inventory(entry, tmp_path):
    report = prism.verify(entry)
    assert report["scope"] == "machine checks only"
    assert report["machine_status"] == "UNAVAILABLE"
    assert {report[k] for k in ("visual", "functional", "export")} == {"UNAVAILABLE"}
    facts = report["boundary_checks"]["fact_coverage"]
    assert facts["coverage"] is facts["passed"] is None
    assert facts["required"] == 0 and facts["scope"] == "text_match_only"
    for text, status in [("Ocean depth", "PASS"), ("Missing text", "FAIL")]:
        path = tmp_path / "facts.json"
        path.write_text(json.dumps([{"id": "title", "text": text}]))
        assert prism.verify(entry, path)["machine_status"] == status
    deck = Presentation()
    deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = "Title"
    pptx = tmp_path / "native.pptx"
    deck.save(pptx)
    live = prism.verify(pptx)["boundary_checks"]["editability_or_liveness"]
    assert live["passed"] is None and live["pages"][0]["native_shapes"] > 0


def test_doctor_and_state_home(tmp_path, monkeypatch):
    monkeypatch.delenv("PRISM_HOME")
    monkeypatch.chdir(tmp_path)
    assert prism_env.state_home() == (Path.home() / ".prism").resolve()
    report = json.loads(subprocess.check_output([sys.executable, SCRIPTS / "doctor.py", "--json"]))
    assert {"references/delivery.md", "scripts/check_core.py"} <= {f["path"] for f in report["files"]}
    assert report["version"] == "6.1.0"


def test_stage_does_not_mask_document_failures(launch_bundle):
    folder = launch_bundle("launch-late-assets")
    page = folder / "index.html"
    Image.new("RGB", (320, 130), "white").save(folder / "plain.png")
    extra = """
    <div style="position:relative"><img src="plain.png">
      <strong style="position:absolute;left:20px;top:16px;color:#eee">Low contrast</strong></div>
    <div aria-roledescription="carousel" style="overflow:hidden;width:300px">
      <div inert style="transform:translateX(2000px)"><img id="later" src="later.png"></div></div>"""
    Image.new("RGB", (320, 130)).save(folder / "later.png")
    page.write_text(page.read_text().replace("</body>", extra + "</body>"))
    manifest = folder / "assets.json"
    data = json.loads(manifest.read_text())
    data["assets"].append(dict(id="later", kind="licensed", role="concept", src="later.png"))
    manifest.write_text(json.dumps(data))
    report = prism.diagnose(page, {"medium": "live"}, assets=manifest,
                            storyboard=folder / "storyboard.json", viewports=[(1280, 720)])
    check = report["boundary_checks"]["assets"]
    assert not report["all_passed"] and not check["passed"]
    assert {"unlisted_asset", "overlay_contrast"} <= {
        i["issue"] for i in check["issues"] if i["scope"] == "document"}
    assert not any(i["id"] == "later" for i in check["issues"])
    assert any(s["id"] == "later" and s["status"] == "unverified" for s in check["states"])
    assert any(s["scope"] == "stage" and s["exposed"] for s in check["states"])


@pytest.fixture
def browser_page():
    with sync_playwright() as pw:
        browser = prism.launch_chromium(pw)
        try:
            yield browser.new_page()
        finally:
            browser.close()


def test_gradient_text_only(browser_page):
    browser_page.set_content("""<style>h1,h2,div{background:linear-gradient(red,blue)}
        h1{background-clip:text}h2{-webkit-background-clip:text}</style>
        <h1>North</h1><h2>South</h2><div>Real gradient</div>""")
    assert browser_page.evaluate(prism.DOM_SCAN, True)["gradient_count"] == 1


@pytest.mark.parametrize("attr", ['aria-pressed="false"', 'aria-selected="true"', 'role="tab"'])
def test_pagination_dots_vs_decoration(browser_page, attr):
    for state in (attr, ""):
        browser_page.set_content("""<style>button:before{content:"";display:block;width:8px;
            height:8px;border-radius:50%;background:black}</style><div role="group">""" +
            f'<button {state} aria-label="Slide"></button>' * 3 + "</div>")
        safety = browser_page.evaluate((SCRIPTS / "visual_safety.js").read_text(),
                                       {"diagnose": True, "styleSources": {}})
        assert ("R-template-punct" in safety["reflex"]) == (not state)


def test_dialog_then_next_control(browser_page):
    browser_page.set_content("""<button aria-haspopup="dialog" onclick="first.showModal()">First</button>
        <dialog id="first"><button>OK</button></dialog>
        <a href="#second" onclick="second.showModal();return false">Second</a>
        <dialog id="second" oncancel="event.preventDefault()">
          <form method="dialog"><button>Close</button></form></dialog>
        <a href="#end" onclick="this.textContent='Done'">Next</a><p id="end">End</p>""")
    probes = stage_probe._probe_read_stability(browser_page, None, None, 650)
    assert [p["label"] for p in probes] == ["First", "Second", "Next"]
    for p in probes[:2]:
        assert p["dialog_opened"] and p["dialog_closed"] and p["focus_returned"]
    assert all(p["status"] != "click_timeout" for p in probes)
    assert browser_page.locator('a[href="#end"]').inner_text() == "Done"


def test_strict_exit_and_v5_compatibility(entry):
    legacy = cli("verify", entry)
    assert legacy["all_passed"] and legacy["machine_status"] == "UNAVAILABLE"
    strict = cli("verify", entry, "--require-complete", code=3)
    assert strict == legacy


def test_dialog_failure_is_not_success(browser_page):
    browser_page.set_content("""<button aria-haspopup="dialog">Missing</button>
        <button onclick="info.showModal()">Broken</button>
        <dialog id="info" oncancel="event.preventDefault()">No dismissal</dialog>
        <a href="#end">Last</a><p id="end">End</p>""")
    probes = stage_probe._probe_read_stability(browser_page, None, None, 400)
    assert [p["status"] for p in probes[:2]] == ["dialog_not_opened", "dialog_not_closed"]
    assert probes[-1]["label"] == "Last" and probes[-1]["status"] != "click_timeout"


def test_folio_export_and_take_restore_exact_bytes(tmp_path, browser_page):
    from folio import build
    from take import recover

    pair = sorted((ROOT / "skill/references/pairs").glob("check-*.png"))
    out = tmp_path / "folio"
    build([dict(title="Check", files=list(map(str, pair)))], out, blind=True)
    page = out / "index.html"
    browser_page.goto(page.as_uri())
    browser_page.locator("#tabs button").nth(1).click()
    browser_page.locator("#note").click()
    browser_page.locator("#overall").select_option("tie")
    browser_page.locator("#mark").click()
    with browser_page.expect_download() as download:
        browser_page.locator("#export").click()
    ballot = tmp_path / "choices.json"
    download.value.save_as(ballot)
    assert json.loads(ballot.read_text())["records"][0]["overall"] == "tie"
    picked = tmp_path / "picked"
    assert recover(page, ballot, picked) == 2
    assert {f.read_bytes() for f in picked.glob("*.png")} == {f.read_bytes() for f in pair}


def test_core_object_readback(tmp_path):
    import check_core

    deck = Presentation()
    title = deck.slides.add_slide(deck.slide_layouts[0]).shapes.title
    title.name, title.text = "Title", "Depth"
    path = tmp_path / "deck.pptx"
    deck.save(path)
    expected = tmp_path / "core.json"
    expected.write_text(json.dumps([{"page": 1, "source": "brief heading",
                                     "core": [{"name": "Title", "kind": "text", "text": "Depth"}]}]))
    result = check_core.audit(path, expected)
    assert result["static"] == "PASS" and result["target_edit"] == "UNAVAILABLE"
    title.text = "Altitude"
    deck.save(path)
    assert check_core.audit(path, expected)["static"] == "FAIL"
