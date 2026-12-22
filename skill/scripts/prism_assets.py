"""Bind photo provenance to the delivery surface and measure ink on its rendered backdrop."""
import json
import math
import re
import tempfile
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageChops


def _check_norm_rect(rect, label):
    if not isinstance(rect, list) or len(rect) != 4:
        raise ValueError(f"{label} must be a 4-element normalized [x0, y0, x1, y1] array")
    for val in rect:
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or not (0.0 <= float(val) <= 1.0):
            raise ValueError(f"{label} entries must be finite numbers in [0, 1]")
    if not (float(rect[0]) < float(rect[2]) and float(rect[1]) < float(rect[3])):
        raise ValueError(f"{label} must satisfy x0 < x1 and y0 < y1")


def read_manifest(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and data.get("pack_spec") is not None and not isinstance(data.get("pack_spec"), dict):
        raise ValueError("pack_spec must be a JSON object")
    entries = data.get("assets") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError("--assets requires an assets array")
    ids = set()
    for entry in entries:
        if not isinstance(entry, dict) or any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in ("id", "kind", "role")):
            raise ValueError("Each asset requires nonempty id, kind and role strings")
        if entry["id"] in ids or entry["kind"] not in ("licensed", "generated"):
            raise ValueError(f"Duplicate asset id or invalid kind for {entry['id']!r} (use licensed or generated)")
        for key in ("credit", "license", "caption", "notes", "selector", "caption_selector", "shape"):
            if key in entry and not isinstance(entry[key], str):
                raise ValueError(f"{entry['id']}.{key} must be text")
        for key in ("src", "shot"):
            if key in entry and (not isinstance(entry[key], str) or not entry[key].strip()):
                raise ValueError(f"{entry['id']}.{key} must be nonempty text")
        for key in ("subject_box", "safe_rect"):
            if key in entry:
                _check_norm_rect(entry[key], f"{entry['id']}.{key}")
        if "reference_assets" in entry:
            refs = entry["reference_assets"]
            if not isinstance(refs, list) or not all(isinstance(r, str) and r.strip() for r in refs):
                raise ValueError(f"{entry['id']}.reference_assets must be an array of nonempty strings")
        if "layers" in entry:
            layers = entry["layers"]
            if not isinstance(layers, list) or not all((isinstance(x, str) and x.strip()) or isinstance(x, dict) for x in layers):
                raise ValueError(f"{entry['id']}.layers must be an array of nonempty strings or objects")
        if "real_person" in entry and not isinstance(entry["real_person"], bool):
            raise ValueError("real_person must be true or false")
        ids.add(entry["id"])
    return entries


def provenance(assets, bindings, pictures):
    issues = [{"id": p["id"], "issue": "unlisted_asset"} for p in pictures if not p["bound"]]
    for asset, bound in zip(assets, bindings):
        def fail(reason):
            issues.append({"id": asset["id"], "issue": reason})
        if "problem" in bound:
            fail(bound["problem"])
            continue
        text = " ".join(bound["text"].split())
        if asset["role"] == "evidence":
            if not asset.get("license", "").strip():
                fail("missing_license")
            credit = " ".join(asset.get("credit", "").split())
            if not credit or credit not in text:
                fail("missing_visible_credit")
        if asset["kind"] == "generated":
            if asset["role"] == "evidence":
                fail("generated_evidence")
            if asset.get("real_person") is True:
                fail("generated_real_person")
            caption = " ".join(asset.get("caption", "").split())
            if asset["role"] == "stage":
                trace = " ".join(
                    " ".join(v.split())
                    for v in (caption, asset.get("notes", ""), asset.get("credit", ""), bound.get("notes", ""))
                    if isinstance(v, str) and v.strip()
                )
                if not re.search(r"示意|\billustration\b", trace, re.I):
                    fail("missing_stage_provenance_note")
            elif not re.search(r"示意|\billustration\b", caption, re.I) or caption not in text:
                fail("missing_visible_illustration_caption")
    return issues


