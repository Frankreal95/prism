"""v4.5 Bucket A (micro-physics CSS + 4 DOM diagnostics) & Bucket B.1 (palette --from img/url + deconstruct --grid/--pick)."""
from contextlib import redirect_stdout
from functools import partial
from io import StringIO
from unittest.mock import patch
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v45_uiskills_engine", SCRIPT)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)
color = prism.companion("prism_color")


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def run(*args, code=0):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == code, proc.stderr or proc.stdout
    return proc


def write_page(tmp_path, body, css="", name="sample.html", title="Check"):
    path = tmp_path / name
    path.write_text(f"<!doctype html><html lang='zh-CN'><meta charset='utf-8'><title>{title}</title>"
                    f"<style>body{{margin:0;background:#FFFFFF;color:#111318}}{css}</style>"
                    f"<div style='width:100%'>{body}</div></html>",
                    encoding="utf-8")
    return path


def findings_map(report):
    return {f["id"]: f for f in report["findings"]}


def serve_dir(directory):
    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    handler = partial(QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def run_url_fixture(page, command, *args):
    try:
        server, base = serve_dir(page.parent)
    except PermissionError:
        # Some macOS sandboxes prohibit binding loopback. Feed the same HTML to
        # Chromium at an HTTP origin and exercise the full CLI and DOM probes.
        from playwright.sync_api import BrowserContext
        new_page = BrowserContext.new_page
        url = f"http://127.0.0.1/{page.name}"

        def routed_page(context):
            tab = new_page(context)
            tab.route(url, lambda route: route.fulfill(path=page, content_type="text/html"))
            return tab

        out = StringIO()
        with patch.object(BrowserContext, "new_page", routed_page), redirect_stdout(out):
            assert prism.main([command, *[url if arg is None else arg for arg in args]]) == 0
        return json.loads(out.getvalue())
    try:
        url = f"{base}/{page.name}"
        return json.loads(run(command, *[url if arg is None else arg for arg in args]).stdout)
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------- Bucket A: motion.css + 4 DOM diagnostics
def test_motion_css_tokens_and_diagnose_clean(tmp_path):
    css = (ROOT / "skill/cards/motion.css").read_text(encoding="utf-8")
    for token in ("--p-ease-out", "--p-ease-move", "--prism-spring", "--prism-snap",
                  "scale(0.97)", "@media (hover: hover)", "overscroll-behavior: contain",
                  "scroll-snap-type", ".p-no-transition", "prefers-reduced-motion: no-preference"):
        assert token in css, token
    page = write_page(tmp_path,
                      "<main data-enter><button data-press onclick='this.dataset.on=1'>Act</button>"
                      "<dialog open style='height:80px;overflow-y:auto'><div style='height:200px'>Body</div></dialog></main>",
                      css)
    rep = json.loads(run("diagnose", page, "--viewports", "800x500").stdout)
    found = findings_map(rep)
    assert "D-motion" not in found and "D-transition-all" not in found and "D-overlay-overscroll" not in found


def test_font_fallback_allows_three_os_cjk_stack_and_flags_missing_faces(tmp_path):
    # 3-OS CJK fallback stack where first face may not be installed locally must NOT false-positive.
    good = write_page(tmp_path, "<h1>季度复盘 Q3</h1><p>核心指标稳步提升 12%</p>",
                      'body{font-family:"NonExistentFirstFace","PingFang SC","Microsoft YaHei","Noto Sans CJK SC","Helvetica Neue",Arial,sans-serif}',
                      name="cjk_ok.html")
    rep_ok = json.loads(run("diagnose", good, "--viewports", "800x400").stdout)
    assert "D-font-fallback" not in findings_map(rep_ok)

    # Generic-only stack also must NOT false-positive on D-font-fallback.
    generic = write_page(tmp_path, "<p>Plain text 123</p>", "body{font-family:sans-serif}", name="generic.html")
    assert "D-font-fallback" not in findings_map(json.loads(run("diagnose", generic, "--viewports", "800x400").stdout))

    # Totally nonexistent custom stack MUST trigger D-font-fallback (waivable major, not B-*).
    bad = write_page(tmp_path, "<p>Broken custom webfont 永国 01</p>",
                     'body{font-family:"PrismGhostFontNeverInstalled999",sans-serif}', name="bad_font.html")
    rep_bad = json.loads(run("diagnose", bad, "--viewports", "800x400").stdout)
    assert rep_bad["all_passed"]
    f = findings_map(rep_bad)["D-font-fallback"]
    assert (f["severity"], f["waivable"]) == ("major", True) and "PrismGhostFontNeverInstalled999" in f["measured"]

    # Broken @font-face src triggers document.fonts error even with a valid fallback.
    err_face = write_page(tmp_path, "<p>Webfont error sample 永国</p>",
                          '@font-face{font-family:"BrokenFace";src:url("missing-font-file.woff2") format("woff2")}'
                          'body{font-family:"BrokenFace","PingFang SC","Helvetica Neue",Arial,sans-serif}',
                          name="err_face.html")
    rep_err = json.loads(run("diagnose", err_face, "--viewports", "800x400").stdout)
    assert "D-font-fallback" in findings_map(rep_err)

    # Waivable & explainable.
    waived = json.loads(run("diagnose", bad, "--viewports", "800x400",
                            "--waive", "D-font-fallback:offline test environment").stdout)
    assert "D-font-fallback" not in findings_map(waived)
    exp = json.loads(run("lookup", "--explain", "D-font-fallback").stdout)
    assert exp["kind"] == "diagnostic" and exp["severity"] == "major" and exp["waivable"]


def test_placeholder_box_flags_grey_media_slot_and_exempts_dashed_and_aria_hidden(tmp_path):
    body = (
        '<div id="bad-slot" class="hero-image" style="width:240px;height:140px;background:#E5E7EB"></div>'
        '<div id="recessed-slot" class="hero-image" style="width:240px;height:140px;background:#EEF1F4;border:1px dashed #94A3B8"></div>'
        '<div id="decor-plate" class="hero-cover" aria-hidden="true" style="width:240px;height:140px;background:#D1D5DB"></div>'
        '<div id="real-svg" class="device-screen" style="width:240px;height:140px;background:#E5E7EB">'
        '<svg width="40" height="40"><rect width="40" height="40" fill="#0F766E"/></svg></div>'
        '<div id="gradient-hero" class="hero-cover" style="width:240px;height:140px;background:linear-gradient(#DDD,#BBB)"></div>'
    )
    page = write_page(tmp_path, body, name="placeholder.html")
    rep = json.loads(run("diagnose", page, "--viewports", "800x600").stdout)
    assert rep["all_passed"]  # waivable major, NOT a hard boundary B-assets
    f = findings_map(rep)["D-placeholder-box"]
    assert (f["severity"], f["waivable"]) == ("major", True)
    assert "#bad-slot" in f["measured"]
    for exempt in ("#recessed-slot", "#decor-plate", "#real-svg", "#gradient-hero"):
        assert exempt not in f["measured"]

    # Confirm clean when only dashed & aria-hidden boxes exist.
    clean = write_page(tmp_path,
                       '<div class="hero-image" style="width:200px;height:120px;background:#EEF1F4;border:1px dashed #94A3B8"></div>'
                       '<div class="photo-box" aria-hidden="true" style="width:200px;height:120px;background:#D1D5DB"></div>',
                       name="placeholder_clean.html")
    assert "D-placeholder-box" not in findings_map(json.loads(run("diagnose", clean, "--viewports", "800x400").stdout))


def test_transition_all_requires_positive_duration(tmp_path):
    clean = write_page(tmp_path, "<div class='zero'>Zero</div><div class='none'>None</div><div class='ok'>Ok</div>",
                       ".zero{transition:all 0s}.none{transition:none}.ok{transition:transform 150ms ease,opacity 150ms}",
                       name="trans_ok.html")
    assert "D-transition-all" not in findings_map(json.loads(run("diagnose", clean, "--viewports", "800x400").stdout))

    bad = write_page(tmp_path, "<div class='card'>Bad</div><span id='inline-bad' style='transition:all 200ms ease'>In</span>",
                     ".card{transition:all 0.25s ease-out}", name="trans_bad.html")
    f = findings_map(json.loads(run("diagnose", bad, "--viewports", "800x400").stdout))["D-transition-all"]
    assert (f["severity"], f["waivable"]) == ("minor", True)
    assert ".card" in f["measured"] and "#inline-bad" in f["measured"]


def test_overlay_overscroll_live_only_and_contain_clears(tmp_path):
    body = ('<dialog id="bad-dlg" open style="width:240px;height:80px;overflow-y:auto"><div style="height:240px">Long</div></dialog>'
            '<aside id="good-aside" style="width:240px;height:80px;overflow-y:auto;overscroll-behavior:contain">'
            '<div style="height:240px">Contained</div></aside>'
            '<div class="drawer" id="static-drawer" style="width:240px;height:80px;overflow-y:auto">Short</div>')
    page = write_page(tmp_path, body, name="overlay.html")
    live = json.loads(run("diagnose", page, "--axes", "medium=live", "--viewports", "800x400").stdout)
    f = findings_map(live)["D-overlay-overscroll"]
    assert (f["severity"], f["waivable"]) == ("minor", True)
    assert "#bad-dlg" in f["measured"] and "#good-aside" not in f["measured"] and "#static-drawer" not in f["measured"]

    # Static / print media must NOT fire D-overlay-overscroll.
    for medium in ("static", "print", "projector"):
        rep = json.loads(run("diagnose", page, "--axes", f"medium={medium}", "--viewports", "800x400").stdout)
        assert "D-overlay-overscroll" not in findings_map(rep)


# ---------------------------------------------------------------- Bucket B.1: palette --from <img|url> & deconstruct
def make_sample_png(path):
    im = Image.new("RGB", (300, 200), (244, 245, 240))
    for x in range(20, 140):
        for y in range(20, 180):
            im.putpixel((x, y), (15, 118, 110))   # #0F766E teal
    for x in range(160, 280):
        for y in range(20, 180):
            im.putpixel((x, y), (217, 119, 6))    # #D97706 amber
    im.save(path, format="PNG")
    return path


def test_palette_from_image_fast_oklab_kmeans_and_remaster(tmp_path):
    img = make_sample_png(tmp_path / "ref.png")
    t0 = time.perf_counter()
    pal1 = color.image_oklab_palette(img)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    pal2 = color.image_oklab_palette(img)
    assert pal1 == pal2  # deterministic
    assert elapsed_ms < 50.0  # pure Pillow OKLab k-means (typically <10ms)

    out, swatch = tmp_path / "pal.json", tmp_path / "swatch.html"
    run("palette", "--from", img, "--swatch", swatch, "--out", out)
    res = json.loads(out.read_text())
    assert res["mode"] == "remaster" and res["source_palette"]["source_kind"] == "image"
    assert res["k"] == 2 and len(res["schemes"]) == 3
    for s in res["schemes"]:
        for hue in s["hues"]:
            assert min(color.contrast(hue["hex"], s["ground"]), color.contrast(hue["hex"], s["surface"])) >= 4.5
    assert swatch.exists() and "ref.png" in swatch.read_text(encoding="utf-8")


def test_palette_from_url_consent_canvas_fallback_and_untrusted_tag(tmp_path):
    page = tmp_path / "index.html"
    page.write_text("""<!doctype html><html><head><style>
      body{margin:0;background:#F8FAFC}
      #cookie-banner{position:fixed;inset:0;background:#111;color:#FFF;z-index:99}
      canvas{display:block;width:1000px;height:600px}
    </style></head><body>
      <div id="cookie-banner"><button id="accept">Accept</button></div>
      <canvas id="c" width="1000" height="600"></canvas>
      <script>
        document.getElementById('accept').onclick = () => document.getElementById('cookie-banner').remove();
        const ctx = document.getElementById('c').getContext('2d');
        ctx.fillStyle = '#0F766E'; ctx.fillRect(0, 0, 500, 600);
        ctx.fillStyle = '#C2410C'; ctx.fillRect(500, 0, 500, 600);
      </script>
    </body></html>""", encoding="utf-8")
    res = run_url_fixture(page, "palette", "--from", None)
    src = res["source_palette"]
    assert res["mode"] == "remaster" and src["source_kind"] == "url"
    assert src["untrusted_source_data"] is True
    assert src["drawn_ratio"] >= 0.15 and src["pixel_fallback"] is True
    assert len(src["extracted"]) >= 2 and len(res["schemes"]) == 3


def test_deconstruct_image_grid_pick_and_alias_guard(tmp_path):
    img = make_sample_png(tmp_path / "shot.png")
    grid = tmp_path / "shot_grid.png"
    res = json.loads(run("deconstruct", img, "--grid", grid, "--pick", "80,100", "--pick", "220,100").stdout)
    assert res["kind"] == "image" and (res["width"], res["height"]) == (300, 200)
    assert len(res["palette_oklch"]) >= 3 and Path(res["grid"]).exists()
    assert res["picks"][0]["hex"] == "#0F766E" and res["picks"][1]["hex"] == "#D97706"
    # Verify grid PNG has magenta overlay pixels (#C0007F -> ~(192, 0, 127))
    with Image.open(grid) as gm:
        assert gm.size == (300, 200)
        px = gm.getpixel((20, 0))
        assert px[0] > 140 and px[1] < 90 and px[2] > 90, px

    # Out-of-bounds and malformed --pick rejected.
    assert "out of bounds" in run("deconstruct", img, "--pick", "999,10", code=2).stderr
    assert "--pick expects" in run("deconstruct", img, "--pick", "abc", code=2).stderr

    # refuse_aliased_outputs must protect against --grid aliasing input or --out (incl. case variant).
    assert "refusing to overwrite" in run("deconstruct", img, "--grid", img, code=2).stderr
    assert "refusing to overwrite" in run("deconstruct", img, "--grid", tmp_path / "Out.png",
                                          "--out", tmp_path / "out.PNG", code=2).stderr


def test_deconstruct_html_and_url_taste_dna_keyframes_hover_and_grid(tmp_path):
    page = tmp_path / "taste.html"
    page.write_text("""<!doctype html><html><head><style>
      body{margin:0;background:#F4F5F0;color:#111318;font:16px/1.5 -apple-system,sans-serif}
      @keyframes livePulse{from{opacity:.9}to{opacity:1}}
      @keyframes deadSpin{from{transform:rotate(0)}to{transform:rotate(360deg)}}
      .badge{animation:livePulse 1s ease;border-radius:8px;border:1px solid rgba(15,23,42,0.12);padding:8px}
      .cta{background:#0F766E;color:#FFFFFF;border:0;border-radius:6px;padding:12px 20px;transition:background-color 120ms ease}
      .cta:hover{background:#115E59}
    </style></head><body>
      <main style="padding:24px"><h1>Executive Brief</h1><p class="badge">Active signal</p>
      <button class="cta">Approve Plan</button></main>
    </body></html>""", encoding="utf-8")
    grid_html = tmp_path / "html_grid.png"
    res = json.loads(run("deconstruct", page, "--grid", grid_html, "--pick", "4,4").stdout)
    dna = res["taste_dna"]
    assert "livePulse" in dna["keyframes"]["used"] and "deadSpin" in dna["keyframes"]["unused"]
    assert dna["type_scale"] and dna["surface_tokens"]["radii_px"]
    assert any(h["changed"] for h in dna["hover_diffs"])
    assert dna["untrusted_source_data"] is True
    assert Path(res["grid"]).exists() and res["picks"][0]["hex"] == "#F4F5F0"

    ures = run_url_fixture(page, "deconstruct", None, "--pick", "4,4")
    assert ures["kind"] == "url" and ures["untrusted_source_data"] is True
    assert "livePulse" in ures["taste_dna"]["keyframes"]["used"]
    assert "deadSpin" in ures["taste_dna"]["keyframes"]["unused"]


def test_skill_md_v45_budget_and_commands():
    skill = ROOT / "skill/SKILL.md"
    assert skill.stat().st_size <= 12288
    content = skill.read_text(encoding="utf-8")
    for token in ("v4.5", "craft_directives", "--track", "--from <pptx|html|img|url>",
                  "deconstruct", "--grid", "--pick", "D-font-fallback", "D-placeholder-box",
                  "D-transition-all", "D-overlay-overscroll"):
        assert token in content, token
