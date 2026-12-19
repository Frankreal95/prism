"""Cohesive Asset Pack: 7-part prompt compilation and pure-Pillow OKLab pixel checks."""
import json
import math
import re
import statistics
from pathlib import Path

try:
    import jsonschema
except ImportError:  # Optional fallback; explicit checks still enforce the contract.
    jsonschema = None

try:
    from prism_color import _decode as _srgb_to_linear, hex_oklab, hex_rgb, linear_oklab
except ImportError:  # Package import (skill.scripts.prism_lib.asset_pack)
    from ..prism_color import _decode as _srgb_to_linear, hex_oklab, hex_rgb, linear_oklab

SCHEMA_VERSION = 1
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "pack-spec.v1.schema.json"
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
PROVIDERS = ("host", "local-image", "licensed")

GROUND_GOOD = 0.018
GROUND_MINOR = 0.035
GROUND_MAJOR = 0.065
GROUND_SIDE_DEVIATION = 0.035
STRIP_RATIO = 0.05
TILE_TEXTURE_STD_MAX = 0.045
MIN_VALID_TILES = 2
MIN_VALID_PIXEL_RATIO = 0.15
ADEQUATE_TILES = 4
ADEQUATE_PIXEL_RATIO = 0.25

DRIFT_MINOR = 0.035
DRIFT_MAJOR = 0.060

SAFE_SPREAD_MIN = 0.18
SAFE_GRAD_THRESHOLD = 0.06
SAFE_HIGH_GRAD_RATIO = 0.12

SEAM_MIN_RUN_PX = 80
SEAM_DELTA_THRESHOLD = 0.035
SEAM_RATIO_THRESHOLD = 0.60
SEAM_OUTER_GROUND_TOL = 0.10
SEAM_OFFSET_START = 2
SEAM_OFFSET_END = 4

MAX_ANALYSIS_SIDE = 600
_DECODE_LUT = tuple(_srgb_to_linear(i / 255.0) for i in range(256))

PACK_RULES = {
    "D-pack-ground": (
        "asset_ground",
        "minor",
        "asset-cohesion",
        "Stage asset perimeter deviates from the declared pack_spec.ground color.",
        "Adjust lighting/backdrop or re-export the asset so outer border pixels match pack_spec.ground in OKLab.",
    ),
    "D-pack-drift": (
        "asset_drift",
        "minor",
        "asset-cohesion",
        "Stage assets within the same pack_spec drift apart in background tone.",
        "Re-grade or regenerate drifting stage shots against the hero reference ground.",
    ),
    "D-pack-safe-space": (
        "asset_safe_space",
        "minor",
        "composition",
        "The declared safe_rect for native typography contains high contrast and busy detail.",
        "Reposition the subject or widen clean studio negative space in safe_rect; verify overlay text with B-contrast.",
    ),
    "D-pack-seam": (
        "asset_seam",
        "minor",
        "asset-cohesion",
        "A visible rectangular seam separates the rendered image edge from the page ground.",
        "Remove unintended CSS filters/compression mismatches or align the container background with pack_spec.ground.",
    ),
}


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _is_finite_number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _validate_norm_rect(rect, label):
    if not isinstance(rect, list) or len(rect) != 4:
        raise ValueError(f"{label} must be a 4-element normalized [x0, y0, x1, y1] array")
    for val in rect:
        if not _is_finite_number(val) or not (0.0 <= float(val) <= 1.0):
            raise ValueError(f"{label} entries must be finite numbers in [0, 1]; got {val!r}")
    x0, y0, x1, y1 = (float(v) for v in rect)
    if not (x0 < x1 and y0 < y1):
        raise ValueError(f"{label} must satisfy x0 < x1 and y0 < y1; got {rect!r}")
    return (x0, y0, x1, y1)


def _validate_manifest_schema(raw):
    if jsonschema is None:
        return
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(raw), key=lambda e: list(e.absolute_path))
    if errors:
        err = errors[0]
        loc = ".".join(str(p) for p in err.absolute_path) or "$"
        raise ValueError(f"pack-spec schema error at {loc}: {err.message}")


