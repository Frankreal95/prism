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
        names = {"--p-bg", "--p-ground", "--p-surface", "--p-ink", "--p-muted", "--p-line"}
        names |= {f"--p-c{i}{suffix}" for i in range(1, k + 1) for suffix in ("", "-tint", "-fill-ink", "-vivid", "-vivid-ink", "-graphic")} | {"--p-focal"}
        names |= {"--p-action", "--p-action-ink", "--p-action-hover", "--p-action-active", "--p-focus-ring",
                  "--p-disabled-bg", "--p-disabled-ink", "--p-shadow-sm", "--p-shadow-md"}
        assert set(s["css_vars"]) == names
        assert s["css_vars"]["--p-ground"] == s["ground"] and s["css_vars"]["--p-c1"] == s["hues"][0]["hex"]
        assert s["css_vars"]["--p-focal"] == s["focal"]
        assert all(s["css_vars"][f"--p-{h['role']}-fill-ink"] == h["on_fill"] for h in s["hues"])


def test_wcag_grayscale_cvd_and_slop_guarantees():
    for intent, axes, k, result in all_schemes():
        for s in result["schemes"]:
            where = f"{intent}/{axes}/{k}/{s['id']}"
            g, surf = s["ground"], s["surface"]
            assert min(color.contrast(s["css_vars"]["--p-focus-ring"], bg) for bg in (g, surf)) >= 3, where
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
        assert a["ground"] == "#FFFFFF" and b["ground"] not in ("#FFFFFF", a["surface"])
        for s in (a, b, c):  # P2-5: every unbranded light scheme, on its ground and its surface
            if s["polarity"] == "light":
                assert not any(ledger.default_palette({"headline_serif": True, "bg_hex": g,
                                                       "accent_hexes": [h["hex"] for h in s["hues"]]})
                               for g in (s["ground"], s["surface"])), (intent, axes, k, s["id"])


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
                                         ({"palette_k": 4}, False),
                                         ({"palette": {"k": 4, "hues": [{"role": f"c{i}", "hex": h} for i, h in
                                                                    enumerate(("#B95700", "#008039", "#006785", "#8F105C"), 1)]}},
                                          False)])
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


# ---------------------------------------------------------------- regressions from the 0419885 adversarial review
def palette_raw(*args, cwd=None):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), "palette", *map(str, args)], capture_output=True,
                          timeout=60, cwd=cwd)


def test_p0_1_aliased_brief_swatch_and_out_are_refused_before_any_write(tmp_path):
    brief = tmp_path / "b.json"
    brief.write_text(json.dumps({"reader": json.loads(REASON), "axes": {"task": "decide"}}))
    card = tmp_path / "card.html"
    card.write_bytes(b"<p>keep me</p>")
    (tmp_path / "sub").mkdir()
    link = tmp_path / "link.html"
    link.symlink_to(card)
    before = {p: p.read_bytes() for p in (brief, card)}
    for args, cwd in [(("--brief", brief, "--swatch", brief), None),
                      (("--brief", brief, "--out", brief), None),
                      (("--swatch", card, "--out", card), None),
                      (("--swatch", "card.html", "--out", "sub/../card.html"), tmp_path),
                      (("--swatch", card, "--out", link), None),
                      (("--brief", "sub/../b.json", "--swatch", "./b.json"), tmp_path)]:
        proc = palette_raw(*args, cwd=cwd)
        assert proc.returncode == 2 and b"refusing to overwrite" in proc.stderr, (args, proc.stderr)
        assert {p: p.read_bytes() for p in (brief, card)} == before, args
    assert link.is_symlink() and not (tmp_path / "sub" / "card.html").exists()
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "diagnose", card, "--out", link], capture_output=True, timeout=60)
    assert proc.returncode == 2 and card.read_bytes() == before[card]
    ok = palette_raw("--brief", brief, "--swatch", tmp_path / "s.html", "--out", tmp_path / "p.json")
    assert ok.returncode == 0 and (tmp_path / "s.html").exists() and json.loads((tmp_path / "p.json").read_text())["schemes"]