def intersections(a, b):
    rect = [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
    return rect if rect[2] > rect[0] and rect[3] > rect[1] else None


def read_ink(probes, region, opacity, contrast_ratio):
    """Black/white probes identify glyph cores, even for white lettering on white pixels."""
    actual, ground, black, white = probes
    bounds = intersections(region, (0, 0, actual.width, actual.height))
    if not bounds or opacity <= 0:
        return None
    box = (math.floor(bounds[0]), math.floor(bounds[1]), math.ceil(bounds[2]), math.ceil(bounds[3]))
    crops = [im.crop(box) for im in (actual, ground, black, white)]
    peak = max(high for _, high in ImageChops.difference(crops[3], crops[2]).getextrema())
    if not peak:
        return None
    threshold = min(.76, .85 * peak / (255 * opacity))
    patches = [im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata() for im in crops]
    worst = None
    for pixel, bg, dark, light in zip(*patches):
        coverage = max(w-b for w, b in zip(light, dark)) / (255 * opacity)
        if coverage < threshold:
            continue  # Ignore antialiased edges and pixels where no glyph was painted.
        fg = tuple(max(0, min(255, round(b+(v-b)/min(coverage, 1)))) for v,b in zip(pixel, bg))
        ratio = contrast_ratio("#"+bytes(fg).hex(), "#"+bytes(bg).hex())
        if worst is None or ratio < worst:
            worst = ratio
    return worst


def _is_large_text(font_pt, bold=False):
    if font_pt is None:
        return False
    return font_pt >= 24 or (bool(bold) and font_pt >= 18)


def contrast_floor(font_pt=None, bold=False, runs=None):
    """WCAG overlay floor: large text (font_pt >= 24 or bold >= 18pt) uses 3.0:1; body text uses 4.5:1."""
    if runs:
        return 3.0 if all(_is_large_text(r.get("font_pt"), r.get("bold", False)) for r in runs) else 4.5
    return 3.0 if _is_large_text(font_pt, bold) else 4.5


def is_stage_exempt(slide, slide_full_rasters):
    """Keynote role='stage' 4-condition AND gate for exempting a full_slide_raster slide."""
    if len(slide_full_rasters) != 1:
        return False
    target_label = slide_full_rasters[0][0]
    stage_pics = [
        p for p in slide.get("asset_pictures", [])
        if p.get("full_slide") and p.get("bound") and p.get("role") == "stage"
        and p.get("label", f"{slide['slide']}/{p.get('shape')}") == target_label
    ]
    if len(stage_pics) != 1:
        return False
    native_fg = slide.get("native_shapes", 0) + slide.get("native_tables", 0) + slide.get("native_charts", 0)
    if native_fg < 2:
        return False
    txt = re.sub(r"\s+", "", slide.get("visible_text", ""))
    if len(txt) < 4 or re.fullmatch(r"[\d\s/.-]+", txt):
        return False
    return True


_RUN_TYPO_JS = r"""() => {
  const visible = e => e.checkVisibility({opacityProperty:true,visibilityProperty:true});
  const textVisible = e => visible(e) || (getComputedStyle(e).display==='contents' &&
    getComputedStyle(e).visibility==='visible' && e.parentElement && textVisible(e.parentElement));
  const out = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node, index = 0;
  while (node = walker.nextNode()) {
    const e = node.parentElement, text = node.textContent.trim();
    if (!text || !textVisible(e) || e.closest("script,style,template,defs,title,desc")) continue;
    const svg = !!e.closest("svg");
    if (svg && !e.closest("text")) continue;
    const range = document.createRange(); range.selectNodeContents(node);
    const boxes = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0);
    if (!boxes.length) continue;
    const ink = svg ? null : index++;
    const cs = getComputedStyle(e);
    const px = parseFloat(cs.fontSize) || 0;
    const w = parseFloat(cs.fontWeight);
    const bold = (!Number.isNaN(w) && w >= 700) || cs.fontWeight === "bold";
    out.push({index: ink, text, font_pt: Math.round(px * 0.75 * 10000) / 10000, bold});
  }
  return out;
}"""


def html_check(page, assets, contrast_ratio):
    scan = page.evaluate(Path(__file__).with_name("asset_scan.js").read_text(encoding="utf-8"), assets)
    issues = provenance(assets, scan["bindings"], scan["images"])
    overlays, replaced = [], set()
    if scan["runs"]:
        typo_by_index, svg_typo = {}, []
        if any("font_pt" not in run for run in scan["runs"]):
            for item in page.evaluate(_RUN_TYPO_JS):
                if item["index"] is not None:
                    typo_by_index[item["index"]] = item
                else:
                    svg_typo.append(item)
        def capture():
            with Image.open(BytesIO(page.screenshot(full_page=True, animations="disabled"))) as im:
                return im.convert("RGB")
        probes = [capture()]
        for ink in ("transparent", "black", "white"):
            mask = page.add_style_tag(content=f"*{{-webkit-text-fill-color:{ink}!important;text-shadow:none!important}}"
                                      f"svg text,svg tspan{{fill:{ink}!important;stroke:none!important}}")
            try:
                probes.append(capture())
            finally:
                mask.evaluate("node=>node.remove()")
        for run in scan["runs"]:
            if "font_pt" in run:
                font_pt, bold = run.get("font_pt"), bool(run.get("bold", False))
            elif run.get("index") is not None and run["index"] in typo_by_index:
                meta = typo_by_index[run["index"]]
                font_pt, bold = meta["font_pt"], meta["bold"]
            elif run.get("index") is None and svg_typo:
                match_idx = next((i for i, item in enumerate(svg_typo) if item["text"] == run["text"]), 0)
                meta = svg_typo.pop(match_idx)
                font_pt, bold = meta["font_pt"], meta["bold"]
            else:
                font_pt, bold = None, False
            minimum = contrast_floor(font_pt=font_pt, bold=bold)
            for picture in run["images"]:
                ratios = []
                for box in run["boxes"]:
                    region = intersections(box, picture["box"])
                    if region:
                        ratio = read_ink(probes, region, run["opacity"], contrast_ratio)
                        if ratio is not None:
                            ratios.append(ratio)
                if not ratios:
                    continue
                measured = {"id": picture["id"], "text": run["text"][:100], "ratio": round(min(ratios), 3), "minimum": minimum}
                overlays.append(measured)
                if min(ratios) < minimum:
                    issues.append({"issue": "overlay_contrast", **measured})
                if all(intersections(b, picture["box"]) == b for b in run["boxes"]):
                    replaced.add(run["index"])
    states = [{"scope": "document", "id": pic["id"], "instance": pic["instance"],
               "registered": pic["bound"], "status": "unverified" if pic["unverified"] else "observed"}
              for pic in scan["images"]]
    return {"passed": not issues, "checked": len(assets), "scope": "document",
            "issues": [dict(i, scope="document") for i in issues],
            "overlays": [dict(o, scope="document") for o in overlays], "states": states}, replaced


def recolor_pptx(source, target, ink):
    from lxml import etree
    ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    tag = lambda n: f"{{{ns}}}{n}"
    with ZipFile(source) as original, ZipFile(target, "w") as copy:
        for item in original.infolist():
            data = original.read(item)
            if re.fullmatch(r"ppt/(slides/slide|charts/chart)\d+\.xml", item.filename):
                root = etree.fromstring(data)
                for run in root.iter(tag("r"), tag("fld")):
                    pr = run.find(tag("rPr"))
                    if pr is None:
                        pr = etree.Element(tag("rPr"))
                        run.insert(0, pr)
                    for child in list(pr):
                        if etree.QName(child).localname in ("noFill","solidFill","gradFill","blipFill","pattFill","grpFill"):
                            pr.remove(child)
                    fill = etree.Element(tag("noFill" if ink == "transparent" else "solidFill"))
                    pr.insert(0, fill)
                    if ink != "transparent":
                        etree.SubElement(fill, tag("srgbClr"), val=ink)
                data = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
            copy.writestr(item, data)


def deck_check(path, assets, slides, contrast_ratio, render_pages):
    images = [p for slide in slides for p in slide["asset_pictures"]]
    bindings = []
    for asset in assets:
        matches = [p for p in images if p["shape"] == asset.get("shape", asset["id"]) and
                   p["slide"] == asset.get("slide", p["slide"])]
        if len(matches) != 1 or matches[0]["bound"]:
            bindings.append({"problem": "ambiguous_asset" if matches else "asset_not_found"})
        else:
            pic = matches[0]
            pic.update(bound=True, id=asset["id"], role=asset["role"])
            slide_data = next(s for s in slides if s["slide"] == pic["slide"])
            bindings.append({"text": slide_data["visible_text"], "notes": slide_data.get("notes", "")})
    issues = provenance(assets, bindings, images)
    overlays, covered = [], set()
    candidates = [(n, p, t, region) for n, s in enumerate(slides) for p in s["asset_pictures"]
                  for t in s["asset_text"] if t["order"] >= p["order"]
                  if (region := intersections(p["box"], t["box"]))]
    if candidates:
        with tempfile.TemporaryDirectory(prefix="prism-asset-") as tmp:
            probes = []
            for i, ink in enumerate((None, "transparent", "000000", "FFFFFF")):
                folder = Path(tmp) / str(i)
                folder.mkdir()
                source = path.resolve() if ink is None else folder / path.name
                if ink is not None:
                    recolor_pptx(path, source, ink)
                probes.append(render_pages(source, None, folder, None))
            for n, picture, run, region in candidates:
                pages = [v[n] for v in probes]
                w, h = pages[0].size
                ratio = read_ink(pages, [v*scale for v,scale in zip(region, (w,h,w,h))], 1, contrast_ratio)
                if ratio is not None:
                    minimum = contrast_floor(font_pt=run.get("font_pt"), bold=run.get("bold", False), runs=run.get("runs"))
                    entry = {"id": picture["id"], "slide": picture["slide"], "shape": run["shape"], "ratio": round(ratio, 3), "minimum": minimum}
                    overlays.append(entry)
                    if region == run["box"]:
                        covered.add(f"{picture['slide']}/{run['shape']}")
                    if ratio < minimum:
                        issues.append({"issue": "overlay_contrast", **entry})
    return {"passed": not issues, "checked": len(assets), "issues": issues, "overlays": overlays}, covered