def validate_manifest(raw, validate_schema=True):
    """Validate assets.json payload; preserves 100% compatibility when pack_spec is omitted."""
    if isinstance(raw, list):
        entries = raw
        pack_spec = None
    elif isinstance(raw, dict):
        entries = raw.get("assets")
        if not isinstance(entries, list):
            raise ValueError("--assets requires an assets array")
        pack_spec = raw.get("pack_spec")
        if pack_spec is not None and not isinstance(pack_spec, dict):
            raise ValueError("pack_spec must be a JSON object")
    else:
        raise ValueError("--assets requires a JSON object with an assets array or a JSON array")

    if pack_spec is not None:
        if validate_schema:
            _validate_manifest_schema(raw)
        sv = pack_spec.get("schema_version")
        if isinstance(sv, bool) or sv != SCHEMA_VERSION:
            raise ValueError(f"Unsupported pack_spec.schema_version: {sv!r} (expected {SCHEMA_VERSION})")
        if not _nonempty_str(pack_spec.get("id")):
            raise ValueError("pack_spec.id must be a nonempty string")
        ground = pack_spec.get("ground")
        if not isinstance(ground, str) or not HEX_COLOR_RE.fullmatch(ground.strip()):
            raise ValueError(f"pack_spec.ground must be #RRGGBB; got {ground!r}")
        if pack_spec.get("edge_mode") not in ("solid", "transparent"):
            raise ValueError(f"pack_spec.edge_mode must be 'solid' or 'transparent'; got {pack_spec.get('edge_mode')!r}")

    seen_ids = set()
    for entry in entries:
        if not isinstance(entry, dict) or any(not _nonempty_str(entry.get(k)) for k in ("id", "kind", "role")):
            raise ValueError("Each asset requires nonempty id, kind and role strings")
        aid = entry["id"]
        if aid in seen_ids or entry["kind"] not in ("licensed", "generated"):
            raise ValueError(f"Duplicate asset id or invalid kind for {aid!r} (use licensed or generated)")
        seen_ids.add(aid)
        if "subject_box" in entry:
            _validate_norm_rect(entry["subject_box"], f"{aid}.subject_box")
        if "safe_rect" in entry:
            _validate_norm_rect(entry["safe_rect"], f"{aid}.safe_rect")
        if "reference_assets" in entry:
            refs = entry["reference_assets"]
            if not isinstance(refs, list) or not all(_nonempty_str(r) for r in refs):
                raise ValueError(f"{aid}.reference_assets must be an array of nonempty strings")
        if "src" in entry and not _nonempty_str(entry["src"]):
            raise ValueError(f"{aid}.src must be a nonempty string")
        if "shot" in entry and not _nonempty_str(entry["shot"]):
            raise ValueError(f"{aid}.shot must be a nonempty string")
        if "layers" in entry:
            layers = entry["layers"]
            if not isinstance(layers, list) or not all(_nonempty_str(x) or isinstance(x, dict) for x in layers):
                raise ValueError(f"{aid}.layers must be an array of nonempty strings or objects")

    return {"pack_spec": pack_spec, "assets": entries}


def read_assets_bundle(path, validate_schema=True):
    """Read and validate assets.json, returning pack_spec, assets, and base_dir."""
    p = Path(path).resolve()
    raw = json.loads(p.read_text(encoding="utf-8-sig"))
    bundle = validate_manifest(raw, validate_schema=validate_schema)
    bundle["base_dir"] = p.parent
    return bundle


def _format_rect_pct(rect):
    x0, y0, x1, y1 = (round(float(v) * 100) for v in rect)
    return f"x {x0}%-{x1}%, y {y0}%-{y1}%"


def _is_dark_hex(hex_color):
    return hex_oklab(hex_color)[0] < 0.5