def test_p0_1_case_only_output_aliases_are_refused_before_either_exists(tmp_path):
    # On case-insensitive APFS/NTFS these two names are one file; neither exists yet, so samefile cannot help.
    proc = palette_raw("--swatch", "Color-Proof.html", "--out", "color-proof.HTML", cwd=tmp_path)
    assert proc.returncode == 2 and b"refusing to overwrite" in proc.stderr, proc.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("palette_field", [
    {"hues": [None] * 8}, {}, {"hues": []}, {"hues": [{}, {}, {}]}, {"hues": [{"hex": "#B95700"}]},
    {"hues": [{"hex": "#B95700"}, {"hex": "teal"}]}, {"k": 3, "hues": [{"hex": "#B95700"}, {"hex": "#006785"}]},
    {"hues": [{"hex": "#B95700"}, {"hex": "#006785"}]},  # roles are required
    {"hues": [{"role": False, "hex": "#FF0000"}] * 4}, {"hues": [{"role": " ", "hex": "#B95700"}, {"role": "c2", "hex": "#006785"}]},
    {"hues": [{"role": "c1", "hex": "#B95700"}, {"role": "c1", "hex": "#006785"}]}])
def test_p1_1_invalid_palette_hues_are_rejected(tmp_path, palette_field):
    page = tmp_path / "p.html"
    page.write_text("<h1>x</h1>")
    brief = tmp_path / "brief.json"
    brief.write_text(json.dumps({"reader": json.loads(REASON), "palette": palette_field}))
    assert b"palette" in run("diagnose", page, "--brief", brief, code=2).stderr
    assert b"palette" in run("palette", "--brief", brief, code=2).stderr


def test_p1_1_brief_normalises_one_palette_k(tmp_path):
    hues = [{"role": "c1", "hex": "#B95700"}, {"role": "c2", "hex": "#006785"}, {"role": "c3", "hex": "#8F105C"}]
    brief = tmp_path / "brief.json"
    for extra, expected in [({"palette": {"k": 3, "hues": hues}}, 3), ({"palette_k": 3, "palette": {"hues": hues}}, 3),
                            ({"palette_k": 4}, 4), ({}, None)]:
        brief.write_text(json.dumps({"reader": json.loads(REASON), **extra}))
        assert engine.read_brief(brief).get("palette_k") == expected
    for bad in ({"palette_k": 2, "palette": {"hues": hues}}, {"palette_k": True}):
        brief.write_text(json.dumps({"reader": json.loads(REASON), **bad}))
        with pytest.raises(ValueError, match="palette"):
            engine.read_brief(brief)


def test_p1_2_repel_clears_every_recent_hue_or_says_it_could_not():
    recent = [{"palette": [{"rgb": rgb, "share": 1}], "bg_class": "neutral"}
              for rgb in ([171, 109, 166], [160, 131, 42], [0, 151, 170])]
    result = color.generate("AI 6", recent=recent)
    hues = [color.entry_hue(e) for e in recent]
    assert result["ledger"]["recent_hues"] == [330, 90, 210] and result["ledger"]["repelled"]
    h0 = color.repel(color.unslop(color.THEMES[7]["hue"]), recent, color.seed_hue("AI 6|k=2", {})[2], True)[0]
    assert all(color.hue_gap(h, h0) > color.REPEL_WINDOW for h in hues)
    assert all(color.hue_gap(h, result["h0"]) > color.REPEL_WINDOW - .05 for h in hues)  # h0 is reported to 0.1°
    assert not color.SLOP_BAND[0] - color.SLOP_CLEARANCE < h0 < color.SLOP_BAND[1] + color.SLOP_CLEARANCE
    full = [{"palette": [{"rgb": list(color.hex_rgb(color.oklch_hex(.6, .12, h))), "share": 1}], "bg_class": "neutral"}
            for h in range(0, 360, 40)]
    h_full, info = color.repel(100., full, bytes(8), False)
    assert h_full == 100. and not info["repelled"] and "seed kept" in info["reasons"][-1]


def test_p1_3_generator_and_d_default_violet_share_one_predicate(tmp_path):
    assert color.default_violet("#6D49A2") and not color.default_violet("#2CA02C") and not color.default_violet("#7A7484")
    for intent, axes, k, result in all_schemes():
        for s in result["schemes"]:
            assert not [v for v in s["css_vars"].values()
                        if isinstance(v, str) and v.startswith("#") and color.default_violet(v)], (intent, axes, k, s["id"])
    result = color.generate("新闻", {"medium": "static"}, k=2)
    for s in result["schemes"]:
        assert "#6D49A2" not in s["css_vars"].values()
        blocks = "".join(f'<div style="background:{h["hex"]};width:{h["share"] * 4}px"></div>' for h in s["hues"])
        tints = "".join(f'<div style="background:{h["tint"]}"></div>' for h in s["hues"])
        page = tmp_path / f"scheme-{s['id']}.html"
        page.write_text(f"""<!doctype html><style>body{{margin:0;background:{s['ground']};color:{s['ink']};font:18px Arial}}
main{{padding:48px 96px}}h1{{font:600 40px Georgia,serif;margin:0 0 16px}}.row{{display:flex;gap:24px}}
.row div{{height:160px;flex:none}}.tints div{{width:200px;height:60px}}</style><main><h1>Field report</h1>
<p>Each block is one series.</p><div class="row">{blocks}</div><div class="row tints">{tints}</div></main>""")
        found = json.loads(run("diagnose", page, "--axes", "medium=static", "--viewports", "1440x900").stdout)
        ids = {f["id"] for f in found["findings"]}
        assert "D-default-violet" not in ids and "R-claude-default" not in ids, (s["id"], found["findings"])


def displayed_dichromat(value, kind):
    """Independent re-derivation: project, clip to [0, 1], quantise to 8-bit sRGB, then OKLab."""
    linear = [color._decode(c / 255) for c in color.hex_rgb(value)]
    rows = color.CVD[kind]
    out = []
    for row in rows:
        v = min(max(sum(w * c for w, c in zip(row, linear)), 0.), 1.)
        out.append(color._decode(round(color._encode(v) * 255) / 255))
    return ledger.oklab([round(color._encode(c) * 255) for c in out])


@pytest.mark.parametrize("kwargs", [{"anchor": "#BC662D", "k": 4}, {"intent": "能源", "axes": {"medium": "print"}, "k": 4}])
def test_p1_4_cvd_separation_holds_after_srgb_clip_and_quantise(kwargs):
    assert color.simulate("#B95700", "deuteranopia") == pytest.approx(displayed_dichromat("#B95700", "deuteranopia"), abs=1e-6)
    for s in color.generate(**kwargs)["schemes"]:
        hexes = [h["hex"] for h in s["hues"]]
        for i in range(len(hexes)):
            for j in range(i + 1, len(hexes)):
                for kind in color.CVD:
                    d = math.dist(displayed_dichromat(hexes[i], kind), displayed_dichromat(hexes[j], kind))
                    assert d >= .06, (s["id"], hexes[i], hexes[j], kind, d)


def swatch_for(tmp_path, *args):
    out, swatch = tmp_path / "palettes.json", tmp_path / "swatch.html"
    run("palette", *args, "--swatch", swatch, "--out", out)
    return json.loads(out.read_text()), swatch


def test_p1_5_swatch_chart_colours_bind_to_variables_and_follow_a_swap(tmp_path):
    import re
    result, swatch = swatch_for(tmp_path, "--intent", "四家云厂商竞品对比", "--axes", "task=decide")
    page = swatch.read_text()
    svgs = re.findall(r"<svg.*?</svg>", page, re.S)
    assert len(svgs) == 3
    for svg in svgs:
        assert not re.search(r"#[0-9A-Fa-f]{6}", svg), svg[:200]
        assert "var(--p-c1)" in svg and "var(--p-focal)" in svg and "var(--p-ink)" in svg
    for ratio in re.findall(r'<div class="ratio".*?</div>', page, re.S):
        assert not re.search(r"#[0-9A-Fa-f]{6}", ratio) and "var(--p-c1)" in ratio
    assert 'class="tag focal" style="background:var(--p-focal);color:var(--p-c' in page
    from playwright.sync_api import sync_playwright
    a, b = result["schemes"][:2]
    with sync_playwright() as pw:
        browser = engine.launch_chromium(pw)
        try:
            tab = browser.new_page()
            tab.goto(swatch.as_uri())
            style = ";".join(f"{k}:{v}" for k, v in b["css_vars"].items())
            colours = tab.evaluate("""style => {
                const plan = document.querySelector('.plan'); plan.setAttribute('style', style);
                const get = (sel, prop) => getComputedStyle(plan.querySelector(sel))[prop];
                return {bar: get('rect[data-series="c1"]', 'fill'), last: get('rect[data-series="c4"]', 'fill'),
                        focal: get('circle.focal', 'fill'), ratio: get('.ratio span', 'backgroundColor'),
                        tag: get('.tag.focal', 'backgroundColor')};
            }""", style)
        finally:
            browser.close()
    rgb = lambda value: "rgb({}, {}, {})".format(*color.hex_rgb(value))
    assert colours == {"bar": rgb(b["hues"][0]["hex"]), "last": rgb(b["hues"][3]["hex"]), "focal": rgb(b["focal"]),
                       "ratio": rgb(b["hues"][0]["hex"]), "tag": rgb(b["focal"])}
    assert rgb(a["hues"][0]["hex"]) != colours["bar"]