def compile_prompt(assets_path, asset_id, provider="host", supports_reference=None):
    """Compile a deterministic 7-segment studio generation prompt from pack_spec and asset shot metadata."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unsupported provider {provider!r}; expected one of {', '.join(PROVIDERS)}")
    bundle = read_assets_bundle(assets_path, validate_schema=True)
    pack_spec = bundle["pack_spec"]
    if pack_spec is None:
        raise ValueError("compile_prompt requires a top-level pack_spec object in assets.json")

    assets = bundle["assets"]
    by_id = {a["id"]: a for a in assets}
    if asset_id not in by_id:
        raise ValueError(f"Asset id {asset_id!r} not found in {assets_path}")
    asset = by_id[asset_id]

    reference_assets = list(asset.get("reference_assets") or [])
    for ref in reference_assets:
        if ref == asset_id:
            raise ValueError(f"Asset {asset_id!r} cannot reference itself in reference_assets")
        if ref not in by_id:
            raise ValueError(f"Asset {asset_id!r} references missing asset id {ref!r}")

    if supports_reference is None:
        # local-image defaults to text-only unless caller explicitly confirms reference support.
        has_ref_capability = (provider == "host") and bool(reference_assets)
    else:
        has_ref_capability = bool(supports_reference) and bool(reference_assets)

    ground = pack_spec["ground"].strip().upper()
    edge_mode = pack_spec["edge_mode"]
    pack_id = pack_spec["id"].strip()

    # 1. [IDENTITY LOCK]
    identity_desc = (pack_spec.get("identity") or f"Consistent hero subject for studio pack '{pack_id}'.").strip()
    if has_ref_capability:
        ref_line = (
            f" Match the exact silhouette, proportions, and structural seams of supplied reference asset(s): "
            f"{', '.join(reference_assets)}."
        )
    elif reference_assets:
        ref_line = (
            f" Derived target referencing {', '.join(reference_assets)}, "
            f"but current provider lacks reference-image conditioning; verify structural identity manually."
        )
    else:
        ref_line = " Establish the primary identity anchor with crisp, repeatable geometry."
    identity_lock_text = f"{identity_desc}{ref_line}"

    # 2. [MATERIAL LOCK]
    materials = pack_spec.get("materials")
    if materials:
        material_lock_text = (
            "Preserve consistent material boundaries and surface roughness across the pack: "
            + ", ".join(m.strip() for m in materials)
            + "."
        )
    else:
        material_lock_text = "Preserve consistent material boundaries, finishes, and surface roughness across all shots."

    # 3. [STUDIO LIGHTING LOCK]
    lighting = pack_spec.get("lighting") or {}
    light_parts = []
    if lighting.get("key"):
        light_parts.append(f"Key light: {lighting['key'].strip()}")
    if lighting.get("temperature_k"):
        light_parts.append(f"Relative color temperature direction: {lighting['temperature_k']}K (creative cue)")
    if lighting.get("rim"):
        light_parts.append(f"Rim light: {lighting['rim'].strip()}")
    lighting_lock_text = "; ".join(light_parts) + "." if light_parts else "Consistent studio softbox direction and restrained rim separation."

    # 4. [GROUND LOCK]
    if edge_mode == "transparent":
        ground_lock_text = (
            f"Clean isolated subject on a fully transparent alpha background (edge_mode=transparent), "
            f"lit to composite seamlessly over target stage ground {ground} with no dark or bright halo."
        )
    else:
        ground_lock_text = (
            f"Seamless near-solid studio background matching RGB {ground} (edge_mode=solid), "
            f"keeping outer perimeter borders uniform and free of vignette shifts."
        )

    # 5. [SHOT DELTA]
    shot_desc = (asset.get("shot") or f"Primary establishing view for asset '{asset_id}'.").strip()
    camera = pack_spec.get("camera") or {}
    cam_parts = []
    if camera.get("projection"):
        cam_parts.append(f"{camera['projection'].strip()} projection")
    if camera.get("lens_mm"):
        cam_parts.append(f"{camera['lens_mm']}mm creative lens direction")
    shot_delta_text = f"Shot variation: {shot_desc}."
    if cam_parts:
        shot_delta_text += " Camera: " + ", ".join(cam_parts) + "."

    # 6. [COMPOSITION]
    comp_parts = []
    canvas = pack_spec.get("canvas") or {}
    if canvas.get("ratio"):
        dim_suffix = f" ({canvas['width']}x{canvas['height']})" if canvas.get("width") and canvas.get("height") else ""
        comp_parts.append(f"Canvas {canvas['ratio'].strip()}{dim_suffix}")
    if "subject_box" in asset:
        comp_parts.append(f"concentrate subject within normalized box {_format_rect_pct(asset['subject_box'])}")
    if "safe_rect" in asset:
        comp_parts.append(
            f"preserve clean low-detail negative space inside {_format_rect_pct(asset['safe_rect'])} for native HTML typography"
        )
    composition_text = "; ".join(comp_parts) + "." if comp_parts else "Balanced studio framing with clean margins for native HTML overlays."

    # 7. [NEGATIVE CONSTRAINTS]
    constraints = pack_spec.get("constraints") or {}
    no_text = constraints.get("no_text", True)
    no_watermark = constraints.get("no_watermark", True)
    no_ui = constraints.get("no_ui", True)
    avoid = []
    neg_phrases = []
    if no_text:
        avoid.extend(["typography", "labels"])
        neg_phrases.append("text, letters, or labels")
    if no_watermark:
        avoid.append("watermark")
        neg_phrases.append("watermarks or corner stamps")
    if no_ui:
        avoid.append("interface")
        neg_phrases.append("UI overlays or HUD graphics")
    opposite_bg = "white background" if _is_dark_hex(ground) else "black background"
    avoid.extend([opposite_bg, "alternate product design"])
    neg_phrases.extend([opposite_bg, "altered product silhouette"])
    negative_text = "No " + ", ".join(neg_phrases) + "."

    prompt = "\n\n".join(
        [
            f"[IDENTITY LOCK]\n{identity_lock_text}",
            f"[MATERIAL LOCK]\n{material_lock_text}",
            f"[STUDIO LIGHTING LOCK]\n{lighting_lock_text}",
            f"[GROUND LOCK]\n{ground_lock_text}",
            f"[SHOT DELTA]\n{shot_delta_text}",
            f"[COMPOSITION]\n{composition_text}",
            f"[NEGATIVE CONSTRAINTS]\n{negative_text}",
        ]
    )

    result = {
        "asset_id": asset_id,
        "pack_id": pack_id,
        "provider": provider,
        "reference_assets": reference_assets,
        "prompt": prompt,
        "avoid": avoid,
        "post_checks": ["ground_match", "edge_blend", "safe_rect", "identity_review"],
    }

    if not has_ref_capability and asset.get("kind") == "generated":
        result["identity_lock"] = "prompt_only"
        result["identity_verification"] = "manual_required"

    return result


# ------------------------------------------------------------------ Pixel helpers
def _pixel_oklab(r, g, b):
    return linear_oklab(_DECODE_LUT[r], _DECODE_LUT[g], _DECODE_LUT[b])


def _load_rgb_composited(image_path, ground_hex, edge_mode):
    from PIL import Image

    with Image.open(image_path) as im:
        if edge_mode == "transparent":
            rgba = im.convert("RGBA")
            bg_rgb = hex_rgb(ground_hex)
            bg = Image.new("RGBA", rgba.size, (*bg_rgb, 255))
            return Image.alpha_composite(bg, rgba).convert("RGB")
        return im.convert("RGB")


def _downscale_for_analysis(rgb_img):
    from PIL import Image

    w, h = rgb_img.size
    if max(w, h) <= MAX_ANALYSIS_SIDE:
        return rgb_img
    scale = MAX_ANALYSIS_SIDE / float(max(w, h))
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return rgb_img.resize((nw, nh), Image.Resampling.BILINEAR)


def _rects_intersect(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _perimeter_tiles(w, h, band):
    """Partition outer strip into 4 corners and subdivided 4 edges with side labels."""
    tiles = []
    # Corners
    if band > 0 and w >= 2 * band and h >= 2 * band:
        tiles.append(("corner", ("top", "left"), (0, 0, band, band)))
        tiles.append(("corner", ("top", "right"), (w - band, 0, w, band)))
        tiles.append(("corner", ("bottom", "left"), (0, h - band, band, h)))
        tiles.append(("corner", ("bottom", "right"), (w - band, h - band, w, h)))
    tile_span = max(band * 2, 16)
    # Horizontal edges
    x0, x1 = (band, w - band) if w > 2 * band else (0, w)
    if x1 > x0:
        n_h = max(1, int(math.ceil((x1 - x0) / tile_span)))
        for i in range(n_h):
            tx0 = x0 + (x1 - x0) * i // n_h
            tx1 = x0 + (x1 - x0) * (i + 1) // n_h
            if tx1 > tx0:
                tiles.append(("edge", ("top",), (tx0, 0, tx1, min(band, h))))
                tiles.append(("edge", ("bottom",), (tx0, max(0, h - band), tx1, h)))
    # Vertical edges
    y0, y1 = (band, h - band) if h > 2 * band else (0, h)
    if y1 > y0:
        n_v = max(1, int(math.ceil((y1 - y0) / tile_span)))
        for i in range(n_v):
            ty0 = y0 + (y1 - y0) * i // n_v
            ty1 = y0 + (y1 - y0) * (i + 1) // n_v
            if ty1 > ty0:
                tiles.append(("edge", ("left",), (0, ty0, min(band, w), ty1)))
                tiles.append(("edge", ("right",), (max(0, w - band), ty0, w, ty1)))
    return tiles


def _analyze_ground(rgb_img, ground_hex, subject_box=None):
    w, h = rgb_img.size
    band = max(1, int(round(min(w, h) * STRIP_RATIO)))
    ground_lab = hex_oklab(ground_hex)
    subj_px = None
    if subject_box is not None:
        subj_px = (
            subject_box[0] * w,
            subject_box[1] * h,
            subject_box[2] * w,
            subject_box[3] * h,
        )

    tiles = _perimeter_tiles(w, h, band)
    total_perimeter_pixels = 0
    valid_pixels = 0
    excluded_subject = 0
    excluded_texture = 0
    valid_tile_labs = []
    side_deltas = {"top": [], "bottom": [], "left": [], "right": []}

    for _, sides, box in tiles:
        area = max(0, box[2] - box[0]) * max(0, box[3] - box[1])
        if area <= 0:
            continue
        total_perimeter_pixels += area
        if subj_px is not None and _rects_intersect(box, subj_px):
            excluded_subject += 1
            continue
        crop = rgb_img.crop(box)
        pixels = list(crop.get_flattened_data() if hasattr(crop, "get_flattened_data") else crop.getdata())
        if not pixels:
            continue
        labs = [_pixel_oklab(r, g, b) for r, g, b in pixels]
        ls = [p[0] for p in labs]
        if len(ls) >= 2:
            l_std = statistics.pstdev(ls)
            if l_std > TILE_TEXTURE_STD_MAX:
                excluded_texture += 1
                continue
        med_lab = (
            statistics.median(p[0] for p in labs),
            statistics.median(p[1] for p in labs),
            statistics.median(p[2] for p in labs),
        )
        tile_delta = math.dist(med_lab, ground_lab)
        valid_tile_labs.append(med_lab)
        valid_pixels += area
        for side in sides:
            side_deltas[side].append(tile_delta)

    valid_pixel_ratio = (valid_pixels / total_perimeter_pixels) if total_perimeter_pixels else 0.0
    valid_tiles = len(valid_tile_labs)
    if valid_tiles < MIN_VALID_TILES or valid_pixel_ratio < MIN_VALID_PIXEL_RATIO:
        return {
            "status": "inconclusive",
            "reason": "insufficient_background_samples",
            "valid_tiles": valid_tiles,
            "valid_pixel_ratio": round(valid_pixel_ratio, 4),
            "excluded_subject_tiles": excluded_subject,
            "excluded_texture_tiles": excluded_texture,
            "sample_adequate": False,
        }

    bg_lab = (
        statistics.median(p[0] for p in valid_tile_labs),
        statistics.median(p[1] for p in valid_tile_labs),
        statistics.median(p[2] for p in valid_tile_labs),
    )
    delta = math.dist(bg_lab, ground_lab)
    per_side = {
        side: round(statistics.median(vals), 4)
        for side, vals in side_deltas.items()
        if vals
    }
    deviating_sides = [side for side, d in per_side.items() if d > GROUND_SIDE_DEVIATION]

    if delta <= GROUND_GOOD:
        status = "good"
        severity = None
    elif delta <= GROUND_MINOR:
        status = "acceptable"
        severity = None
    elif delta > GROUND_MAJOR and len(deviating_sides) >= 2:
        status = "mismatch"
        severity = "major"
    else:
        status = "mismatch"
        severity = "minor"

    return {
        "status": status,
        "severity": severity,
        "delta_ok": round(delta, 4),
        "bg_lab": [round(v, 5) for v in bg_lab],
        "side_deltas": per_side,
        "deviating_sides": deviating_sides,
        "valid_tiles": valid_tiles,
        "valid_pixel_ratio": round(valid_pixel_ratio, 4),
        "excluded_subject_tiles": excluded_subject,
        "excluded_texture_tiles": excluded_texture,
        "sample_adequate": valid_tiles >= ADEQUATE_TILES and valid_pixel_ratio >= ADEQUATE_PIXEL_RATIO,
    }


def _analyze_safe_space(rgb_img, safe_rect, subject_box=None):
    w, h = rgb_img.size
    x0 = max(0, min(w - 1, int(math.floor(safe_rect[0] * w))))
    y0 = max(0, min(h - 1, int(math.floor(safe_rect[1] * h))))
    x1 = max(x0 + 1, min(w, int(math.ceil(safe_rect[2] * w))))
    y1 = max(y0 + 1, min(h, int(math.ceil(safe_rect[3] * h))))

    crop = rgb_img.crop((x0, y0, x1, y1))
    cw, ch = crop.size
    pixels = list(crop.get_flattened_data() if hasattr(crop, "get_flattened_data") else crop.getdata())
    ls = [_pixel_oklab(r, g, b)[0] for r, g, b in pixels]
    sorted_ls = sorted(ls)
    p05 = _percentile(sorted_ls, 5)
    p95 = _percentile(sorted_ls, 95)
    spread = p95 - p05

    high_grad = 0
    total = cw * ch
    if cw >= 2 and ch >= 2:
        for y in range(ch):
            row = y * cw
            ym = (y - 1 if y > 0 else 0) * cw
            yp = (y + 1 if y + 1 < ch else ch - 1) * cw
            for x in range(cw):
                xm = x - 1 if x > 0 else 0
                xp = x + 1 if x + 1 < cw else cw - 1
                gx = (ls[row + xp] - ls[row + xm]) / (2.0 if (0 < x < cw - 1) else 1.0)
                gy = (ls[yp + x] - ls[ym + x]) / (2.0 if (0 < y < ch - 1) else 1.0)
                if math.hypot(gx, gy) > SAFE_GRAD_THRESHOLD:
                    high_grad += 1
        high_grad_ratio = high_grad / float(total)
    else:
        high_grad_ratio = 0.0

    overlap_ratio = 0.0
    if subject_box is not None:
        ix0 = max(safe_rect[0], subject_box[0])
        iy0 = max(safe_rect[1], subject_box[1])
        ix1 = min(safe_rect[2], subject_box[2])
        iy1 = min(safe_rect[3], subject_box[3])
        if ix1 > ix0 and iy1 > iy0:
            inter_area = (ix1 - ix0) * (iy1 - iy0)
            safe_area = (safe_rect[2] - safe_rect[0]) * (safe_rect[3] - safe_rect[1])
            overlap_ratio = inter_area / safe_area if safe_area > 0 else 0.0

    busy = spread > SAFE_SPREAD_MIN and high_grad_ratio > SAFE_HIGH_GRAD_RATIO
    return {
        "status": "busy" if busy else "clean",
        "lightness_spread": round(spread, 4),
        "p05": round(p05, 4),
        "p95": round(p95, 4),
        "high_gradient_ratio": round(high_grad_ratio, 4),
        "subject_overlap_ratio": round(overlap_ratio, 4),
    }


def _make_finding(rule_id, severity, measured, target=None):
    _, _, mechanism, why, fix = PACK_RULES[rule_id]
    entry = {
        "id": rule_id,
        "tier": "diagnostic",
        "severity": severity,
        "mechanism": mechanism,
        "measured": measured,
        "why_it_hurts_scenario": why,
        "causal_fix": fix,
        "waivable": True,
        "confidence": "measured",
    }
    if target is not None:
        entry["asset_id"] = target
    return entry


def check_pack(assets_path):
    """Run D-pack-ground, D-pack-drift, and D-pack-safe-space across stage assets in a pack_spec manifest."""
    bundle = read_assets_bundle(assets_path, validate_schema=True)
    pack_spec = bundle["pack_spec"]
    if pack_spec is None:
        raise ValueError("check_pack requires a top-level pack_spec object in assets.json")

    pack_id = pack_spec["id"].strip()
    ground = pack_spec["ground"].strip().upper()
    edge_mode = pack_spec["edge_mode"]
    base_dir = bundle["base_dir"]
    stage_assets = [a for a in bundle["assets"] if a.get("role") == "stage"]

    unverified = []
    per_asset = {}
    findings = []
    valid_bg_entries = []

    for asset in stage_assets:
        aid = asset["id"]
        src = asset.get("src")
        if not _nonempty_str(src):
            unverified.append({"id": aid, "reason": "missing_src"})
            per_asset[aid] = {"ground": {"status": "inconclusive", "reason": "missing_src"}}
            continue
        img_path = Path(src.strip())
        if not img_path.is_absolute():
            img_path = base_dir / img_path
        if not img_path.is_file():
            unverified.append({"id": aid, "reason": "file_not_found"})
            per_asset[aid] = {"ground": {"status": "inconclusive", "reason": "file_not_found"}}
            continue
        try:
            rgb_full = _load_rgb_composited(img_path, ground, edge_mode)
        except Exception:
            unverified.append({"id": aid, "reason": "decode_error"})
            per_asset[aid] = {"ground": {"status": "inconclusive", "reason": "decode_error"}}
            continue

        analysis_img = _downscale_for_analysis(rgb_full)
        ground_res = _analyze_ground(analysis_img, ground, subject_box=asset.get("subject_box"))
        entry_info = {"ground": ground_res}

        if ground_res["status"] == "inconclusive":
            unverified.append({"id": aid, "reason": ground_res["reason"]})
        else:
            valid_bg_entries.append((aid, ground_res["bg_lab"], ground_res["sample_adequate"]))
            if ground_res["severity"] is not None:
                sides_text = ", ".join(ground_res["deviating_sides"]) or "none"
                findings.append(
                    _make_finding(
                        "D-pack-ground",
                        ground_res["severity"],
                        f"{aid}: delta_ok={ground_res['delta_ok']:.4f} vs {ground} "
                        f"(deviating_sides={sides_text}, valid_ratio={ground_res['valid_pixel_ratio']:.2f})",
                        target=aid,
                    )
                )

        if "safe_rect" in asset:
            safe_res = _analyze_safe_space(analysis_img, asset["safe_rect"], subject_box=asset.get("subject_box"))
            entry_info["safe_space"] = safe_res
            if safe_res["status"] == "busy":
                findings.append(
                    _make_finding(
                        "D-pack-safe-space",
                        "minor",
                        f"{aid}: spread={safe_res['lightness_spread']:.4f} (>{SAFE_SPREAD_MIN:.2f}), "
                        f"high_gradient_ratio={safe_res['high_gradient_ratio']:.4f} (>{SAFE_HIGH_GRAD_RATIO:.2f})",
                        target=aid,
                    )
                )

        per_asset[aid] = entry_info

    # Cross-image drift (D-pack-drift)
    if len(valid_bg_entries) >= 2:
        max_delta = -1.0
        worst_pair = None
        worst_adequate = False
        for i in range(len(valid_bg_entries)):
            id_i, lab_i, ok_i = valid_bg_entries[i]
            for j in range(i + 1, len(valid_bg_entries)):
                id_j, lab_j, ok_j = valid_bg_entries[j]
                d = math.dist(lab_i, lab_j)
                if d > max_delta:
                    max_delta = d
                    worst_pair = [id_i, id_j]
                    worst_adequate = bool(ok_i and ok_j)
        drift_summary = {
            "status": "ok" if max_delta <= DRIFT_MINOR else "drift",
            "max_pair_delta": round(max_delta, 4),
            "pair": worst_pair,
            "assets_compared": len(valid_bg_entries),
        }
        if max_delta > DRIFT_MINOR:
            severity = "major" if (max_delta > DRIFT_MAJOR and worst_adequate) else "minor"
            findings.append(
                _make_finding(
                    "D-pack-drift",
                    severity,
                    f"max_pair_delta={max_delta:.4f} between {worst_pair[0]} and {worst_pair[1]} "
                    f"(adequate_samples={worst_adequate})",
                )
            )
    else:
        drift_summary = {
            "status": "inconclusive" if len(stage_assets) >= 2 else "not_applicable",
            "max_pair_delta": None,
            "pair": None,
            "assets_compared": len(valid_bg_entries),
        }

    return {
        "pack_id": pack_id,
        "ground": ground,
        "edge_mode": edge_mode,
        "assets_checked": len(stage_assets),
        "unverified": unverified,
        "drift": drift_summary,
        "per_asset": per_asset,
        "findings": findings,
    }


def _avg_oklab(pixels):
    if not pixels:
        return None
    n = float(len(pixels))
    sL = sa = sb = 0.0
    for r, g, b in pixels:
        L, a, bb = _pixel_oklab(r, g, b)
        sL += L
        sa += a
        sb += bb
    return (sL / n, sa / n, sb / n)


def check_rendered_seam(screenshot_image, asset_boxes, ground_hex, scale=1.0):
    """Detect visible rectangular seams between rendered asset boxes and ground_hex in a screenshot."""
    from PIL import Image

    if not isinstance(ground_hex, str) or not HEX_COLOR_RE.fullmatch(ground_hex.strip()):
        raise ValueError(f"ground_hex must be #RRGGBB; got {ground_hex!r}")
    if not _is_finite_number(scale) or float(scale) <= 0.0:
        raise ValueError(f"scale must be a positive finite number; got {scale!r}")
    scale = float(scale)
    ground_lab = hex_oklab(ground_hex.strip())

    close_after = not isinstance(screenshot_image, Image.Image)
    im = Image.open(screenshot_image) if close_after else screenshot_image
    try:
        rgb = im.convert("RGB")
        w, h = rgb.size
        px = rgb.load()
        findings = []
        seam_details = []
        checked = 0

        for idx, item in enumerate(asset_boxes or ()):
            if isinstance(item, dict):
                if item.get("blend_with_ground") is False:
                    continue
                aid = str(item.get("id") or f"asset-{idx}")
                raw_box = item.get("box")
            else:
                aid = f"asset-{idx}"
                raw_box = item
            if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
                raise ValueError(f"asset_boxes[{idx}] requires a 4-element [x0, y0, x1, y1] box")
            x0, y0, x1, y1 = (int(round(float(v) * scale)) for v in raw_box)
            if x1 <= x0 or y1 <= y0:
                continue
            checked += 1

            edges = (
                ("top", "h", x0, x1, y0, -1, 1),
                ("bottom", "h", x0, x1, y1 - 1, 1, -1),
                ("left", "v", y0, y1, x0, -1, 1),
                ("right", "v", y0, y1, x1 - 1, 1, -1),
            )
            for edge_name, axis, start, end, boundary, out_dir, in_dir in edges:
                # Sample positions along the edge in contiguous runs where both inner & outer strips exist
                # and outer pixels stay close to the declared ground color.
                current_run = []
                runs = []
                lo = max(0, start)
                hi = min(w if axis == "h" else h, end)
                for pos in range(lo, hi):
                    outer_samples = []
                    inner_samples = []
                    for off in range(SEAM_OFFSET_START, SEAM_OFFSET_END + 1):
                        if axis == "h":
                            oy = boundary + out_dir * off
                            iy = boundary + in_dir * off
                            if 0 <= oy < h and 0 <= pos < w:
                                outer_samples.append(px[pos, oy])
                            if 0 <= iy < h and 0 <= pos < w:
                                inner_samples.append(px[pos, iy])
                        else:
                            ox = boundary + out_dir * off
                            ix = boundary + in_dir * off
                            if 0 <= ox < w and 0 <= pos < h:
                                outer_samples.append(px[ox, pos])
                            if 0 <= ix < w and 0 <= pos < h:
                                inner_samples.append(px[ix, pos])
                    if not outer_samples or not inner_samples:
                        if current_run:
                            runs.append(current_run)
                            current_run = []
                        continue
                    outer_lab = _avg_oklab(outer_samples)
                    if math.dist(outer_lab, ground_lab) > SEAM_OUTER_GROUND_TOL:
                        if current_run:
                            runs.append(current_run)
                            current_run = []
                        continue
                    inner_lab = _avg_oklab(inner_samples)
                    delta = math.dist(inner_lab, outer_lab)
                    current_run.append(delta > SEAM_DELTA_THRESHOLD)
                if current_run:
                    runs.append(current_run)

                for run_hits in runs:
                    css_len = len(run_hits) / scale
                    if css_len < SEAM_MIN_RUN_PX:
                        continue
                    ratio = sum(run_hits) / float(len(run_hits))
                    if ratio >= SEAM_RATIO_THRESHOLD:
                        detail = {
                            "asset_id": aid,
                            "edge": edge_name,
                            "run_css_px": round(css_len, 1),
                            "seam_ratio": round(ratio, 4),
                        }
                        seam_details.append(detail)
                        findings.append(
                            _make_finding(
                                "D-pack-seam",
                                "minor",
                                f"{aid} ({edge_name}): run={css_len:.1f} CSS px, "
                                f"delta>{SEAM_DELTA_THRESHOLD:.3f} ratio={ratio:.2f}",
                                target=aid,
                            )
                        )
    finally:
        if close_after:
            im.close()

    return {
        "passed": not findings,
        "ground": ground_hex.strip().upper(),
        "checked": checked,
        "seams": seam_details,
        "findings": findings,
    }


def run(args):
    """CLI handler for `prism.py asset-prompt ...`."""
    if args.check_pack:
        return check_pack(args.assets)
    return compile_prompt(args.assets, args.id, provider=args.provider)