def test_p1_6_first_screen_opacity_covers_h3_article_and_bottom_but_not_offscreen(tmp_path):
    path = tmp_path / "fade.html"
    path.write_text("""<!doctype html><style>body{margin:0;font:18px Arial,sans-serif;color:#111;background:#fff}
    .f{opacity:.8}#bottom{position:absolute;top:820px;left:40px;margin:0}#away{position:absolute;left:-3000px;top:40px;margin:0}
    </style><h3 id="sub" class="f">Quarter in review</h3><article><p id="lede" class="f">Revenue rose in every region.</p></article>
    <h2 id="away" class="f">Next slide</h2><h1 id="bottom" class="f">Bottom of the first screen</h1>""")
    result = json.loads(run("diagnose", path, "--axes", "medium=static", "--viewports", "1440x900", code=1).stdout)
    issues = result["boundary_checks"]["hidden_at_rest"]["issues"]
    assert sorted(issues) == ["#bottom", "#lede", "#sub"]
    path.write_text(path.read_text().replace(".f{opacity:.8}", ".f{opacity:1}"))
    assert json.loads(run("diagnose", path, "--axes", "medium=static", "--viewports", "1440x900").stdout)[
        "boundary_checks"]["hidden_at_rest"]["passed"]


def test_p2_1_k_priority_brief_palette_then_lists_then_text_then_axes():
    hues3 = {"hues": [{"hex": "#B95700"}, {"hex": "#006785"}, {"hex": "#8F105C"}]}
    two_way = {"reader": {"action": "两方案对比"}}
    first = color.generate("", {"task": "decide"}, {**two_way, "palette_k": 4})
    assert first["k"] == 4 and first["brief_hint"] == {"palette_k": 4} and first["k_basis"] == "brief.palette_k"
    assert color.generate("", {}, {**two_way, "palette": hues3})["k"] == 3
    assert color.generate("", {"task": "decide"}, {"competitors": ["a", "b", "c"]})["k"] == 3
    assert color.generate("", {"task": "learn"}, {"competitors": ["a", "b"]})["k"] == 2
    assert color.generate("", {}, {"options": list("abcdef")})["k"] == 4
    assert color.generate("", {}, {"palette_k": 4, "competitors": ["a", "b"]}, k=3)["k_basis"] == "set by --k"


@pytest.mark.parametrize("text,expected", [
    ("13家厂商", 4), ("10家厂商", 4), ("3 competitors", 3), ("page four of two plans", 2),
    ("version three: compare A vs B", 2), ("版本 2.4 个别功能对比", 2), ("第三阶段复盘", 2), ("2024年市场报告", 2),
    ("v4 release review", 2), ("十二家供应商", 4), ("两家银行", 2),
    ("seven-page comparison of two vendors", 2), ("page twenty-four of two plans", 2), ("十一家厂商", 4),
    ("section four of two plans", 2), ("二十三家厂商", 4), ("三家厂商", 3),
    ("compare twenty-four vendors", 4), ("four-vendor comparison", 4), ("three-pillar strategy", 3),
    ("a three-step review", 2), ("twenty-four-page review", 2)])
def test_p2_2_counts_need_whole_numbers_and_skip_page_version_ordinal(text, expected):
    assert color.infer_k(text, {"task": "decide"}, None)[0] == expected


@pytest.mark.parametrize("text,theme", [("医疗", "health"), ("气候", "environment"), ("医院", "health"),
                                        ("医院A", "health"), ("climate", "environment"), ("", "finance")])
def test_p2_3_subject_words_beat_axes(text, theme):
    axes = {"audience": "exec", "task": "decide"}
    assert color.seed_hue(text, axes)[0]["id"] == theme
    assert color.generate(text, axes)["seed"]["theme"] == theme  # the CLI seeds with "<text>|k=<k>"


def test_p2_4_entry_hue_skips_the_ledger_ground():
    from PIL import Image
    image = Image.new("RGB", (100, 100), "#006699")
    image.paste(Image.new("RGB", (10, 10), "#FF7700"), (0, 0))
    entry = ledger.fingerprint_pixels(image, {"ground": None})
    assert entry["bg_hex"] == "#006699" and entry["palette"][0]["rgb"] == [0, 102, 153]
    assert color.hue_gap(color.entry_hue(entry), color.hex_oklch("#FF7700")[2]) < 1
    legacy = {k: v for k, v in entry.items() if k != "bg_hex"}
    assert color.hue_gap(color.entry_hue(legacy), color.hex_oklch("#006699")[2]) < 1


def test_p2_5_light_scheme_a_with_serif_avoids_r_claude_default():
    a = color.generate("新闻", {"medium": "static"}, k=2)["schemes"][0]
    for ground in (a["ground"], a["surface"]):
        assert not ledger.default_palette({"headline_serif": True, "bg_hex": ground,
                                           "accent_hexes": [h["hex"] for h in a["hues"]]})


def test_p2_6_gamut_map_takes_the_first_interval_from_the_neutral_axis():
    L, h = .452, 264.06
    inside = lambda c: color._in_gamut(color.oklab_linear(L, c * math.cos(math.radians(h)), c * math.sin(math.radians(h))))
    assert inside(.26) and not inside(.29) and inside(.313)  # the boundary is not monotonic along this ray
    assert color.oklch_hex(L, .313, h) == "#0000FF"           # in-gamut requests are kept
    mapped = [color.oklch_hex(L, c, h) for c in (.29, .315, .4, .417, .5005, .6, .626)]  # bisection alone jumped at .417
    assert len(set(mapped)) == 1                              # every overshoot lands on the same first-interval edge
    chroma = color.hex_oklch(mapped[0])[1]
    assert .26 <= chroma < .28 and color.hue_gap(color.hex_oklch(mapped[0])[2], h) < 1


def test_p2_6_gamut_map_finds_a_first_gap_narrower_than_any_sampling_step():
    L, h = .4, 264.201
    inside = lambda c: color._in_gamut(color.oklab_linear(L, c * math.cos(math.radians(h)), c * math.sin(math.radians(h))))
    assert inside(.25) and not inside(.255) and inside(.26)  # first out-of-gamut gap is ~0.0088 wide
    assert color.oklch_hex(L, .277, h) == "#001ECB"          # the 0.01-step scan stepped over it and returned #0200D9
    assert color.oklch_hex(L, .2555, h) == "#001ECB"


def test_p2_7_p2_8_swatch_has_no_reflex_or_boundary_findings_and_markers_sit_on_bars(tmp_path):
    import re
    result, swatch = swatch_for(tmp_path, "--intent", "四家云厂商竞品对比", "--axes", "task=decide")
    page = swatch.read_text()
    assert 'class="card"' not in page and 'class="rec"' not in page and "推荐" in page
    assert not re.search(r"\s·\s[^<]*\s·\s", page.split("<body>")[1])
    for x in result["schemes"][0]["hues"]:
        assert f'background:{x["tint"]}' not in page.split("<body>")[1]
    for svg in re.findall(r"<svg.*?</svg>", page, re.S):
        bars = re.findall(r'<rect data-series="(c\d)" x="(\d+)" y="(\d+)" width="(\d+)"', svg)
        marks = re.findall(r'<text data-series="(c\d)" x="([\d.]+)" y="(\d+)"[^>]*>(.)</text>', svg)
        assert len(bars) == len(marks) == 12
        for (series, x, y, w), (m_series, mx, my, glyph) in zip(bars, marks):
            assert series == m_series and float(mx) == int(x) + int(w) / 2 and int(my) < int(y)
            assert glyph == color.MARKERS[int(series[1:]) - 1]
    found = json.loads(run("diagnose", swatch, "--axes", "medium=static", "--viewports", "1440x900").stdout)
    bad = [f["id"] for f in found["findings"] if f["id"].startswith(("B-", "R-"))]
    assert found["all_passed"] and not bad, bad


def test_p2_9_empty_anchor_is_a_format_error():
    assert b"#RRGGBB" in run("palette", "--anchor", "", code=2).stderr
    with pytest.raises(ValueError, match="#RRGGBB"):
        color.generate("新闻", anchor="")


def test_p3_review_prompt_scopes_the_five_ring_test_to_full_reports(tmp_path):
    (tmp_path / "delivery").mkdir()
    page = tmp_path / "delivery" / "cover.html"
    page.write_text("<style>body{margin:0;font:22px Arial,sans-serif}</style><h1>Cover</h1>")
    report = json.loads(run("inspect", page, "--out-dir", tmp_path / "review").stdout)
    line = next(l for l in Path(report["prompt"]).read_text().splitlines() if l.startswith("- `narrative` 的五环"))
    assert "Read / Operate" in line and "封面" in line and "不机械套用" in line
