#!/usr/bin/env python3
"""Inspect editable presentations and rendered HTML. All CLI output is UTF-8 JSON."""
import argparse
import colorsys
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from functools import lru_cache
from io import BytesIO
from itertools import zip_longest
from pathlib import Path
from zipfile import BadZipFile, ZipFile

try:
    import yaml
except ImportError:  # Only branded queries need PyYAML.
    yaml = None

ROOT = Path(__file__).resolve().parents[1]

@lru_cache
def companion(name):
    """Load a sibling on demand in both the standalone skill and installed wheel."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

@lru_cache
def load_lib(name):
    """Lazily load a prism_lib module in standalone, repo-import, or wheel mode."""
    if __package__:
        return importlib.import_module(f"{__package__}.prism_lib.{name}")
    scripts_dir = str(ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    return importlib.import_module(f"prism_lib.{name}")
# Snapshot the small local catalog once. Ranking never touches disk or a browser.
CATALOG = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "cards").glob("*.jsonl")}
BRANDS = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "brands").glob("*.yaml")}
CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af\U00020000-\U000323af]")
METRIC = re.compile(r"(?<![\d.])(?:[$€£¥￥]\s*)?[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
                    r"(?:[ \t]*(?:%|％|bps\b|pp\b|倍|[万亿]元?|元|USD\b|million\b|billion\b|[KMB]\b))?", re.I)
PERIOD = re.compile(r"(?:FY\s*)?(?:19|20)\d{2}(?:\s*[-/]?\s*Q[1-4]|年(?:第?[一二三四1-4]季度)?)?|Q[1-4](?:\s+(?:19|20)\d{2})?", re.I)
REFERENCE_NUMBER = re.compile(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b|"
                              r"\b(?:plate|figure|fig\.?|chapter|section|article|page|version|edition)\s*\d+(?:\.\d+)*|"
                              r"第\s*\d+\s*[页条章幅节]|图\s*\d+", re.I)
QUALIFIER = re.compile(r"\([^()]+\)|（[^（）]+）|(?:excluding|including|subject to|仅限|不含|截至)\s*[^.;。；]*", re.I)

def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

@lru_cache
def brand_rules(name):
    if name not in BRANDS:
        raise ValueError(f"Unknown brand: {name}")
    if yaml is None:
        raise ImportError("--brand requires PyYAML")
    modes = yaml.safe_load(BRANDS[name])["modes"]
    mode, rules = next(iter(modes.items()))
    return {"id": name, "mode": mode, **{k: rules[k] for k in ("palette", "accent_budget", "hard_prohibitions")}}

@lru_cache
def cards(key):
    return [json.loads(line) for line in CATALOG[key].splitlines() if line.strip()]

# Causal queries are opt-in. The legacy lookup projection also serves the v1 snapshots.
CAUSAL = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "principles").glob("causal-*.jsonl")}
AXES = {"audience": ("exec", "operator", "expert", "public"), "task": ("decide", "scan", "explore", "learn", "persuade"),
        "medium": ("live", "static", "print", "projector", "social"), "density": ("sparse", "medium", "dense"),
        "session": ("glance", "read", "daily"), "tone": ("warm", "neutral", "precise")}
STATIC_MEDIA = ("static", "print", "projector", "social")
WIRE_LIMIT = 2046  # at most 2047 UTF-8 bytes including the CLI newline
BOUNDARY = {"contrast_floor": "B-contrast", "fact_coverage": "B-facts", "geometry_integrity": "B-geometry",
            "editability_or_liveness": "B-liveness", "viewport_fit": "B-viewport",
            "hidden_at_rest": "B-hidden-at-rest", "sticky_seam": "B-sticky-seam", "assets": "B-assets"}
SAFETY_RULES = {
    "D-motion": ("motion", "major", "accessibility", "Animation can run for a reader who requests reduced motion.",
                 "Enable animation only for no-preference and reset it for print."),
    "D-cjk-fonts": ("font_issues", "major", "accessibility", "A missing face can change glyphs and line breaks on another platform.",
                    "Provide macOS, Windows and Linux CJK faces before a generic family. Declare both Latin and East Asian faces on each PPTX run."),
    "D-scroll-clip": ("scroll_clip", "minor", "scroll-affordance", "More content lies below a scrollable panel's visible edge.",
                      "Add a bottom fade while more content is available."),
    "D-chrome-chroma": ("chrome_chroma", "minor", "color-hierarchy", "Several vivid hues compete for attention in the top controls.",
                        "Group related controls under a shared hue and reserve accents for distinct states."),
    "D-copy-hygiene": ("copy_hygiene", "minor", "copy-accuracy", "A repeated number or unexpected currency makes the value ambiguous.",
                       "Check the highlighted text against its source and the locale named in the heading."),
    "D-font-fallback": ("font_fallback", "major", "typography", "A declared font failed to load or fell back silently to a generic face.",
                        "Fix the @font-face source or family name and verify the stack resolves to an installed face."),
    "D-placeholder-box": ("placeholder_boxes", "major", "visual-honesty", "An empty low-chroma box occupies a media slot instead of real visual evidence.",
                          "Supply a real chart, SVG or licensed image; use border-style:dashed for recessed slots or aria-hidden='true' for decorative plates."),
    "D-transition-all": ("transition_all", "minor", "motion-discipline", "transition: all animates layout properties and causes theme-switch smears.",
                         "Transition only specific compositor properties (transform, opacity, color, border-color) instead of all."),
    "D-overlay-overscroll": ("overlay_overscroll", "minor", "scroll-containment", "A scrollable modal, drawer or overlay chains scroll inertia into the page behind it.",
                             "Add overscroll-behavior: contain to scrollable dialogs, drawers and overlays."),
    "D-step-order": ("step_order", "major", "reading-order", "A later numbered step appears above the fold while an earlier step sits below it.",
                     "Place earlier steps inside the initial viewport ahead of or alongside later steps."),
}
PACK_RULES = {
    "D-pack-ground": ("asset_ground", "minor", "asset-cohesion",
                      "Stage asset perimeter deviates from the declared pack_spec.ground color.",
                      "Adjust lighting/backdrop or re-export the asset so outer border pixels match pack_spec.ground in OKLab."),
    "D-pack-drift": ("asset_drift", "minor", "asset-cohesion",
                     "Stage assets within the same pack_spec drift apart in background tone.",
                     "Re-grade or regenerate drifting stage shots against the hero reference ground."),
    "D-pack-safe-space": ("asset_safe_space", "minor", "composition",
                          "The declared safe_rect for native typography contains high contrast and busy detail.",
                          "Reposition the subject or widen clean studio negative space in safe_rect; verify overlay text with B-contrast."),
    "D-pack-seam": ("asset_seam", "minor", "asset-cohesion",
                    "A visible rectangular seam separates the rendered image edge from the page ground.",
                    "Remove unintended CSS filters/compression mismatches or align the container background with pack_spec.ground."),
}
LAUNCH_RULES = {
    "D-stage-unsettled": ("stage_unsettled", "major", "motion-discipline",
                          "A scroll stage state failed to settle within 1.5s, leaving probe evidence incomplete.",
                          "Ensure scroll-stage.js snaps to target when |q - p| < 0.0001 and avoid layout thrashing during scroll."),
    "D-stage-polarity": ("stage_polarity", "major", "visual-continuity",
                         "Adjacent acts within one local stage flip between dark and light backgrounds while forbidden_polarity_flips is true.",
                         "Keep stage backgrounds within one polarity band or set forbidden_polarity_flips=false if intentional."),
    "D-read-stability": ("read_stability", "major", "reading-continuity",
                         "Within 120 px after a navigation jump, readable content becomes hidden or falls below 0.5 effective opacity.",
                         "Move the jump earlier into a stable hold or keep reading and specifications in normal document flow."),
    "D-sticky-travel": ("sticky_travel", "major", "layout-integrity",
                        "The sticky stage pin drifts off top:0 during scroll or has no positive travel distance.",
                        "Remove overflow:hidden/auto/scroll from sticky ancestors or give the story root positive scroll travel."),
    "D-subject-occlusion": ("subject_occlusion", "minor", "composition",
                            "Required text leaves the declared safe_rect and overlaps >=25% of the declared subject_box.",
                            "Reposition text back into safe_rect or adjust the image object-position/layout for this viewport."),
    "D-inactive-hit": ("inactive_hit", "minor", "interaction-safety",
                       "An inactive act retains focusable or partially overlapping controls without full inert isolation.",
                       "Add pointer-events:none, inert, and aria-hidden='true' to inactive acts when switching active state."),
    "D-hard-cut": ("hard_cut", "major", "visual-continuity",
                   "Adjacent acts swap visibility instantly at the boundary (opacity = active ? 1 : 0) with no overlapping hand-off frame or persistent carrier.",
                   "Drive acts with actTimeline(): mark both acts data-transitioning inside the span, crossfade/carry a shared anchor, keep inert on the non-owner; or declare device='cut' with a why."),
}
REFLEX_RULES = {
    "R-eyebrow": ("A tracked uppercase label competes with its heading.", "Use the heading to carry the information."),
    "R-template-punct": ("Repeated decorative punctuation distracts from navigation.", "Keep separators and symbols that distinguish meaningful actions."),
    "R-accent-word": ("A styled fragment can draw attention away from the headline's claim.", "Give emphasis to the evidence the reader needs."),
    "R-nonseq-num": ("Isolated numbers imply an order the content does not explain.", "Name the groups or display their actual sequence."),
    "R-nested-card": ("Nested frames, repeated cards or more than three border-radius tiers obscure grouping.",
                      "Group related evidence with spacing and use consistent corner radii."),
    "R-crowded-head": ("The heading sits closer to the preceding group than its own content.", "Increase the gap above or reduce the gap below."),
    "R-mono-costume": ("Short prose labels borrow the visual voice of code.", "Reserve the data face for text that needs it."),
    "R-claude-default": ("The unbranded paper, serif and warm accent combination is a recurring default.", "Choose a ground, display face or accent specific to the material."),
    "R-sibling-clone": ("The palette and spatial structure repeat a recent artifact.", "Reconsider the composition against this reader's task."),
}

def clause(text):
    """'task=decide|persuade & session=glance' -> ((axis, values), ...); '*' -> () which always holds."""
    if text.strip() == "*":
        return ()
    terms = []
    for term in text.split("&"):
        axis, _, values = term.strip().partition("=")
        values = frozenset(values.split("|"))
        if axis not in AXES or not values <= set(AXES[axis]):
            raise ValueError(f"Bad causal clause term: {term.strip()!r}")
        terms.append((axis, values))
    return tuple(terms)

def holds(terms, axes):
    return all(axes.get(axis) in values for axis, values in terms)

@lru_cache
def causal():
    rows = {k[len("causal-"):]: [json.loads(s) for s in v.splitlines() if s.strip()] for k, v in CAUSAL.items()}
    for m in rows["mechanisms"]:
        m["_fires"] = [clause(c) for c in m["fires_when"]]
        m["_blocks"] = [clause(c) for c in m["blocks_when"]]
    for r in rows["conflicts"]:
        for case in r["cases"]:
            case["_when"] = clause(case["when"])
    for d in rows["diagnostics"]:
        d["_when"] = [(c, clause(c)) for c in d["when"]]
        d["_skip"] = [clause(c) for c in d["skip_when"]]
    rows["index"] = {x["id"]: x for kind in ("mechanisms", "conflicts", "diagnostics") for x in rows[kind]}
    return rows

def public(record):
    return {k: v for k, v in record.items() if not k.startswith("_")}

def parse_axes(text):
    if isinstance(text, str):
        pairs = []
        for entry in filter(None, (s.strip() for s in text.split(","))):
            axis, equal, value = entry.partition("=")
            if not equal:
                raise ValueError(f"Expected axis=value in {entry!r}")
            pairs.append((axis, value))
    else:
        pairs = text.items()
    axes = {}
    for axis, value in pairs:
        if axis not in AXES:
            raise ValueError(f"Unknown axis {axis!r}; valid axes: {', '.join(AXES)}")
        if value not in AXES[axis]:
            raise ValueError(f"Unknown {axis} value {value!r}; valid: {'|'.join(AXES[axis])}")
        if axis in axes:
            raise ValueError(f"Axis {axis!r} given twice")
        axes[axis] = value
    return axes

def read_brief(path):
    brief = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(brief, dict):
        raise ValueError("--brief expects a JSON object")
    reader = brief.get("reader")
    for key in ("action", "success", "decision_basis"):
        value = reader.get(key) if isinstance(reader, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"--brief reader.{key} requires a nonempty description")
    axes = brief.get("axes", {})
    if not isinstance(axes, dict):
        raise ValueError("--brief axes must map axis names to values")
    evidence = brief.get("evidence", {})
    if isinstance(evidence, dict):
        entries = evidence.items()
    elif isinstance(evidence, list):
        entries = []
        for item in evidence:
            if isinstance(item, str):
                entries.append((item, True))
            elif isinstance(item, dict) and "feature" in item and "source" in item:
                entries.append((item["feature"], item["source"]))
            else:
                raise ValueError("--brief evidence entries need a feature name and source")
    else:
        raise ValueError("--brief evidence expects a feature map or a list of features")
    confirmed = set()
    for feature, source in entries:
        if not isinstance(feature, str) or not feature.strip():
            raise ValueError("--brief evidence needs a nonempty feature name")
        if source is True or isinstance(source, str) and source.strip():
            confirmed.add(feature)
        elif source is not False:
            raise ValueError(f"--brief evidence.{feature} needs a nonempty source location or a boolean")
    if not isinstance(brief.get("unknowns", []), list):
        raise ValueError("--brief unknowns must be a list")
    # Normalise the chosen palette to one `palette_k`; diagnose and palette consume only that value.
    palette_k = brief.get("palette_k")
    if "palette_k" in brief and (type(palette_k) is not int or palette_k not in (2, 3, 4)):
        raise ValueError("--brief palette_k must be 2, 3 or 4")
    if "palette" in brief:
        scheme = brief["palette"]
        hues = scheme.get("hues") if isinstance(scheme, dict) else None
        if not (isinstance(hues, list) and 2 <= len(hues) <= 4 and all(
                isinstance(h, dict) and isinstance(h.get("hex"), str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", h["hex"])
                and isinstance(h.get("role"), str) and h["role"].strip() for h in hues)
                and len({h["role"].strip() for h in hues}) == len(hues)):
            raise ValueError("--brief palette must be a scheme object from prism.py palette: "
                             "hues lists 2-4 distinct nonempty string roles, each with a #RRGGBB hex")
        for name, value in (("palette.k", scheme.get("k", len(hues))), ("palette_k", brief.get("palette_k", len(hues)))):
            if value != len(hues) or type(value) is not int:
                raise ValueError(f"--brief {name}={value!r} disagrees with the {len(hues)} roles in palette.hues")
        palette_k = len(hues)
    normalised = {"palette_k": palette_k} if palette_k else {}
    if "experience" in brief:
        experience = brief["experience"]
        if not isinstance(experience, dict):
            raise ValueError("--brief experience must be a JSON object")
        exp_profile = experience.get("profile")
        if not isinstance(exp_profile, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", exp_profile.strip()):
            raise ValueError("--brief experience.profile requires a valid nonempty identifier")
        exp_storyboard = experience.get("storyboard")
        if not isinstance(exp_storyboard, str) or not exp_storyboard.strip():
            raise ValueError("--brief experience.storyboard requires a nonempty path string")
    required = fact_list(brief.get("facts", []))
    if "fact_tuples" in brief:
        required.extend(fact_list({"fact_tuples": brief["fact_tuples"]}))
    return {**brief, **normalised, "axes": parse_axes(axes), "evidence": confirmed, "facts": required}

def brief_track(brief):
    """A brief's explicit track wins over its baseline triage; triage's `rebuild` routes as `fresh`."""
    if not brief:
        return None
    track = brief.get("track") or (brief.get("baseline_triage") or {}).get("recommended_track")
    track = "fresh" if track == "rebuild" else track
    if track is not None and track not in TRACKS:
        raise ValueError(f"--brief track must be one of {', '.join(TRACKS)} (or triage rebuild); got {track!r}")
    return track

def rank_mechanisms(axes, intent=""):
    query = set(re.findall(r"\w+", intent.casefold()))
    ranked = []
    for order, m in enumerate(causal()["mechanisms"]):
        fired = [c for c in m["_fires"] if holds(c, axes)]
        if not fired or any(holds(c, axes) for c in m["_blocks"]):
            continue
        words = set(re.findall(r"\w+", " ".join((m["id"], m["tension"], m["move"])).casefold()))
        ranked.append((-(2 * sum(len(c) for c in fired) + len(query & words)), order, m))
    return [m for *_, m in sorted(ranked, key=lambda r: r[:2])]

def resolve_conflicts(axes, ranked):
    """Apply rulings before the top-three cut, even when only the losing side fired."""
    pool = {m["id"]: m for m in ranked}
    winners, resolved = set(), []
    for rule in causal()["conflicts"]:
        if not any(mid in pool for mid in rule["between"]):
            continue
        case = next((c for c in rule["cases"] if holds(c["_when"], axes)), None)
        if case is None:
            missing = [a for a in rule["decide_by"] if a not in axes]
            if missing:
                resolved.append({"rule": rule["id"], "winner": None, "ask": missing[0]})
            continue
        winner = case["winner"]
        ruling = {"rule": rule["id"], "winner": winner}
        if not winner.startswith("hard:"):  # A hard boundary constrains the move itself.
            selected = rule["between"] if winner == "both" else [winner]
            if winner == "both":
                ruling["ids"] = selected
            for mid in rule["between"]:
                if mid in selected:
                    pool.setdefault(mid, causal()["index"][mid])
                    winners.add(mid)
                else:
                    pool.pop(mid, None)
        if "note" in case:
            ruling["note"] = case["note"]
        resolved.append(ruling)
    return sorted(pool.values(), key=lambda m: m["id"] not in winners), resolved

def eligible_cards(surface, flags, evidence=None):
    flags = set(re.split(r"[,\s]+", flags.casefold()))
    excluded = {"has_" + f[3:] for f in flags if f.startswith("no_")}
    if flags & {"two_periods_only", "no_drivers"}:
        excluded.add("has_additive_drivers")
    if "two_periods_only" in flags:
        excluded.add("has_time_series_4plus")
    return [c for c in cards({"ppt": "deck-lenses", "html": "html-lenses"}[surface])
            if excluded.isdisjoint(c["applicable_when"])
            and (evidence is None or evidence.issuperset(c["applicable_when"]))]

def luminance(hex_color):
    rgb = [int(hex_color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    return sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for w, v in zip((.2126, .7152, .0722), rgb))

def brand_digest(name, axes, mechanism_ids):
    """Brand decides which hue; the scenario decides how much and where. Flag ground-polarity clashes explicitly."""
    rules = brand_rules(name)
    palette = rules["palette"]
    colors = {k: palette[k] for k in ("ground", "ink", "accent", "ink_on_accent") if k in palette}
    if "ground" not in colors and "bg" in palette:
        colors["ground"] = palette["bg"]
    if "ink_on_accent" not in colors and "on_accent" in palette:
        colors["ink_on_accent"] = palette["on_accent"]
    budget = rules["accent_budget"]
    if isinstance(budget, str):
        limit = re.search(r"(?:<=|≤)\s*(\d+(?:\.\d+)?)\s*[%％]", budget)
        if not limit:
            raise ValueError(f"Brand {name}: supply an explicit accent upper bound or accent_budget.max_area_ratio")
        accent_max = float(limit.group(1)) / 100
    else:
        accent_max = budget["max_area_ratio"]
    digest = {"id": name, "mode": rules["mode"], **colors, "accent_max": accent_max, "ban": rules["hard_prohibitions"][:2]}
    dark = luminance(colors["ground"]) < .2
    if dark and axes.get("medium") in ("print", "projector"):
        digest["override"] = f"{axes['medium']} needs a light ground; this brand mode is dark (R2)"
    elif dark and "warm-editorial-ground" in mechanism_ids or not dark and "instrument-ground" in mechanism_ids:
        digest["override"] = "keep the brand ground (identity outranks scenario); apply the ground mechanism's move within it"
    return digest

def wire_size(obj):
    return len(compact(obj).encode())

def fit(result, steps, limit=None):
    """Drop whole items in a fixed order until the compact JSON fits; never cut a string. Dropped ids go to 'omitted'."""
    limit = WIRE_LIMIT if limit is None else limit
    steps = iter(steps)
    while wire_size(result) > limit:
        step = next(steps, None)
        if step is None:
            raise ValueError(f"Payload is {wire_size(result)} B after every allowed drop; catalog entry too large")
        dropped = step(result)
        if dropped is not None:
            result.setdefault("omitted", []).append(dropped)
    return result

def pop_at(key, index, label=lambda item: item["id"], parent=None):
    def step(result):
        items = (result.get(parent) or {}).get(key, []) if parent else result.get(key, [])
        if -len(items) <= index < len(items):
            item = items.pop(index)
            return label(item) if label else None
    return step

LEGACY_FIELDS = ("id", "when_not_to_use", "creative_springboard")
LEGACY_LIMIT = 1998  # v1 lookup stays under 2000 B (with newline) for any lens triple in the catalog

def lookup(surface, intent="", flags="", brand=None, track=None):
    tokens = lambda s: set(re.findall(r"[\w]+", s.casefold()))
    eligible = eligible_cards(surface, flags)
    query = tokens(intent)
    eligible.sort(key=lambda c: len(query & tokens(" ".join((c["id"], c["rhetorical_intent"], c["title"])))), reverse=True)
    result = {"lenses": [{k: c[k] for k in LEGACY_FIELDS} for c in eligible[:3]],
              "brand_rules": brand_rules(brand) if brand else None}
    fit(result, (pop_at("lenses", index) for index in (2, 1, 0)))
    # Reserve the catalog's largest lens triple so the craft count does not depend on which lenses ranked.
    shown = sum(wire_size(lens) for lens in result["lenses"])
    pack_crafts(result, select_craft_directives(surface, intent=intent, track=track),
                LEGACY_LIMIT - (worst_lens_triple(surface) - shown))
    return result

@lru_cache
def worst_lens_triple(surface):
    sizes = sorted((wire_size({k: c[k] for k in LEGACY_FIELDS}) for c in cards({"ppt": "deck-lenses", "html": "html-lenses"}[surface])),
                   reverse=True)
    return sum(sizes[:3])

CRAFT_FIELDS = ("id", "family", "term_zh", "surfaces", "axes", "directive", "observable_gate")
TRACKS = ("fresh", "elevate_in_place")

def craft_entries_subset(text):
    """Read the catalog's restricted YAML (block entries; scalar, [list] or {axis: [list]} values) without PyYAML,
    so unbranded lookups keep working on a bare interpreter. A test pins this to yaml.safe_load."""
    entries = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or not raw.startswith(" "):
            continue
        if line.startswith("- "):
            entries.append({})
            line = line[2:]
        key, sep, value = line.partition(": ")
        if not sep or not entries:
            raise ValueError(f"craft-lexicon.yaml: unsupported line {raw!r}")
        if value.startswith("{"):
            value = {k: [v.strip() for v in items.split(",")] for k, items in re.findall(r"(\w+): \[([^\]]*)\]", value)}
        elif value.startswith("["):
            value = [v.strip() for v in value[1:-1].split(",")]
        elif value.startswith("'"):
            value = value[1:-1].replace("''", "'")
        entries[-1][key] = value
    return entries

@lru_cache
def craft_lexicon():
    text = (ROOT / "cards" / "craft-lexicon.yaml").read_text(encoding="utf-8")
    entries = yaml.safe_load(text)["entries"] if yaml is not None else craft_entries_subset(text)
    for entry in entries:
        missing = [k for k in CRAFT_FIELDS if k not in entry]
        if missing:
            raise ValueError(f"Craft {entry.get('id')!r} lacks {', '.join(missing)}")
        for axis, values in entry["axes"].items():
            allowed = TRACKS if axis == "track" else AXES.get(axis)
            if allowed is None or not set(values) <= set(allowed):
                raise ValueError(f"Craft {entry['id']!r} has a bad axes hint {axis}={values!r}")
        entry["_words"] = frozenset(re.findall(r"\w+", " ".join((entry["id"], entry["family"], entry["directive"])).casefold()))
        entry["_wire"] = {"id": entry["id"], "term": entry["term_zh"], "directive": entry["directive"]}
    return {entry["id"]: entry for entry in entries}

def select_craft_directives(surface, axes=None, intent="", track=None, limit=6):
    """Rank the craft lexicon for this context; returns up to `limit` {id, term, directive} items."""
    return [dict(item) for item in _ranked_crafts(surface, tuple(sorted((axes or {}).items())), intent, track, limit)]

@lru_cache(maxsize=4096)
def _ranked_crafts(surface, axes_items, intent, track, limit):
    axes = dict(axes_items)
    query = frozenset(re.findall(r"\w+", intent.casefold()))
    static = axes.get("medium") in STATIC_MEDIA
    print_precise = axes.get("medium") == "print" and axes.get("tone") == "precise"
    pool = []
    for order, entry in enumerate(craft_lexicon().values()):
        if surface not in entry["surfaces"] or "media" in entry and (surface != "html" or static):
            continue
        if print_precise and entry["id"] == "figure-ground-elevation":
            continue
        hints = entry["axes"]
        score = (2 * sum(value in hints.get(axis, ()) for axis, value in axes.items())
                 + 3 * (track in hints.get("track", ())) + len(query & entry["_words"])
                 + (entry["surfaces"] == [surface]))
        pool.append((score, order, entry))
    picked, families = [], Counter()
    while pool and len(picked) < limit:
        # Family diversity breaks near-ties: each earlier pick from the same family costs one point.
        best = max(pool, key=lambda item: (item[0] - families[item[2]["family"]], -item[1]))
        pool.remove(best)
        families[best[2]["family"]] += 1
        picked.append(best[2]["_wire"])
    return tuple(picked)

def pack_crafts(result, crafts, limit=None):
    """Append the longest top-ranked prefix of crafts that keeps the payload within limit; never drops core fields."""
    limit = WIRE_LIMIT if limit is None else limit
    room = limit - wire_size(result) - len(',"craft_directives":[]')
    packed = []
    for item in crafts:
        room -= wire_size(item) + bool(packed)
        if room < 0:
            break
        packed.append(item)
    if packed:
        result["craft_directives"] = packed
    return len(packed)

def _track_profile(axes):
    if axes.get("medium") == "social" or (
        axes.get("audience") == "public" and axes.get("task") == "persuade" and axes.get("density") == "sparse"
    ):
        return "social_amplify"
    return "instrument_distill"

def format_placeholder_guard(unknowns, max_bytes=None):
    items = [str(u).strip() for u in (unknowns or []) if str(u).strip()]
    if not items:
        return None
    prefix = "Do not fabricate unknowns; mark explicitly as [TBD]: "
    short = "Do not fabricate unknowns; mark explicitly as [TBD]."
    encoded_len = lambda s: len(compact(s).encode("utf-8"))
    full = prefix + "; ".join(items)
    if max_bytes is None or encoded_len(full) <= max_bytes:
        return full
    if encoded_len(short) > max_bytes:
        s = short
        while s and encoded_len(s + "...") > max_bytes:
            s = s[:-1]
        return (s + "...") if s else ""
    chosen = []
    for item in items:
        trial = prefix + "; ".join([*chosen, item])
        rem = len(items) - len(chosen) - 1
        suffix = f" (+{rem} more)" if rem else ""
        if encoded_len(trial + suffix) <= max_bytes:
            chosen.append(item)
        else:
            break
    if chosen:
        rem = len(items) - len(chosen)
        suffix = f" (+{rem} more)" if rem else ""
        cand = prefix + "; ".join(chosen) + suffix
        if encoded_len(cand) <= max_bytes:
            return cand
        return prefix + "; ".join(chosen) + "..."
    first_item = items[0]
    lo, hi = 0, len(first_item)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if encoded_len(f"{prefix}{first_item[:mid]}...") <= max_bytes:
            lo = mid
        else:
            hi = mid - 1
    return f"{prefix}{first_item[:lo]}..." if lo > 0 else short

def lookup_axes(surface, axes, intent="", flags="", brand=None, evidence=None, track=None, unknowns=None):
    print_precise = axes.get("medium") == "print" and axes.get("tone") == "precise"
    candidates = rank_mechanisms(axes, intent)
    kept, resolved = resolve_conflicts(axes, candidates)
    if print_precise:
        kept = [m for m in kept if m["id"] != "warm-editorial-ground"]
        resolved = [r for r in resolved if r.get("winner") != "warm-editorial-ground"]
    shown = kept[:3]
    shown_ids = {m["id"] for m in shown}
    kept_ids = {m["id"] for m in kept}
    query = set(re.findall(r"\w+", intent.casefold()))
    lens_score = lambda c: (3 * len(shown_ids & set(c.get("mechanisms", []))) + len(kept_ids & set(c.get("mechanisms", [])))
                            + len(query & set(re.findall(r"\w+", " ".join((c["id"], c["rhetorical_intent"], c["title"])).casefold()))))
    eligible = eligible_cards(surface, flags, evidence)
    if print_precise:
        eligible = [c for c in eligible if c["id"] != "html-cinematic-launch-narrative"]
    lenses = sorted(eligible, key=lens_score, reverse=True)[:2]
    result = {"axes": axes,
              "track_profile": _track_profile(axes),
              "mechanisms": [{k: m[k] for k in ("id", "why", "move", "not_when")} for m in shown],
              "lenses": [{k: c[k] for k in ("id", "when_not_to_use")} for c in lenses],
              "brand": brand_digest(brand, axes, kept_ids) if brand else None, "resolved": resolved}
    if wire_size(result) > WIRE_LIMIT:
        for ruling in resolved:
            ruling.pop("note", None)  # The full case remains accessible through its rule ID.
    # A winner already has a retrievable ID in resolved. Collapse its expansion without spending bytes on a duplicate ID.
    winner_ids = {mid for ruling in resolved for mid in ruling.get("ids", [ruling["winner"]])}
    def omitted_mechanism(m):
        return None if m["id"] in winner_ids else m["id"]
    drop_steps = [pop_at("mechanisms", 2, omitted_mechanism), pop_at("lenses", 1),
                  pop_at("ban", 1, lambda _: "brand.ban2", "brand"), pop_at("mechanisms", 1, omitted_mechanism),
                  pop_at("lenses", 0), pop_at("ban", 0, lambda _: "brand.ban1", "brand")]
    fit(result, drop_steps)
    full_guard = format_placeholder_guard(unknowns)
    if full_guard:
        key_bytes = len(',"placeholder_guard":')
        if wire_size({**result, "placeholder_guard": full_guard}) > WIRE_LIMIT:
            for ruling in resolved:
                ruling.pop("note", None)
        room = WIRE_LIMIT - wire_size(result) - key_bytes
        min_guard = format_placeholder_guard(unknowns, max_bytes=60)
        if room < len(compact(min_guard).encode("utf-8")):
            result["placeholder_guard"] = min_guard
            fit(result, drop_steps)
            base_size = wire_size({k: v for k, v in result.items() if k != "placeholder_guard"})
            room = WIRE_LIMIT - base_size - key_bytes
        guard = format_placeholder_guard(unknowns, max_bytes=min(240, max(0, room)))
        if guard and wire_size({**result, "placeholder_guard": guard}) <= WIRE_LIMIT:
            result["placeholder_guard"] = guard
    note = companion("prism_ledger").avoid_recent(companion("prism_env").state_home())
    if note:
        if wire_size({**result, "avoid_recent": note}) > WIRE_LIMIT and any("note" in r for r in resolved):
            trimmed_r = [{k: v for k, v in r.items() if k != "note"} for r in resolved]
            if wire_size({**result, "resolved": trimmed_r, "avoid_recent": note}) <= WIRE_LIMIT:
                for ruling in resolved:
                    ruling.pop("note", None)
        if wire_size({**result, "avoid_recent": note}) <= WIRE_LIMIT:
            result["avoid_recent"] = note
    # Crafts take only leftover bytes. Ruling notes yield to them only if doing so admits more crafts.
    crafts = select_craft_directives(surface, axes, intent, track)
    before_count = pack_crafts(dict(result), crafts)
    if any("note" in ruling for ruling in resolved) and before_count < len(crafts):
        trimmed = {**result, "resolved": [{k: v for k, v in r.items() if k != "note"} for r in resolved]}
        if pack_crafts(trimmed, crafts) > before_count:
            for ruling in resolved:
                ruling.pop("note", None)
            before_count = pack_crafts(dict(result), crafts)
    if (0 < before_count < min(5, len(crafts)) and len(result["mechanisms"]) == 3
            and result["mechanisms"][2]["id"] in winner_ids):
        collapsed = {**result, "mechanisms": result["mechanisms"][:2]}
        if pack_crafts(collapsed, crafts) >= min(5, len(crafts)):
            result["mechanisms"].pop(2)
    pack_crafts(result, crafts)
    return result

def explain(rule_id):
    for catalog in CATALOG:
        card = next((c for c in cards(catalog) if c["id"] == rule_id), None)
        if card is not None:
            return {"kind": "card", **card}
    craft = craft_lexicon().get(rule_id)
    if craft is not None:
        return {"kind": "craft", **{k: craft[k] for k in (*CRAFT_FIELDS, "media") if k in craft}}
    if rule_id in REFLEX_RULES:
        harm, fix = REFLEX_RULES[rule_id]
        return dict(kind="reflex", id=rule_id, harm=harm, fix=fix, waivable=True)
    if rule_id in SAFETY_RULES:
        metric, severity, mechanism, harm, fix = SAFETY_RULES[rule_id]
        return dict(kind="diagnostic", id=rule_id, metric=metric, harm=harm, fix=fix, mechanism=mechanism,
                    confidence="measured", severity=severity, waivable=True)
    if rule_id in PACK_RULES:
        metric, severity, mechanism, harm, fix = PACK_RULES[rule_id]
        return dict(kind="diagnostic", id=rule_id, metric=metric, harm=harm, fix=fix, mechanism=mechanism,
                    confidence="measured", severity=severity, waivable=True)
    if rule_id in LAUNCH_RULES:
        metric, severity, mechanism, harm, fix = LAUNCH_RULES[rule_id]
        return dict(kind="diagnostic", id=rule_id, metric=metric, harm=harm, fix=fix, mechanism=mechanism,
                    confidence="measured", severity=severity, waivable=True)
    if rule_id == "hard:assets":
        return dict(kind="boundary", id=rule_id, finding="B-assets", waivable=False)
    if rule_id.startswith("brand:"):
        return {"kind": "brand", **brand_rules(rule_id[len("brand:"):])}
    if rule_id.startswith("hard:") and rule_id[5:] in BOUNDARY:
        return {"kind": "boundary", "id": rule_id, "finding": BOUNDARY[rule_id[5:]], "waivable": False,
                "conflicts": [r["id"] for r in causal()["conflicts"] if rule_id in r["between"]]}
    index = causal()["index"]
    if rule_id not in index:
        raise ValueError(f"Unknown rule id {rule_id!r}; valid: {', '.join(index)}, brand:<name>")
    record = public(index[rule_id])
    if rule_id in {m["id"] for m in causal()["mechanisms"]}:
        return {"kind": "mechanism", **record,
                "conflicts": [r["id"] for r in causal()["conflicts"] if rule_id in r["between"]],
                "diagnostics": [d["id"] for d in causal()["diagnostics"] if d["mechanism"] == rule_id],
                "lenses": [c["id"] for key in ("deck-lenses", "html-lenses") for c in cards(key) if rule_id in c.get("mechanisms", [])]}
    if rule_id in {r["id"] for r in causal()["conflicts"]}:
        return {"kind": "conflict", **{k: v for k, v in record.items() if k != "cases"},
                "cases": [{k: v for k, v in c.items() if not k.startswith("_")} for c in index[rule_id]["cases"]]}
    return {"kind": "diagnostic", **record}

def contrast_issue(text, fg, bg, size_px):
    ratio, floor = contrast_ratio(fg, bg), 3 if size_px >= 24 else 4.5
    if ratio < floor:
        return dict(text=text[:100], foreground=fg, background=bg, ratio=round(ratio, 3), minimum=floor)

def contrast_ratio(fg, bg):
    dark, light = sorted((luminance(fg), luminance(bg)))
    return (light + .05) / (dark + .05)

def salient_foreground(fg, bg, size):
    rgb = bytes.fromhex(fg[1:])
    prominent = size >= 24 or (size >= 16 and max(rgb) - min(rgb) >= 32)
    return prominent and contrast_ratio(fg, bg) >= (3 if size >= 24 else 4.5)

def _is_accent_color(hex_color):
    rgb = bytes.fromhex(hex_color[1:])
    return max(rgb) - min(rgb) >= 32 and companion("prism_color").hex_oklch(hex_color)[1] >= 0.03

def area_stats(counts):
    total = sum(counts.values())
    shares = {k: round(v / total, 6) for k, v in counts.most_common()} if total else {}
    accent = sum(v for k, v in counts.items() if _is_accent_color(k))
    return dict(ui_color_shares=shares, ui_accent_share=round(accent / total, 6) if total else 0,
                neutral_share=round(1 - accent / total, 6) if total else 0)

def facts_from(lines, slide=None):
    result = []
    for text in dict.fromkeys(filter(None, lines)):
        matches = METRIC.findall(text)
        if matches:
            units = dict.fromkeys(u for n in matches for u in re.findall(r"[^\d\s.,+−-]+", n))
            result.append(dict(id=f"s{slide or 0}-f{len(result)+1}", text=text, unit=" ".join(units),
                               period=" ".join(PERIOD.findall(text)), qualifier=" ".join(QUALIFIER.findall(text)), source_slide=slide))
    return result

def first(node, path):
    hits = node.xpath(path) if node is not None else []
    return hits[0] if hits else None

def font_pair_issue(run, theme, label):
    missing = []
    for tag, name in (("latin", "Latin"), ("ea", "East Asian")):
        face = run.xpath(f"./a:rPr/a:{tag}/@typeface")
        value = face[0].strip() if face else ""
        if value.startswith(("+mn-", "+mj-")):
            family = "minorFont" if value.startswith("+mn-") else "majorFont"
            value = next((f for f in theme.xpath(f".//a:{family}/a:{tag}/@typeface") if f.strip()), "")
        if not value:
            missing.append(name)
    if missing:
        return f"{label} {''.join(run.xpath('./a:t/text()'))[:40]}: missing {', '.join(missing)}"

PLATFORM_FACES = {
    "macOS": r"pingfang (sc|tc|hk)|songti (sc|tc)|stsong|stheiti|heiti (sc|tc)|hiragino (sans( gb)?|kaku gothic pro[nw]?.*|mincho pro.*)|apple(sd)? gothic|apple sd gothic neo|苹方[- ]?(简|繁|港)|蘋方[- ]?(簡|繁|港)",
    "Windows": r"microsoft (yahei|jhenghei)( ui)?|dengxian|simsun(-extb)?|nsimsun|simhei|pmingliu|mingliu|meiryo( ui)?|yu (gothic|mincho)( ui)?|malgun gothic|微软雅黑|微軟正黑體|宋体|黑体|等线",
    "Linux": r"noto (sans( mono)?|serif) (cjk )?(sc|tc|hk|jp|kr)|source han (sans|serif|mono)( (cn|sc|tc|hc|hk|jp|kr|k|j))?|wenquanyi (zen hei|micro hei)|文泉驿(正黑|微米黑)|思源(黑体|宋体|黑體|宋體).*",
}

def font_stack_issues(voices):
    issues = []
    for voice in voices:
        faces = [f.strip().casefold() for f in voice["family"].split(",")]
        generic = {"serif", "sans-serif", "monospace", "system-ui", "cursive", "fantasy", "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded"}
        end = next((i for i, f in enumerate(faces) if f in generic), len(faces))
        names = [f.strip("\"'") for f in faces[:end]]
        missing = [platform for platform, pattern in PLATFORM_FACES.items()
                   if not any(re.fullmatch(pattern, name) for name in names)]
        if end == len(faces):
            missing.append("generic")
        if missing:
            issues.append(f"{voice['role']} {voice['sample']} [{voice['family']}]: missing {', '.join(missing)}")
    return issues

def raster_fill(element, path, part):
    """Prefer an embedded SVG over its legacy PNG fallback."""
    if element.xpath(path+"//*[local-name()='svgBlip']"):
        return False
    return any(part.related_part(rid).content_type not in ("image/svg+xml", "image/x-emf", "image/x-wmf")
               for rid in element.xpath(path+"/a:blip/@r:embed"))

def color(node, palette, default):
    if node is None:
        return default
    child = next((c for c in node if c.tag.rsplit("}", 1)[-1] in ("srgbClr", "schemeClr", "sysClr")), None)
    if child is None:
        return default
    key = child.get("lastClr") or child.get("val")
    value = palette.get(key, key)
    if not re.fullmatch("[a-fA-F0-9]{6}", value):
        return default
    h, lum, sat = colorsys.rgb_to_hls(*(v / 255 for v in bytes.fromhex(value)))
    for transform in child:
        kind = transform.tag.split("}")[-1]
        if kind in ("lumMod", "lumOff", "tint", "shade"):
            n = int(transform.get("val")) / 100000
            lum = {"lumMod": lum*n, "lumOff": lum+n, "tint": lum+(1-lum)*n, "shade": lum*n}[kind]
    return "#" + bytes(round(v*255) for v in colorsys.hls_to_rgb(h, min(1, max(0, lum)), sat)).hex().upper()

def chart_labels(space, series_node, data):
    """Select the text exposed by legends, category ticks and configured data labels from the native chart."""
    plot = series_node.getparent()
    labels = []
    pie = plot.tag.rsplit("}", 1)[-1] in ("pieChart", "pie3DChart", "doughnutChart")
    categories = data["categories"]
    if space.xpath(".//c:legend"):
        labels.extend(categories if pie else [data["name"]])
    for axis in space.xpath(".//c:catAx | .//c:dateAx"):
        if (axis.xpath("./c:axId/@val")[0] in plot.xpath("./c:axId/@val") and
                not axis.xpath("./c:delete[@val='1' or @val='true'] | ./c:tickLblPos[@val='none']")):
            skip = axis.xpath("./c:tickLblSkip/@val")
            labels.extend(categories[::max(1, int(skip[0]) if skip else 1)])
    plot_labels, series_labels = first(plot, "./c:dLbls"), first(series_node, "./c:dLbls")
    if plot_labels is not None or series_labels is not None:
        for i, (category, value) in enumerate(zip_longest(categories, data["values"])):
            settings = {}
            for group in (plot_labels, series_labels):
                if group is None:
                    continue
                for node in (group, first(group, f"./c:dLbl[c:idx/@val='{i}']")):
                    if node is not None:
                        settings.update({el.tag.rsplit("}", 1)[-1]: el.get("val") for el in node})
            if settings.get("delete") in ("1", "true") or "tx" in settings:
                continue
            for flag, text in (("showVal", value), ("showCatName", category), ("showSerName", data["name"])):
                if settings.get(flag) in ("1", "true"):
                    labels.append(text)
    return [s for s in labels if s]

def deck(path, visible_only=False, asset_scan=False):
    from PIL import Image, ImageDraw
    from pptx import Presentation
    from pptx.oxml import parse_xml
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.enum.shapes import MSO_SHAPE_TYPE as ST
    slides, topics = [], defaultdict(list)
    with ZipFile(path) as package:
        media = sorted("/"+i.filename for i in package.infolist() if i.filename.startswith("ppt/media/") and not i.is_dir())
    presentation = Presentation(path)
    width, height = presentation.slide_width, presentation.slide_height
    all_colors, violations, geometry, sizes = Counter(), [], [], []
    borders = rasters = first_view_anchors = 0
    font_issues = []
    for index, slide in enumerate(presentation.slides, 1):
        slide_visible = slide._element.get("show") not in ("0", "false")
        if visible_only and not slide_visible:
            continue
        layout, master = slide.slide_layout, slide.slide_layout.slide_master
        theme = parse_xml(master.part.part_related_by(RT.THEME).blob)
        scheme = first(theme, ".//a:clrScheme")
        palette = {x.tag.split("}")[-1]: x[0].get("lastClr") or x[0].get("val") for x in scheme}
        for owner, expr in ((master, "./p:clrMap"), (layout, ".//a:overrideClrMapping"), (slide, ".//a:overrideClrMapping")):
            mapping = first(owner._element, expr)
            if mapping is not None:
                palette.update({k: palette[v] for k, v in mapping.attrib.items() if v in palette})
        bg, image_bg = "#FFFFFF", False
        for owner in (master, layout, slide):
            bg = color(first(owner._element, "./p:cSld/p:bg/p:bgPr/a:solidFill|./p:cSld/p:bg/p:bgRef"), palette, bg)
            if owner._element.xpath("./p:cSld/p:bg"):
                image_bg = raster_fill(owner._element, "./p:cSld/p:bg/p:bgPr/a:blipFill", owner.part)
        if image_bg:
            rasters += 1
            geometry.append([f"{index}/background", "full_slide_raster"])
        canvas = Image.new("RGB", (400, max(1, round(400*height/width))), bg)
        occupied = Image.new("1", canvas.size)
        runs, tables, charts, paragraphs, slide_sizes = [], [], [], [], []
        visible_lines = []
        drawn_texts = []
        asset_pictures, asset_text = [], []
        if asset_scan and image_bg:
            asset_pictures.append(dict(id="background", shape="background", slide=index, box=[0,0,1,1], order=-1,
                                       bound=False, full_slide=True, label=f"{index}/background"))
        fills, fonts, counts = Counter(), Counter(), Counter()
        title_shape = slide.shapes.title
        title = title_shape.text if title_shape is not None else ""
        def visit(shapes, project=lambda x, y: (x, y), parent_visible=slide_visible, group_ancestors=()):
            nonlocal borders, rasters, first_view_anchors
            for shape in shapes:
                counts["shapes"] += 1
                shown = parent_visible and not shape._element.xpath("./*/p:cNvPr[@hidden='1' or @hidden='true']")
                if visible_only and not shown:
                    continue
                left, top, width_emu, height_emu = shape.left, shape.top, shape.width, shape.height
                angle = math.radians(shape.rotation)
                cos, sin = math.cos(angle), math.sin(angle)
                def point(u, v):
                    dx, dy = u-width_emu/2, v-height_emu/2
                    return project(left+width_emu/2+dx*cos-dy*sin, top+height_emu/2+dx*sin+dy*cos)
                if shape.shape_type == ST.GROUP:
                    xf = shape._element.grpSpPr.xfrm
                    def group_point(u, v):
                        u = (u-xf.chOff.x)*width_emu/(xf.chExt.cx or 1)
                        v = (v-xf.chOff.y)*height_emu/(xf.chExt.cy or 1)
                        return point(width_emu-u if xf.flipH else u, height_emu-v if xf.flipV else v)
                    visit(shape.shapes, group_point, shown, group_ancestors + (id(shape._element),))
                    continue
                xs, ys = zip(*(point(u, v) for u in (0, width_emu) for v in (0, height_emu)))
                x, y, w, h = min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys)
                on_slide = shown and x < width and y < height and x+w > 0 and y+h > 0
                label = f"{index}/{shape.name}"
                tol = 25400  # 2 pt in English Metric Units
                if min(x, y) < -tol or x+w > width+tol or y+h > height+tol:
                    geometry.append([label, "out_of_bounds"])
                props = shape._element
                fill = None if props.xpath("./p:spPr/a:noFill") else color(first(props, "./p:spPr/a:solidFill|./p:style/a:fillRef"), palette, None)
                picture = shape.shape_type == ST.PICTURE or bool(props.xpath("./p:blipFill/a:blip|./p:spPr/a:blipFill/a:blip"))
                cur_id = id(props)
                solid_node = None if props.xpath("./p:spPr/a:noFill") else first(props, "./p:spPr/a:solidFill")
                blip_node = first(props, "./p:blipFill/a:blip|./p:spPr/a:blipFill/a:blip")
                style_fill = None
                if solid_node is None and blip_node is None and not props.xpath("./p:spPr/a:noFill|./p:spPr/a:gradFill|./p:spPr/a:pattFill"):
                    fr = first(props, "./p:style/a:fillRef")
                    if fr is not None and fr.get("idx", "0") != "0":
                        style_fill = fr
                is_full_slide_raster = (
                    picture and x <= tol and y <= tol and x+w >= width-tol and y+h >= height-tol
                    and any(raster_fill(props, p, slide.part) for p in ("./p:blipFill", "./p:spPr/a:blipFill"))
                )
                opaque_blocker = False
                if shown and w > 0 and h > 0 and not is_full_slide_raster and not props.tag.endswith("cxnSp") and shape.shape_type != ST.LINE:
                    if solid_node is not None:
                        alpha_vals = solid_node.xpath("./*/a:alpha/@val")
                        opaque_blocker = (int(alpha_vals[0]) / 100000 if alpha_vals else 1.0) >= 0.85
                    elif blip_node is not None:
                        alpha_vals = blip_node.xpath("./a:alphaModFix/@amt")
                        opaque_blocker = (int(alpha_vals[0]) / 100000 if alpha_vals else 1.0) >= 0.85
                    elif style_fill is not None:
                        alpha_vals = style_fill.xpath("./*/a:alpha/@val")
                        opaque_blocker = (int(alpha_vals[0]) / 100000 if alpha_vals else 1.0) >= 0.85
                if opaque_blocker:
                    for prev_label, (px0, py0, px1, py1), prev_id, prev_anc in drawn_texts:
                        if prev_id in group_ancestors or cur_id in prev_anc:
                            continue
                        ix = max(0, min(px1, x + w) - max(px0, x))
                        iy = max(0, min(py1, y + h) - max(py0, y))
                        prev_area = (px1 - px0) * (py1 - py0)
                        if prev_area > 0 and (ix * iy) / prev_area >= 0.35:
                            geometry.append([prev_label, "occluded_by", label])
                if shown and shape.has_text_frame and shape.text.strip() and w > 0 and h > 0:
                    drawn_texts.append((label, (x, y, x + w, y + h), cur_id, group_ancestors))
                asset_text_entry = None
                if asset_scan and on_slide:
                    entry = dict(shape=shape.name, slide=index, box=[x/width,y/height,(x+w)/width,(y+h)/height],
                                 order=counts["shapes"])
                    if picture and any(raster_fill(props, xp, slide.part) for xp in ("./p:blipFill","./p:spPr/a:blipFill")):
                        asset_pictures.append(dict(id=label, bound=False, full_slide=bool(is_full_slide_raster),
                                                   label=label, **entry))
                    if shape.has_table or shape.has_chart or (shape.has_text_frame and shape.text.strip()):
                        asset_text_entry = entry
                        asset_text.append(entry)
                box = [round(x/width*canvas.width), round(y/height*canvas.height),
                       round((x+w)/width*canvas.width)-1, round((y+h)/height*canvas.height)-1]
                text_bg = fill or bg
                if shape.has_text_frame and fill is None and box[2] >= box[0] and box[3] >= box[1]:
                    # A transparent text box reads against whatever is already painted beneath it (Z-order).
                    under = canvas.crop((max(0, box[0]), max(0, box[1]), min(canvas.width, box[2]+1), min(canvas.height, box[3]+1)))
                    if under.width > 0 and under.height > 0:
                        text_bg = "#" + bytes(max(under.getcolors(under.width*under.height))[1]).hex().upper()
                if box[2] >= box[0] and box[3] >= box[1]:
                    ImageDraw.Draw(occupied).rectangle(box, fill=1)
                    if fill or picture:
                        ImageDraw.Draw(canvas).rectangle(box, fill=fill or bg)
                if fill:
                    fills[fill] += 1
                # Only card-sized bordered containers count; lines, connectors, arrows and small badges do not.
                borders += int(bool(props.xpath("./p:spPr/a:ln[not(a:noFill)]")) and not props.tag.endswith("cxnSp")
                               and shape.shape_type not in (ST.LINE, ST.FREEFORM) and w >= width*0.13 and h >= height*0.12)
                if picture:
                    counts["images"] += 1
                    if is_full_slide_raster:
                        rasters += 1
                        geometry.append([label, "full_slide_raster"])
                elif shape.has_table or shape.has_chart or shape.has_text_frame or shape.shape_type in (ST.LINE, ST.FREEFORM):
                    counts["native_shapes"] += int(not (shape.has_table or shape.has_chart))
                frames = [(shape.text_frame, text_bg)] if shape.has_text_frame else []
                if shape.has_table:
                    tables.append([[c.text for c in row.cells] for row in shape.table.rows])
                    if on_slide:
                        visible_lines.extend(" | ".join(c.text for c in row.cells if not c.is_spanned) for row in shape.table.rows)
                    frames += [(c.text_frame, color(first(c._tc, "./a:tcPr/a:solidFill"), palette, fill or bg))
                               for c in shape.table.iter_cells() if not c.is_spanned]
                if shape.has_chart:
                    series = []
                    space = shape.chart._chartSpace
                    if on_slide:
                        if visible_only:
                            for run in space.xpath(".//c:rich/a:p/a:r[a:t]"):
                                issue = font_pair_issue(run, theme, label)
                                if issue:
                                    font_issues.append(issue)
                        for p in space.xpath(".//c:title/c:tx/c:rich/a:p | .//c:dLbl/c:tx/c:rich/a:p"):
                            visible_lines.append("".join(p.xpath(".//a:t/text()")))
                    for s in space.xpath(".//c:ser"):
                        def values(expr):
                            points = {int(n.getparent().get("idx")): n.text for n in s.xpath(expr)}
                            return [points.get(i) for i in range(max(points, default=-1)+1)]
                        series.append(dict(name="".join(s.xpath("./c:tx//c:v/text()")), categories=values("./c:cat//c:pt/c:v"),
                                           values=values("./c:val//c:pt/c:v|./c:yVal//c:pt/c:v"), x_values=values("./c:xVal//c:pt/c:v")))
                        if on_slide:
                            visible_lines.extend(chart_labels(space, s, series[-1]))
                    charts.append(series)
                shape_runs = []
                for frame_idx, (frame, back) in enumerate(frames):
                    nowrap = False
                    if shown and shape.has_text_frame and not shape.has_table and frame_idx == 0:
                        body_pr = first(frame._txBody, "./a:bodyPr")
                        nowrap = (frame.word_wrap is False) or (body_pr is not None and body_pr.get("wrap") == "none")
                    nowrap_reported = False
                    for p in frame.paragraphs:
                        if not shape.has_table:
                            paragraphs.append(p.text)
                            if on_slide:
                                visible_lines.append(p.text)
                        level = f"a:lvl{p.level+1}pPr/a:defRPr"
                        role = "title" if shape == title_shape else "body" if shape.is_placeholder else "other"
                        base = layout.placeholders.get(idx=shape.placeholder_format.idx) if shape.is_placeholder else None
                        styles = [first(p._p, "./a:pPr/a:defRPr"), first(frame._txBody, "./a:lstStyle/"+level),
                                  first(base._element, "./p:txBody/a:lstStyle/"+level) if base is not None else None,
                                  first(master._element, "./p:txStyles/p:"+role+"Style/"+level)]
                        para_lines = [0.0] if nowrap and not nowrap_reported else None
                        narrow_chars = " iIl1|!.,;:'\"()[]{}"
                        def _seg_width_pt(seg, pt):
                            w_pt = 0.0
                            for ch in seg:
                                if CJK.match(ch):
                                    w_pt += 1.0 * pt
                                elif ch in narrow_chars:
                                    w_pt += 0.30 * pt
                                else:
                                    w_pt += 0.58 * pt
                            return w_pt
                        for run in p.runs:
                            if para_lines is not None and run.text:
                                r_chain = [n for n in [first(run._r, "./a:rPr"), *styles] if n is not None]
                                r_size = next((int(n.get("sz"))/100 for n in r_chain if n.get("sz")), 18)
                                for seg_i, seg in enumerate(run.text.split("\n")):
                                    if seg_i > 0:
                                        para_lines.append(0.0)
                                    para_lines[-1] += _seg_width_pt(seg, r_size)
                            if not run.text.strip():
                                continue
                            if visible_only and on_slide:
                                issue = font_pair_issue(run._r, theme, label)
                                if issue:
                                    font_issues.append(issue)
                            chain = [n for n in [first(run._r, "./a:rPr"), *styles] if n is not None]
                            fg = color(first(props, "./p:style/a:fontRef"), palette, "#"+palette.get("tx1", "000000"))
                            for n in reversed(chain):
                                fg = color(first(n, "./a:solidFill"), palette, fg)
                            size = next((int(n.get("sz"))/100 for n in chain if n.get("sz")), 18)
                            bold_val = next((n.get("b") for n in chain if n.get("b") is not None), None)
                            shape_runs.append(dict(font_pt=size, bold=bold_val in ("1", "true")))
                            ea = next((v for n in chain for v in n.xpath("./a:ea/@typeface") if v.strip()), None)
                            if ea in ("+mn-ea", "+mj-ea"):
                                family = "minorFont" if ea == "+mn-ea" else "majorFont"
                                ea = next((v for v in theme.xpath(f".//a:{family}/a:ea/@typeface") if v.strip()), None)
                            if CJK.search(run.text) and not ea:
                                geometry.append([label, "missing_east_asian_font", run.text[:80]])
                            issue = contrast_issue(run.text, fg, back, size*4/3)
                            if issue:
                                violations.append(dict(location=label, **issue))
                            if visible_only and not slides and on_slide:
                                if role == "title" or size >= 24 or METRIC.search(run.text):
                                    first_view_anchors += salient_foreground(fg, back, size*4/3)
                            slide_sizes.append(size)
                            fonts[fg] += len(run.text)
                            runs.append(dict(text=run.text, font_pt=size, color=fg, east_asian_font=ea))
                        if para_lines is not None and p.text.strip():
                            if max(para_lines) == 0.0:
                                fallback_size = next((int(n.get("sz"))/100 for n in styles if n is not None and n.get("sz")), 18)
                                for seg in p.text.split("\n"):
                                    para_lines.append(_seg_width_pt(seg, fallback_size))
                            max_line_emu = max(para_lines) * 12700
                            if (w > 0 and max_line_emu > w * 1.08) or (x + max_line_emu > width + tol):
                                geometry.append([label, "text_overflow_nowrap", p.text.strip()[:60]])
                                nowrap_reported = True
                if asset_text_entry is not None and shape_runs:
                    asset_text_entry["runs"] = shape_runs
                    asset_text_entry["font_pt"] = min(r["font_pt"] for r in shape_runs)
                    asset_text_entry["bold"] = all(r["bold"] for r in shape_runs)
        visit(slide.shapes)
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        notes = notes.text if notes is not None else ""
        embedded = sorted({str(r.target_part.partname) for r in slide.part.rels.values()
                           if not r.is_external and "/media/" in str(r.target_part.partname)})
        title = title or next((s for s in paragraphs if s.strip()), "")
        if title:
            topics[" ".join(title.casefold().split())].append(index)
        chart_text = [" | ".join(filter(None, (s["name"], category, value))) for group in charts for s in group
                      for category, value in zip_longest(s["categories"] or s["x_values"], s["values"])]
        lines = paragraphs + [" | ".join(row) for table in tables for row in table] + chart_text
        fact_tuples = facts_from(visible_lines+notes.splitlines(), index) if slide_visible else []
        for fact in fact_tuples:
            if fact["text"] not in visible_lines:
                fact["scope"] = "notes"
        slides.append(dict(slide=index, title=title, text_runs=runs, tables=tables, charts=charts, notes=notes, media=embedded,
                           **({"asset_pictures":asset_pictures, "asset_text":asset_text} if asset_scan else {}),
                           fact_tuples=fact_tuples, text="\n".join(lines), visible_text="\n".join(visible_lines), shape_count=counts["shapes"],
                           native_shapes=counts["native_shapes"], native_tables=len(tables), native_charts=len(charts),
                           media_images=counts["images"], background_fill=bg, whitespace_estimate=round(occupied.histogram()[0]/(canvas.width*canvas.height), 4),
                           dominant_fills=dict(fills.most_common(8)), dominant_font_colors=dict(fonts.most_common(8)),
                           missing_ea=[g[0] for g in geometry if g[0].startswith(f"{index}/") and g[1]=="missing_east_asian_font"]))
        sizes.extend(slide_sizes)
        all_colors.update({"#"+bytes(rgb).hex().upper(): n for n, rgb in canvas.getcolors(canvas.width*canvas.height)})
    return dict(slides=slides, duplicate_topics={k:v for k,v in topics.items() if len(v)>1}, media=media,
                unparsed_media_count=len(media), geometry=geometry, contrast=violations, full_slide_rasters=rasters,
                telemetry={**area_stats(all_colors), "bordered_container_count": borders}, sizes=sizes,
                primary_anchor_count=first_view_anchors, font_issues=font_issues)

# DOM text ranges avoid reporting parent/child boxes or adjacent inline spans as collisions.
# Range rectangles describe layout even when a scrollport has clipped away the ink.
DOM_CLIPPING = r"""
  function selector(e) {
    const path = [];
    for (let p=e; p; p=p.parentElement) {
      if (p.id) { path.unshift('#'+CSS.escape(p.id)); break; }
      if (!p.parentElement) { path.unshift(p.localName); break; }
      path.unshift(p.localName+':nth-child('+([...p.parentElement.children].indexOf(p)+1)+')');
    }
    return path.join(' > ');
  }
  const clips = new Set(['hidden','auto','scroll','clip']);
  function clipRect(r, ancestor, stop = null) {
    let {left, right, top, bottom} = r;
    for (let p = ancestor; p && p !== stop; p = p.parentElement) {
      const s = getComputedStyle(p);
      if (s.display === 'inline' || s.display === 'contents') continue;
      const x = clips.has(s.overflowX), y = clips.has(s.overflowY);
      if (!x && !y) continue;
      const rect = p.getBoundingClientRect();
      if (x) {
        const start = rect.left + p.clientLeft;
        left = Math.max(left, start); right = Math.min(right, start + p.clientWidth);
      }
      if (y) {
        const start = rect.top + p.clientTop;
        top = Math.max(top, start); bottom = Math.min(bottom, start + p.clientHeight);
      }
    }
    return {left, right, top, bottom, width:right-left, height:bottom-top};
  }
  function inViewport(e, r, height = innerHeight) {
    // At mid-scroll the root's layout box moves; the viewport is its scrollport.
    const box = clipRect(r, e.parentElement, document.scrollingElement);
    return Math.min(box.right, innerWidth) > Math.max(box.left, 0) &&
           Math.min(box.bottom, height) > Math.max(box.top, 0);
  }
"""

SVG_TEXT_OVERLAPS = """() => {
  const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const positionedTspan = e => e.tagName.toLowerCase() === 'tspan' && (e.hasAttribute('x') || e.hasAttribute('y'));
  const textIndex = new Map([...document.querySelectorAll('svg text')].map((el, i) => [el, i]));
  const seenNodes = new Set();
  const seenPairs = new Set();
  const pairs = [];
  for (const svg of document.querySelectorAll('svg')) {
    if (!visible(svg) || svg.closest('defs,clipPath,mask,pattern,marker,symbol')) continue;
    const sr = svg.getBoundingClientRect();
    if (sr.width <= 0 || sr.height <= 0) continue;
    const frags = [];
    const walker = document.createTreeWalker(svg, NodeFilter.SHOW_TEXT);
    let node;
    while (node = walker.nextNode()) {
      if (seenNodes.has(node)) continue;
      seenNodes.add(node);
      const txt = node.textContent.trim();
      if (!txt) continue;
      const parent = node.parentElement;
      if (!parent || !visible(parent) || parent.closest('defs,clipPath,mask,pattern,marker,symbol')) continue;
      const owner = parent.closest('text');
      if (!owner || !svg.contains(owner) || !visible(owner)) continue;
      const ownerId = textIndex.get(owner);
      if (ownerId === undefined) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const tr of range.getClientRects()) {
        if (tr.width > 1 && tr.height > 1) frags.push({owner, ownerId, parent, tr, txt});
      }
    }
    for (let i = 0; i < frags.length; i++) {
      for (let j = i + 1; j < frags.length; j++) {
        const a = frags[i], b = frags[j];
        const sameOwner = a.owner === b.owner;
        if (sameOwner && (a.parent === b.parent || !positionedTspan(a.parent) || !positionedTspan(b.parent))) continue;
        const dx = Math.min(a.tr.right, b.tr.right) - Math.max(a.tr.left, b.tr.left);
        const dy = Math.min(a.tr.bottom, b.tr.bottom) - Math.max(a.tr.top, b.tr.top);
        if (dx > 2 && dy > 2) {
          let key;
          if (sameOwner) {
            const spans = [...a.owner.querySelectorAll('tspan')];
            const ti = spans.indexOf(a.parent), tj = spans.indexOf(b.parent);
            key = a.ownerId + ':t' + Math.min(ti, tj) + '-' + Math.max(ti, tj);
          } else {
            const lo = Math.min(a.ownerId, b.ownerId), hi = Math.max(a.ownerId, b.ownerId);
            key = lo + ':' + hi;
          }
          if (seenPairs.has(key)) continue;
          seenPairs.add(key);
          pairs.push({a: a.txt.slice(0, 60), b: b.txt.slice(0, 60), key});
        }
      }
    }
  }
  return pairs;
}"""

STEP_ORDER_SCAN = r"""() => {
  const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const zh = {'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10};
  const re = /^(第\s*([一二三四五六七八九十]|\d+)\s*步|步骤\s*(\d+)|Step\s*(\d+)\b)/i;
  const steps = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (e.closest('script,style,template,defs,clipPath,mask,pattern,marker,symbol,nav,[role=navigation]') || !visible(e)) continue;
    const own = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
    const m = own.match(re);
    if (!m) continue;
    const isHeading = e.matches('h1,h2,h3,h4,h5,h6,[role=heading]');
    const full = (e.textContent || '').trim();
    if (!isHeading && [...full.replace(m[0], '').trim()].length > 24) continue;
    const r = e.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const raw = m[2] || m[3] || m[4];
    const num = zh[raw] || parseInt(raw, 10);
    if (num >= 1) steps.push({num, top: r.top + window.scrollY});
  }
  return steps;
}"""

DOM_SCAN = r"""forDiagnosis => {""" + DOM_CLIPPING + r"""
  const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const textVisible = e => visible(e) || (getComputedStyle(e).display==='contents' &&
    getComputedStyle(e).visibility==='visible' && e.parentElement && textVisible(e.parentElement));
  const style = e => getComputedStyle(e), walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const srOnly = e => {
    for (let p = e; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      if (p.matches && p.matches('.sr-only,.visually-hidden')) return true;
      const s = style(p);
      if (s.display === 'contents') continue;
      const r = p.getBoundingClientRect();
      if (r.width <= 1 && r.height <= 1 &&
          (s.clip !== 'auto' || s.clipPath !== 'none' || s.overflow === 'hidden' || s.overflowX === 'hidden' || s.overflowY === 'hidden'))
        return true;
    }
    return false;
  };
  const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently:true});
  const colors = new Map(), margins = new Set(), rects = [], runs = [], lines=[];
  const anchorSamples=[], sections=[], opticalMargins=new Map(), textFills=new Set();
  // Keep inline fragments together, but never borrow evidence across sibling rows.
  const regions = new Map(), svgRows = new Map();
  const regionSelector = 'tr,[role=row],.row,[data-row],li,.card,.kpi,.stat,[data-card],[data-fact-region],[role=region],article';
  function bind(region, index) {
    if (!regions.has(region)) regions.set(region, []);
    regions.get(region).push(index);
  }
  let lastBlock, lastHeading, lastLine;
  function rgba(value) {
    if (!colors.has(value)) {
      canvas.clearRect(0,0,1,1); canvas.fillStyle=value; canvas.fillRect(0,0,1,1);
      colors.set(value, [...canvas.getImageData(0,0,1,1).data]);
    }
    return colors.get(value);
  }
  const hex = rgb => '#'+rgb.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('').toUpperCase();
  function painted(e, front) {
    let alpha=front[3]/255, rgb=front.slice(0,3).map(v=>v*alpha);
    for (let p=e;p;p=p.parentElement) {
      const css=style(p), back=rgba(css.backgroundColor), behind=(1-alpha)*back[3]/255;
      rgb=rgb.map((v,i)=>(v+back[i]*behind)*css.opacity);
      alpha=(alpha+behind)*css.opacity;
    }
    return hex(rgb.map(v=>v+255*(1-alpha)));
  }
  function sample(e, rect, fg, size) {
    if (e.closest('nav,button,[aria-hidden="true"],[role="presentation"],[role="none"]')) return;
    const x=Math.max(0,rect.left), y=Math.max(0,rect.top);
    const right=Math.min(innerWidth,rect.right), bottom=Math.min(innerHeight,rect.bottom);
    if (right<=x || bottom<=y) return;
    anchorSamples.push({fg,size,box:[Math.floor(x),Math.floor(y),Math.ceil(right),Math.ceil(bottom)]});
  }
  let node;
  while (node=walker.nextNode()) {
    const e=node.parentElement, text=node.textContent.trim();
    if (e.closest('script,style,template,defs,clipPath,mask,pattern,marker,symbol') || !textVisible(e) || srOnly(e)) continue;
    const range=document.createRange(); range.selectNodeContents(node);
    const boxes=[...range.getClientRects()].filter(r=>r.width>0 && r.height>0);
    if (!boxes.length) continue;
    if (e instanceof SVGElement) {
      // Range isolates the parent's own characters from hidden or relocated tspans.
      const label=e.closest('text'), css=style(e);
      if (!label || css.fill==='none' || Number(css.fillOpacity)===0 ||
          (!css.fill.startsWith('url(') && rgba(css.fill)[3]===0)) continue;
      const svg=label.ownerSVGElement, frame=svg.getBoundingClientRect();
      const box=boxes.find(r=>inViewport(e,r) && r.right>frame.left && r.left<frame.right &&
                             r.bottom>frame.top && r.top<frame.bottom);
      if (!box) continue;
      if (!svgRows.has(svg)) svgRows.set(svg, []);
      const rows=svgRows.get(svg), center=(box.top+box.bottom)/2;
      let row=rows.find(r=>Math.abs(r.center-center)<=Math.min(r.height,box.height)*.4);
      if (!row) {
        row={center,height:box.height,index:lines.length};
        rows.push(row);
        bind(row,row.index);
        lines.push('');
      }
      if (row.label && (row.label!==label || box.left>row.right+2)) lines[row.index]+=' ';
      lines[row.index]+=node.textContent;
      row.label=label;
      row.right=box.right;
      lastBlock=null;
      continue;
    }
    let block=e;
    while (block.parentElement && ['inline','contents'].includes(style(block).display)) block=block.parentElement;
    const region=e.closest(regionSelector);
    const newRow=block===lastBlock && !region && boxes[0].top>=lastLine.bottom;
    if (block!==lastBlock || newRow) {
      // A block-styled inline label and its sibling value share a container.
      const container=block.matches('strong,b,span,em,small,output') ? block.parentElement : block;
      bind(region || (newRow ? node : container), lines.length);
      lines.push('');
    }
    lastLine=boxes[boxes.length-1];
    lastBlock=block; lines[lines.length-1]+=node.textContent;
    if (!text) continue;
    const shown=boxes.map(r=>clipRect(r,e)).filter(r=>r.width>1 && r.height>1);
    const css=style(e);
    const run={text,fg:painted(e,rgba(css.color)),bg:painted(e,[0,0,0,0]),size:parseFloat(css.fontSize)};
    // Keep document facts and the asset scan's run indices stable when a panel scrolls.
    if (forDiagnosis && !shown.length) run.clipped=true;
    runs.push(run);
    if (forDiagnosis) {
      const heading=e.closest('h1,h2,h3,h4,h5,h6,[role="heading"]');
      if (heading && heading!==lastHeading) {
        sections.push({title:heading.innerText,body:[]});
        lastHeading=heading;
      } else if (!heading && sections.length) sections[sections.length-1].body.push(text);
      const metric=/\d/.test(text) && (e.closest('[data-metric],.metric,.kpi,output') ||
        (text.length<=32 && /^[$€£¥￥+−(\d-]/.test(text) && !e.closest('table,footer,aside')));
      if (heading || e.closest('[data-headline],.headline') || metric || (run.size>=24 && text.length<=140)) {
        for (const r of shown) sample(e,r,painted(e,rgba(css.webkitTextFillColor)),run.size);
      }
    }
    for (let p=e;p;p=p.parentElement) {
      const s=style(p);
      if (s.backgroundImage!=='none' && s.backgroundClip==='text') textFills.add(selector(p));
      if (!run.bgImage && s.backgroundImage!=='none') {
        run.bgImage=true;
        const r=shown[0];
        if (r) run.box=[Math.floor(r.left),Math.floor(r.top),Math.ceil(r.right),Math.ceil(r.bottom)];
      }
      if (margins.has(p)) continue;
      const marginsPx=[s.marginTop,s.marginLeft,s.marginBottom,s.marginRight].map(parseFloat);
      if (!marginsPx.some(v=>v<0)) continue;
      const bounds=p.getBoundingClientRect();
      if (marginsPx.some(v=>v < -16) || bounds.left<0 || bounds.right>innerWidth || bounds.top < -1) {
        margins.add(p);
      } else {
        if (!opticalMargins.has(p)) opticalMargins.set(p,new Set());
        opticalMargins.get(p).add(text.slice(0,80));
      }
    }
    for (const r of shown) rects.push({r,e,text});
  }
  const overlaps=[]; rects.sort((a,b)=>a.r.top-b.r.top);
  for (let i=0;i<rects.length;i++) {
    const a=rects[i];
    for (let j=i+1;j<rects.length && rects[j].r.top<a.r.bottom-2;j++) {
      const b=rects[j], dx=Math.min(a.r.right,b.r.right)-Math.max(a.r.left,b.r.left);
      if (a.e===b.e || dx<=2 || Math.min(a.r.bottom,b.r.bottom)-b.r.top<=2) continue;
      // Range still includes font leading removed by text-box-trim. A positive
      // separation of the trimmed boxes rules out a collision, contact does not.
      if ([a.e,b.e].some(e=>style(e).textBoxTrim?.startsWith('trim-'))) {
        const x=a.e.getBoundingClientRect(), y=b.e.getBoundingClientRect();
        if (x.bottom<y.top || y.bottom<x.top) continue;
      }
      overlaps.push([a.text.slice(0,60),b.text.slice(0,60)]);
      for (const e of [a.e,b.e]) {
        for (let p=e;p;p=p.parentElement) if (opticalMargins.has(p)) margins.add(p);
      }
    }
  }
  const segBox = (x1, y1, x2, y2, bx0, by0, bx1, by1) => {
    let t0 = 0, t1 = 1;
    const dx = x2 - x1, dy = y2 - y1;
    for (const [p, q] of [[-dx, x1 - bx0], [dx, bx1 - x1], [-dy, y1 - by0], [dy, by1 - y1]]) {
      if (Math.abs(p) < 1e-9) {
        if (q < 0) return null;
      } else {
        const r = q / p;
        if (p < 0) { if (r > t1) return null; if (r > t0) t0 = r; }
        else { if (r < t0) return null; if (r < t1) t1 = r; }
      }
    }
    return t0 <= t1 ? [t0, t1] : null;
  };
  const svgGeomHit = (g, tag, tr, hasFill, hasStroke) => {
    const ctm = g.getScreenCTM && g.getScreenCTM();
    if (!ctm) return false;
    const det = ctm.a * ctm.d - ctm.b * ctm.c;
    if (Math.abs(det) < 1e-9) return false;
    const inv = ctm.inverse();
    const mx = Math.min(tr.width * 0.15, 2);
    const my = Math.min(tr.height * 0.25, Math.max(2, tr.height * 0.22));
    const x0 = tr.left + mx, x1 = tr.right - mx, y0 = tr.top + my, y1 = tr.bottom - my;
    const cols = Math.min(13, Math.max(3, Math.ceil((x1 - x0) / 6) + 1));
    const rows = Math.min(7, Math.max(3, Math.ceil((y1 - y0) / 4) + 1));
    for (let r = 0; r < rows; r++) {
      const y = rows === 1 ? (y0 + y1) / 2 : y0 + (y1 - y0) * r / (rows - 1);
      for (let c = 0; c < cols; c++) {
        const x = cols === 1 ? (x0 + x1) / 2 : x0 + (x1 - x0) * c / (cols - 1);
        const pt = new DOMPoint(x, y).matrixTransform(inv);
        if (hasFill && g.isPointInFill && g.isPointInFill(pt)) return true;
        if (hasStroke && g.isPointInStroke && g.isPointInStroke(pt)) return true;
      }
    }
    if (!hasStroke || !g.isPointInStroke) return false;
    if (tag === 'line') {
      const p1 = new DOMPoint(g.x1.baseVal.value, g.y1.baseVal.value).matrixTransform(ctm);
      const p2 = new DOMPoint(g.x2.baseVal.value, g.y2.baseVal.value).matrixTransform(ctm);
      const span = segBox(p1.x, p1.y, p2.x, p2.y, x0, y0, x1, y1);
      if (span) {
        for (const u of [span[0], (span[0] + span[1]) / 2, span[1]]) {
          const vp = new DOMPoint(p1.x + (p2.x - p1.x) * u, p1.y + (p2.y - p1.y) * u);
          if (g.isPointInStroke(vp.matrixTransform(inv))) return true;
        }
      }
      return false;
    }
    if (typeof g.getTotalLength === 'function') {
      const total = g.getTotalLength();
      if (total > 0) {
        const steps = Math.min(240, Math.max(24, Math.ceil(total / 4)));
        let prev = null;
        for (let k = 0; k <= steps; k++) {
          const q = g.getPointAtLength(total * k / steps);
          const vp = new DOMPoint(q.x, q.y).matrixTransform(ctm);
          if (vp.x >= x0 && vp.x <= x1 && vp.y >= y0 && vp.y <= y1 && g.isPointInStroke(q)) return true;
          if (prev) {
            const span = segBox(prev.x, prev.y, vp.x, vp.y, x0, y0, x1, y1);
            if (span) {
              const u = (span[0] + span[1]) / 2;
              const mid = new DOMPoint(prev.x + (vp.x - prev.x) * u, prev.y + (vp.y - prev.y) * u);
              if (g.isPointInStroke(mid.matrixTransform(inv))) return true;
            }
          }
          prev = vp;
        }
      }
    }
    return false;
  };
  for (const svg of document.querySelectorAll('svg')) {
    if (!visible(svg) || svg.closest('defs,clipPath,mask,pattern,marker,symbol')) continue;
    const sr = svg.getBoundingClientRect();
    if (sr.width <= 0 || sr.height <= 0) continue;
    const svgTexts = [];
    for (const t of svg.querySelectorAll('text,tspan')) {
      if (!visible(t) || t.closest('defs,clipPath,mask,pattern,marker,symbol')) continue;
      if (t.tagName.toLowerCase() === 'text' && t.querySelector('tspan')) continue;
      const txt = (t.textContent || '').trim();
      if (!txt) continue;
      const tr = t.getBoundingClientRect();
      if (tr.width > 1 && tr.height > 1) svgTexts.push({t, tr, txt});
    }
    if (!svgTexts.length) continue;
    const svgShapes = [];
    for (const g of svg.querySelectorAll('rect,line,path,polyline,polygon,circle,ellipse')) {
      if (!visible(g) || g.closest('defs,clipPath,mask,pattern,marker,symbol')) continue;
      const gs = style(g), tag = g.tagName.toLowerCase();
      const hasFill = tag !== 'line' && gs.fill !== 'none' && rgba(gs.fill)[3] * Number(gs.fillOpacity) > 0;
      const hasStroke = gs.stroke !== 'none' && parseFloat(gs.strokeWidth) > 0 && rgba(gs.stroke)[3] * Number(gs.strokeOpacity) > 0;
      if (!hasFill && !hasStroke) continue;
      const gr = g.getBoundingClientRect();
      if (tag === 'rect' && gr.width >= sr.width * 0.9 && gr.height >= sr.height * 0.9) continue;
      const ctm = g.getScreenCTM && g.getScreenCTM();
      const scale = ctm ? Math.max(Math.hypot(ctm.a, ctm.b), Math.hypot(ctm.c, ctm.d), 1) : 1;
      const pad = hasStroke ? Math.max((parseFloat(gs.strokeWidth) || 0) * scale, 1) / 2 : 0;
      const box = {left: gr.left - pad, right: gr.right + pad, top: gr.top - pad, bottom: gr.bottom + pad};
      if (box.right - box.left <= 0 || box.bottom - box.top <= 0) continue;
      svgShapes.push({g, tag, gr, box, hasFill, hasStroke});
    }
    for (const {t, tr, txt} of svgTexts) {
      for (const {g, tag, gr, box, hasFill, hasStroke} of svgShapes) {
        const dx = Math.min(tr.right, box.right) - Math.max(tr.left, box.left);
        const dy = Math.min(tr.bottom, box.bottom) - Math.max(tr.top, box.top);
        const thin = (box.right - box.left) < 4 || (box.bottom - box.top) < 4;
        if (!((dx > 2 && dy > 2) || (thin && dx > 0 && dy > 0 && (dx > 2 || dy > 2)))) continue;
        if (tag === 'rect') {
          const precedes = Boolean(g.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING);
          const contained = tr.left >= gr.left - 2 && tr.right <= gr.right + 2 &&
                            tr.top >= gr.top - 2 && tr.bottom <= gr.bottom + 2;
          if (precedes && contained) continue;
          if (hasFill || svgGeomHit(g, tag, tr, false, hasStroke)) {
            overlaps.push([txt.slice(0, 60), 'svg:' + tag + (g.id ? '#' + g.id : '')]);
            break;
          }
        } else if (svgGeomHit(g, tag, tr, hasFill, hasStroke)) {
          overlaps.push([txt.slice(0, 60), 'svg:' + tag + (g.id ? '#' + g.id : '')]);
          break;
        }
      }
    }
  }
  for (const item of (""" + SVG_TEXT_OVERLAPS + r""")()) overlaps.push([item.a, item.b]);
  const steps = forDiagnosis ? (""" + STEP_ORDER_SCAN + r""")() : [];
  const items = sel => [...document.querySelectorAll(sel)].filter(visible).map(e=>e.innerText ?? e.textContent);
  const borders=[...document.body.querySelectorAll('*')].filter(e=>visible(e) && !e.closest('svg,img') &&
    ['Top','Right','Bottom','Left'].some(side=>parseFloat(style(e)['border'+side+'Width'])>0)).length;
  const painted_boxes=[...document.body.querySelectorAll('*')].filter(e=>visible(e) && !e.closest('svg'));
  const chromeColors = new Map();
  if (forDiagnosis) {
    const chrome = 'header,nav,button,select,input,a[href],summary,[role="banner"],[role="navigation"],' +
      '[role="toolbar"],[role="button"],[role="tab"],[role="tablist"],[role="switch"],[role="radio"],' +
      '[role="checkbox"],[role="combobox"],[data-interactive],.pill,.chip,.badge,.bar';
    for (const e of painted_boxes) {
      const r=e.getBoundingClientRect();
      if (r.top>=160 || r.bottom<=0 || !r.width || !r.height || !inViewport(e,r,Math.min(160,innerHeight))) continue;
      const s=style(e);
      const bar=r.width>innerWidth*.5 && r.height<=140;
      const pill=r.width>=r.height && parseFloat(s.borderRadius)>0;
      if (!(e.closest(chrome) || s.cursor==='pointer' || bar || pill)) continue;
      const label=e.id ? '#'+e.id : e.getAttribute('aria-label') || (e.textContent || '').trim().slice(0,48) || e.localName;
      const fills=[s.backgroundColor];
      for (const side of ['Top','Right','Bottom','Left'])
        if (parseFloat(s['border'+side+'Width'])>0) fills.push(s['border'+side+'Color']);
      let opacity=1;
      for (let p=e; p; p=p.parentElement) opacity*=Number(style(p).opacity);
      for (const color of fills) {
        const alpha=color.match(/(?:^rgba\(.+,\s*|\/\s*)([\d.]+)(%?)\)$/);
        if (opacity*(alpha ? Number(alpha[1])/(alpha[2] ? 100 : 1) : 1)<=.1) continue;
        const ink=rgba(color);
        if (!ink[3]) continue;
        const key=hex(ink.slice(0,3));
        if (!chromeColors.has(key)) chromeColors.set(key,new Set());
        const labels=chromeColors.get(key);
        if (labels.size<3) labels.add(label);
      }
    }
    for (const e of document.querySelectorAll('svg :is(rect,path,circle,ellipse,line,polyline,polygon,text,use)')) {
      if (!visible(e) || e.closest('defs,clipPath,mask,pattern,marker,symbol')) continue;
      const r=e.getBoundingClientRect(), s=style(e);
      if (Math.max(r.width,r.height)<12) continue;
      const plot=e.ownerSVGElement.getBoundingClientRect();
      if (e.tagName==='rect' && e.nextElementSibling && r.width>=plot.width && r.height>=plot.height) continue;
      for (const prop of ['fill','stroke']) {
        if (s[prop]==='none' || s[prop].startsWith('url(') || (prop==='fill' && e.tagName==='line')) continue;
        const ink=[...rgba(s[prop])];
        ink[3]*=Number(s[prop+'Opacity']);
        if (ink[3]===0) continue;
        // A stroked line's geometry can have zero width or height.
        const pad=prop==='stroke' ? parseFloat(s.strokeWidth)/2 : 0;
        sample(e,{left:r.left-pad,right:r.right+pad,top:r.top-pad,bottom:r.bottom+pad},
               painted(e,ink),e.tagName==='text' ? parseFloat(s.fontSize) : Math.max(r.width,r.height));
      }
    }
  }
  const primary=items('h1,[role="heading"][aria-level="1"]');
  const clean=lines.map(s=>s.replace(/\s+/g,' ').trim());
  return {runs, textFills:[...textFills], lines:clean.filter(Boolean),
    fact_regions:[...regions.values()].map(indices=>indices.map(i=>clean[i]).filter(Boolean).join(' ')).filter(Boolean),
    shadow_count:painted_boxes.filter(e=>style(e).boxShadow!=='none').length,
    gradient_count:painted_boxes.filter(e=>{
      const s = style(e);
      return s.backgroundImage.includes('gradient') && s.backgroundClip !== 'text' && s.webkitBackgroundClip !== 'text';
    }).length,
    boxed_count:painted_boxes.filter(e=>!e.matches('img,tr,td,th,thead,tbody,tfoot,col,colgroup,caption') &&
      ['Top','Right','Bottom','Left'].every(side=>parseFloat(style(e)['border'+side+'Width'])>0)).length,
    anchorSamples, sections, chromeColors:Object.fromEntries([...chromeColors].map(([k,v])=>[k,[...v]])),
    primaryTitles:[document.title, ...(primary.length ? primary : items('h2,h3,h4,h5,h6,[role="heading"]').slice(0,1))],
    scrollHeight:Math.max(document.body.scrollHeight,document.documentElement.scrollHeight),innerHeight,
    headings:items('h1,h2,h3,h4,h5,h6'), bullets:items('li'), overlaps,
    opticalMargins:[...opticalMargins].filter(([p])=>!margins.has(p)).map(([p,texts])=>[p.id||p.tagName,[...texts]]),
    negative_margins:[...margins].map(e=>e.id||e.tagName), bordered_container_count:borders,
    scrollWidth:Math.max(document.body.scrollWidth,document.documentElement.scrollWidth),innerWidth,steps};
}"""

RESET = '#reset,[data-reset],button[type="reset"],input[type="reset"]'
CONTROL = ('button,[role="button"],[role="tab"],[role="switch"],[role="checkbox"],[role="radio"],'
           'details summary,input:not([type=hidden],[type=file]),select,textarea,[data-interactive],' + RESET)
# Count observable changes, including form properties that never update HTML attributes.
SNAPSHOT = """() => JSON.stringify([...document.body.querySelectorAll('*'),document.body]
  .filter(e=>e.checkVisibility({opacityProperty:true,visibilityProperty:true}))
  .map(e=>[e.tagName,[...e.attributes].map(a=>[a.name,a.value]),
    e.matches('input,select,textarea') ? [e.value,e.checked] : null,
    [...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('')]))"""

# Reset feedback (a toast, animation or label change) is not evidence of restoration.
RESET_STATE = """reset => {
  const root=reset.form || document;
  return JSON.stringify([...root.querySelectorAll('input,select,textarea,output,button,[aria-pressed],'+
    '[aria-selected],[aria-checked],[aria-valuenow],[role=status],[aria-live]')]
    .filter(e=>!e.matches('""" + RESET + """') && e.checkVisibility({opacityProperty:true,visibilityProperty:true}))
    .map(e=>[e.id,e.value,e.checked,e.disabled,e.classList.contains('active'),
      ...['aria-pressed','aria-selected','aria-checked','aria-valuenow'].map(a=>e.getAttribute(a)),
      e.matches('output,[aria-live],[role=status]') ? e.textContent : null]));
}"""

def test_controls(page):
    from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout
    controls = page.locator(CONTROL)
    scan = f"""() => {{
      const nodes = [...document.querySelectorAll({json.dumps(CONTROL)})];
      const gsel = '[role="tablist"],[data-interactive],[role="group"],[role="radiogroup"],nav,.lang-picker,.country-bar,.tab-bar';
      const items = [];
      nodes.forEach((e, idx) => {{
        if (!e.checkVisibility({{opacityProperty:true,visibilityProperty:true}}) || e.matches(':disabled') || e.readOnly ||
            e.getAttribute('aria-disabled') === 'true' || getComputedStyle(e).pointerEvents === 'none' ||
            e.classList.contains('disabled') || e.dataset.disabled === 'true') return;
        const g = e.closest(gsel) || (e.parentElement && e.parentElement.querySelectorAll(':scope > button, :scope > [role="tab"]').length >= 2 ? e.parentElement : null);
        const group = g ? 'group-' + (g.id || [...document.querySelectorAll(gsel)].indexOf(g) + ':' + g.tagName + ':' + g.className) : 'control-' + idx;
        const active = e.matches('.active,[aria-pressed=true],[aria-selected=true],[aria-checked=true],:checked');
        const reset = e.matches({json.dumps(RESET)});
        const choice = e.matches('[aria-pressed],[aria-selected],[aria-checked],input[type=radio]');
        const label = (e.innerText || e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 20);
        items.push({{idx, group, active, reset, choice, label, type:e.type || '', tag:e.localName}});
      }});
      return items;
    }}"""

    def operate(item):
        loc = controls.nth(item["idx"])
        kind = item["type"]
        if kind in ("range", "number"):
            up = loc.evaluate("e=>!e.max && e.type==='number' || +e.value < +(e.max||100)")
            keys = ("End", "Home") if kind == "range" else ("ArrowUp", "ArrowDown")
            loc.press(keys[0 if up else 1], timeout=1200)
        elif item["tag"] == "select":
            index = loc.evaluate("e=>[...e.options].findIndex(o=>!o.disabled && !o.selected)")
            if index >= 0:
                loc.select_option(index=index, timeout=1200)
        elif kind in ("text", "search", "email", "tel", "url", "password", "textarea"):
            loc.fill("B" if loc.input_value() == "A" else "A", timeout=1200)
        else:
            loc.click(timeout=1200)

    baseline_svg_overlaps = {item["key"] for item in page.evaluate(SVG_TEXT_OVERLAPS)}
    post_interaction_overlaps = []
    seen_post = set()

    def settle():
        start = time.monotonic()
        deadline = start + 1.5
        last = page.evaluate(SNAPSHOT)
        quiet_since = start
        while True:
            now = time.monotonic()
            if now - start >= 0.45 and now - quiet_since >= 0.15:
                return True
            if now >= deadline:
                return False
            remaining_ms = max(1, min(50, int((deadline - now) * 1000)))
            page.wait_for_timeout(remaining_ms)
            cur = page.evaluate(SNAPSHOT)
            if cur != last:
                last = cur
                quiet_since = time.monotonic()

    def wait_change(before):
        try:
            page.wait_for_function(f"before=>({SNAPSHOT})()!==before", arg=before, timeout=750)
        except BrowserTimeout:
            return False
        return True

    def check_post_overlaps(target):
        for item in page.evaluate(SVG_TEXT_OVERLAPS):
            key = item["key"]
            if key not in baseline_svg_overlaps and key not in seen_post:
                seen_post.add(key)
                post_interaction_overlaps.append([item["a"], item["b"], f"after:{target['label']}"])

    items = page.evaluate(scan)
    groups, tested, dead, dead_indices, proven_live, unverified = set(), set(), [], set(), set(), set()
    resets = [item for item in items if item["reset"]]
    candidates = {i["idx"] for i in items if not i["reset"] and not i["active"]}
    initial = {r["idx"]: controls.nth(r["idx"]).evaluate(RESET_STATE) for r in resets}
    # Exercise inactive alternatives first, then the original selection. Rescan
    # to include peers unlocked by the first mutation (e.g. a decrement button).
    while items:
        for item in sorted(items, key=lambda i: i["active"]):
            groups.add(item["group"])
            tested.add(item["idx"])
            if item["idx"] in proven_live or item["reset"]:
                continue
            before = page.evaluate(SNAPSHOT)
            try:
                operate(item)
            except BrowserError:
                dead.append(item["group"])
                dead_indices.add(item["idx"])
                continue
            if wait_change(before):
                settle()
                proven_live.add(item["idx"])
                check_post_overlaps(item)
                continue
            peers = [p for p in page.evaluate(scan)
                     if p["group"] == item["group"] and p["idx"] != item["idx"]
                     and not p["reset"] and p["idx"] not in dead_indices]
            peers.sort(key=lambda p: p["idx"] not in proven_live)
            switched = False
            peer_error = False
            settled = True
            for peer in peers:
                peer_before = page.evaluate(SNAPSHOT)
                try:
                    operate(peer)
                except BrowserError:
                    peer_error = True
                    continue
                if wait_change(peer_before):
                    settled = settle()
                    proven_live.add(peer["idx"])
                    tested.add(peer["idx"])
                    check_post_overlaps(peer)
                    switched = True
                    break
            if not switched:
                if peer_error:
                    unverified.add(item["idx"])
                else:
                    dead.append(item["group"])
                    dead_indices.add(item["idx"])
                continue
            if not settled:
                unverified.add(item["idx"])
                continue
            retry_before = page.evaluate(SNAPSHOT)
            try:
                operate(item)
            except BrowserError:
                dead.append(item["group"])
                dead_indices.add(item["idx"])
                continue
            if wait_change(retry_before):
                settle()
                proven_live.add(item["idx"])
                check_post_overlaps(item)
            else:
                dead.append(item["group"])
                dead_indices.add(item["idx"])
        items = [i for i in page.evaluate(scan) if i["idx"] not in tested]

    for reset in resets:
        idx = reset["idx"]
        loc = controls.nth(idx)
        try:
            # Cycling through all peers can undo both mode and quantity changes.
            # Reapply the initially available changes together before testing reset.
            at_defaults = loc.evaluate(RESET_STATE) == initial[idx]
            for item in page.evaluate(scan):
                if item["idx"] in candidates and not item["active"] and (at_defaults or item["choice"]):
                    operate(item)
            if loc.evaluate(RESET_STATE) == initial[idx]:
                dead.append(reset["group"])
                continue
            loc.click(timeout=1200)
            page.wait_for_function(f"([el,state])=>({RESET_STATE})(el)===state",
                                   arg=[loc.element_handle(), initial[idx]], timeout=750)
        except BrowserError:
            dead.append(reset["group"])
            continue
        settle()
        check_post_overlaps(reset)
    result = dict(control_groups=len(groups), dead_controls=len(dead), dead_groups=list(dict.fromkeys(dead)),
                  post_interaction_overlaps=post_interaction_overlaps)
    if unverified:
        result["unverified_controls"] = len(unverified)
    return result

def visible_anchor_count(image, samples):
    """Match the foreground inside its rendered box and test contrast against nearby painted pixels."""
    from PIL import Image
    def colors(box):
        patch = image.crop(box)
        patch.thumbnail((128, 64), Image.Resampling.NEAREST)
        return sorted(patch.getcolors(patch.width * patch.height), reverse=True)

    count = 0
    for sample in samples:
        fg = bytes.fromhex(sample["fg"][1:])
        x, y, right, bottom = sample["box"]
        if not any(max(abs(a-b) for a,b in zip(rgb, fg)) <= 16 for _, rgb in colors((x,y,right,bottom))):
            continue  # The nominal ink is transparent, clipped or occluded.
        local = colors((max(0,x-3), max(0,y-3), min(image.width,right+3), min(image.height,bottom+3)))
        # Solid SVG bars have little background inside their box. Include the immediately adjacent pixels.
        if any(n >= 2 and salient_foreground(sample["fg"], "#"+bytes(rgb).hex(), sample["size"]) for n,rgb in local[:8]):
            count += 1
    return count

def launch_chromium(pw):
    from playwright.sync_api import Error
    try:
        return pw.chromium.launch()
    except Error as exc:
        if sys.platform != "darwin" or "bootstrap_check_in" not in str(exc):
            raise
        print("prism: macOS denied the Chromium process handshake; using single-process mode.", file=sys.stderr)
        return launch_single_process(pw)

def launch_single_process(pw):
    browser = pw.chromium.launch(args=["--single-process", "--no-zygote", "--in-process-gpu"])
    browser._prism_single_process = True
    return browser

SCREEN_VIEWPORTS = ((1440, 900), (1920, 1080), (1512, 982))

def parse_viewports(value):
    sizes = []
    for item in value.split(","):
        match = re.fullmatch(r"([1-9][0-9]*)[xX]([1-9][0-9]*)", item.strip())
        if not match:
            raise argparse.ArgumentTypeError("expected positive viewport sizes WxH[,WxH...]")
        sizes.append(tuple(map(int, match.groups())))
    return sizes

VIEWPORT_FIT = """() => {
  const {clientWidth, scrollWidth} = document.documentElement;
  const minWidth = clientWidth * .30;
  const visibility = {opacityProperty:true, visibilityProperty:true};
  let left = Infinity, right = -Infinity;
  function scan(e, clipLeft, clipRight) {
    const css = getComputedStyle(e);
    if (css.display === 'none' || css.position === 'absolute' || css.float !== 'none') return;
    const r = e.getBoundingClientRect();
    const fullBar = ['fixed','sticky'].includes(css.position) && r.left <= 1 && r.right >= clientWidth - 1;
    if (css.position === 'fixed' && !fullBar) return;
    const x = Math.max(r.left, clipLeft), end = Math.min(r.right, clipRight);
    if (!fullBar && /^(block|flow-root|flex|grid|table|list-item)( |$)/.test(css.display) &&
        r.height > 0 && end - x >= minWidth && e.checkVisibility(visibility)) {
      left = Math.min(left, x);
      right = Math.max(right, end);
    }
    // A wide table inside a horizontal scroller contributes only its visible span.
    if (css.overflowX !== 'visible' && css.display !== 'contents') {
      clipLeft = Math.max(clipLeft, r.left + e.clientLeft);
      clipRight = Math.min(clipRight, r.left + e.clientLeft + e.clientWidth);
    }
    for (const child of e.children) scan(child, clipLeft, clipRight);
  }
  for (const e of document.body.children) scan(e, -Infinity, Infinity);
  const left_gap = left === Infinity ? null : left;
  const right_gap = right === -Infinity ? null : clientWidth - right;
  const center_offset_px = left_gap === null ? null : Math.abs(left_gap - right_gap);
  const h_overflow = scrollWidth > clientWidth + 1;
  const offCenter = center_offset_px > 2 && Math.max(left_gap, right_gap) > 48;
  return {w:innerWidth, h:innerHeight, h_overflow, left_gap, right_gap, center_offset_px,
          scrollWidth, passed:!h_overflow && !offCenter};
}"""

SCROLL_SCAN = r"""async diagnose => {""" + DOM_CLIPPING + r"""
  const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const issues = [], panels = new Map();
  function hasFade(e) {
    const rect = e.getBoundingClientRect();
    const panelBottom = rect.top + e.clientTop + e.clientHeight;
    for (const host of [e, e.parentElement]) {
      const s = getComputedStyle(host);
      if ([s.maskImage, s.webkitMaskImage].some(v => v && v !== 'none')) return true;
      for (const pseudo of ['::before','::after']) {
        const p = getComputedStyle(host, pseudo);
        if (!['none','normal'].includes(p.content) && p.display !== 'none' && p.visibility === 'visible' &&
            Number(p.opacity)>0 && p.backgroundImage.includes('gradient')) return true;
      }
      const bottom = host.getBoundingClientRect().top + host.clientTop + host.clientHeight;
      for (const child of host.children) {
        if (child === e || !getComputedStyle(child).backgroundImage.includes('gradient') || !visible(child)) continue;
        const r = child.getBoundingClientRect();
        if (r.width>0 && r.height>0 && r.right>rect.left && r.left<rect.right &&
            (Math.abs(r.bottom-panelBottom)<=8 ||
             (Math.abs(r.bottom-bottom)<=8 && r.top<panelBottom+8 && r.bottom>=panelBottom-8))) return true;
      }
    }
    return false;
  }
  function inspectState(scrolled) {
    const bars = [];
    for (const e of document.body.querySelectorAll('*')) {
      const s = getComputedStyle(e);
      const bar = scrolled && ['fixed','sticky'].includes(s.position);
      const panel = diagnose && ['auto','scroll'].includes(s.overflowY) && e.scrollHeight>e.clientHeight+8;
      if ((!bar && !panel) || !visible(e)) continue;
      const r = e.getBoundingClientRect();
      if (!inViewport(e,r)) continue;
      if (bar && r.width>innerWidth*.5 && r.height>=20 && r.height<=140) bars.push({e,r});
      const remaining = e.scrollHeight-e.clientHeight-e.scrollTop;
      if (panel && remaining>2 && !hasFade(e)) {
        const name = selector(e);
        if (!panels.has(name)) panels.set(name, name+': '+Math.round(remaining)+'px below, '+
          (e.scrollHeight-e.clientHeight)+'px total overflow at scrollY='+scrollY);
      }
    }
    bars.sort((a,b)=>a.r.top-b.r.top);
    for (let i=1; i<bars.length; i++) {
      const prev=bars[i-1], next=bars[i], gap=next.r.top-prev.r.bottom;
      if (gap<=2 || gap>16 || prev.e.contains(next.e) || next.e.contains(prev.e)) continue;
      issues.push({prev:selector(prev.e), next:selector(next.e), prev_top:prev.r.top,
                   prev_bottom:prev.r.bottom, next_top:next.r.top, gap:Math.round(gap), scroll_y:scrollY});
    }
  }
  async function scrollToFrame(y) {
    window.scrollTo({left:0, top:y, behavior:'instant'});
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  }
  if (scrollX || scrollY) await scrollToFrame(0);
  if (diagnose) inspectState(false);
  const height = Math.max(document.documentElement.scrollHeight,document.body.scrollHeight);
  if (height>innerHeight*1.3) {
    try {
      await scrollToFrame(Math.min(height-innerHeight,Math.floor(height*.4)));
      inspectState(true);
    } finally {
      await scrollToFrame(0);
    }
  }
  return {sticky_seam:issues, scroll_clip:[...panels.values()]};
}"""

def painted_occlusions(page, samples):
    """Measure alpha at the hit point of image/gradient layers with their actual clipping and opacity."""
    from PIL import Image
    layers = defaultdict(list)
    for sample in samples:
        layers[sample["selector"]].append(sample)
    issues = []
    for selector, points in layers.items():
        mask = page.add_style_tag(content="html,body{background:transparent!important} "
                                  "html,body,body *{visibility:hidden!important} " +
                                  f"{selector},{selector} *{{visibility:visible!important}}")
        try:
            with Image.open(BytesIO(page.screenshot(omit_background=True, animations="disabled"))) as img:
                alpha = img.convert("RGBA").getchannel("A")
                for p in points:
                    if alpha.getpixel((p["x"], p["y"])) / 255 > .85:
                        issues.append({"text": p["text"], "covered_by": p["covered_by"]})
        finally:
            mask.evaluate("e=>e.remove()")
    return issues

def sample_image_background(image, run):
    """Use the 10th percentile of contrast, weighted by the area of each painted color."""
    from PIL import Image
    left, top, right, bottom = run["box"]
    left, top = max(0, left), max(0, top)
    right, bottom = min(image.width, right), min(image.height, bottom)
    if left >= right or top >= bottom:
        return
    patch = image.crop((left, top, right, bottom))
    patch.thumbnail((128, 64), Image.Resampling.NEAREST)
    ground = Image.new("RGB", patch.size, "white")
    ground.paste(patch, mask=patch.getchannel("A"))
    area = ground.width * ground.height
    colors = [("#" + bytes(rgb).hex().upper(), n) for n, rgb in ground.getcolors(area)]
    rank = (area - 1) // 10
    for bg, count in sorted(colors, key=lambda pair: contrast_ratio(run["fg"], pair[0])):
        if rank < count:
            run["bg"] = bg
            return
        rank -= count


def _primary_html_scan(page, action, medium, assets, styles, grid=None, picks=()):
    data = page.evaluate(DOM_SCAN, action == "diagnose")
    optical_margins = data.pop("opticalMargins")
    text_fills = data.pop("textFills")
    image_runs = []
    if action in ("verify", "diagnose"):
        image_runs = [run for run in data["runs"] if run.get("bgImage") and run.get("box")]
        safety = page.evaluate((ROOT / "scripts/visual_safety.js").read_text(encoding="utf-8"),
                               {"diagnose": action == "diagnose", "styleSources": {r.url: r.text() for r in styles}})
        data.update(hidden_at_rest=safety["hidden"], occlusions=safety["occlusions"])
        for issue in painted_occlusions(page, safety["paintSamples"]):
            if issue not in data["occlusions"]:
                data["occlusions"].append(issue)
        covered = {issue["text"] for issue in data["occlusions"]}
        data["negative_margins"].extend(name for name, texts in optical_margins if covered.intersection(texts))
    if action == "diagnose":
        data.update(reflex=safety["reflex"], motion=safety["motion"], font_issues=font_stack_issues(safety["voices"]),
                    font_fallback=safety["fontFallback"], placeholder_boxes=safety["placeholderBoxes"],
                    transition_all=safety["transitionAll"],
                    overlay_overscroll=[] if medium in STATIC_MEDIA else safety["overlayOverscroll"])
        if assets is not None:
            data["assets"], data["image_runs"] = companion("prism_assets").html_check(page, assets, contrast_ratio)
    if action != "extract-ir":
        from PIL import Image
        if action == "diagnose":
            samples = data.pop("anchorSamples")
            ledger = companion("prism_ledger")
            traits = page.evaluate(ledger.DOM_TRAITS)
            with Image.open(BytesIO(page.screenshot(animations="disabled"))) as im:
                pixels = im.convert("RGB")
                data["primary_anchor_count"] = visible_anchor_count(pixels, samples)
                data["fingerprint"] = ledger.fingerprint_pixels(pixels, traits)
        # Backgrounds clipped to glyphs are ink, still visible through transparent text fill.
        hide_ink = ",".join(text_fills) + "{background-image:none!important}" if text_fills else ""
        mask = page.add_style_tag(content=hide_ink + """img,svg,svg *{visibility:hidden!important}
            *,*::before,*::after{-webkit-text-fill-color:transparent!important;text-shadow:none!important;
            caret-color:transparent!important}""")
        full_page = any(run["box"][3] > data["innerHeight"] for run in image_runs)
        try:
            png = page.screenshot(omit_background=True, animations="disabled", full_page=full_page)
        finally:
            mask.evaluate("e=>e.remove()")
        with Image.open(BytesIO(png)) as im:
            rgba = im.convert("RGBA")
            for run in image_runs:
                sample_image_background(rgba, run)
            if full_page:  # Color shares still describe only the initial viewport.
                rgba = rgba.crop((0, 0, data["innerWidth"], data["innerHeight"]))
            pixels = rgba.getcolors(rgba.width * rgba.height)
        colors = Counter()
        for count, (r,g,b,a) in pixels:
            if a:
                rgb = bytes(round(v*a/255+255-a) for v in (r,g,b))
                colors["#"+rgb.hex().upper()] += count
        data.update(area_stats(colors))
    if action == "deconstruct":
        taste = companion("prism_color").probe_taste_on_page(page, grid_out=grid, picks=picks, is_remote=False, settle=False)
        data["taste_dna"] = taste["taste_dna"]
        if taste["grid"] is not None:
            data["grid"] = taste["grid"]
        if taste["picks"]:
            data["picks"] = taste["picks"]
    if action in ("verify", "diagnose") and medium != "print":
        data.update(page.evaluate(SCROLL_SCAN, action == "diagnose"))
        if medium not in STATIC_MEDIA:
            data.update(test_controls(page))
    return data


def _step_order_issues(viewport_steps):
    issues = []
    for vp in viewport_steps:
        w, h, steps = vp["w"], vp["h"], vp["steps"]
        first_top = {}
        for s in steps:
            num, top = s["num"], s["top"]
            if num not in first_top or top < first_top[num]:
                first_top[num] = top
        above = sorted(num for num, top in first_top.items() if top < h)
        below = sorted(num for num, top in first_top.items() if top >= h)
        pair = next(((m, n) for m in below for n in above if m < n), None)
        if pair is not None:
            m, n = pair
            issues.append(f"第{m}步在首屏外，第{n}步已在首屏内（视口 {w}x{h}）")
    return issues


def html(path, action, medium=None, assets=None, viewports=None, query="", grid=None, picks=(),
         storyboard_data=None, scroll_scan=None, pack_ground=None):
    from playwright.sync_api import Error, sync_playwright
    check_fit = action in ("verify", "diagnose") and (medium != "print" or viewports is not None)
    sizes = viewports or (
        [(794, 1123)] if medium == "print"
        else [(1080, 1440)] if medium == "social"
        else (SCREEN_VIEWPORTS if check_fit else SCREEN_VIEWPORTS[:1])
    )
    uri = path.resolve().as_uri() + ("?" + query if query else "")
    fits = []
    step_viewports = []
    stage_probe_result = None
    fallback_probe_result = None
    run_stage_probe = action == "diagnose" and (
        (storyboard_data is not None and storyboard_data.get("driver") != "static")
        or scroll_scan is not None
    )
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            for index, (width, height) in enumerate(sizes):
                options = dict(viewport={"width":width, "height":height}, device_scale_factor=1)
                if action in ("verify", "diagnose"):
                    options["reduced_motion"] = "reduce"
                single = getattr(browser, "_prism_single_process", False)
                if index and single:
                    # Playwright initializes this empty origin on an intercepted blank page.
                    # This makes a dead renderer fail inside new_context, before loading the artifact.
                    options["storage_state"] = {"cookies": [], "origins": [{"origin": "http://127.0.0.1", "localStorage": []}]}
                try:
                    context = browser.new_context(**options)
                except Error as exc:
                    if not single:
                        raise
                    print(f"prism: single-process context at {width}x{height} failed; relaunching Chromium "
                          f"({str(exc).splitlines()[0]})", file=sys.stderr)
                    browser.close()
                    browser = launch_single_process(pw)
                    context = browser.new_context(**options)
                try:
                    page = context.new_page()
                    styles = []
                    if action == "diagnose" and index == 0:
                        page.on("response", lambda r: styles.append(r) if r.request.resource_type == "stylesheet" and r.ok else None)
                    if medium == "print":
                        page.emulate_media(media="print")
                    page.goto(uri, wait_until="load")
                    page.evaluate("document.fonts.ready")
                    if index == 0 and action in ("verify", "diagnose") and medium != "print":
                        page.evaluate("""async () => {
                          if (!scrollX && !scrollY) return;
                          window.scrollTo({left:0, top:0, behavior:'instant'});
                          await new Promise(requestAnimationFrame);
                        }""")
                    if check_fit:
                        fits.append(page.evaluate(VIEWPORT_FIT))
                    if index == 0:
                        data = _primary_html_scan(page, action, medium, assets, styles, grid=grid, picks=picks)
                        if action == "diagnose":
                            step_viewports.append({"w": width, "h": height, "steps": data.get("steps", [])})
                    elif action == "diagnose":
                        step_viewports.append({"w": width, "h": height, "steps": page.evaluate(STEP_ORDER_SCAN)})
                finally:
                    try:
                        context.close()
                    except Error as exc:
                        if not single or "has been closed" not in str(exc):
                            raise
                        print("prism: single-process Chromium exited during context teardown.", file=sys.stderr)

            # Multi-state stage probe runs ONLY when storyboard / --scroll-scan is requested,
            # or as a conservative asset-only fallback when initial B-assets missed a stage-bound node.
            if action == "diagnose" and sizes:
                vw, vh = sizes[0]
                needs_fallback = False
                if not run_stage_probe and assets is not None:
                    unmatched_ids = [
                        i["id"] for i in (data.get("assets", {}).get("issues") or [])
                        if i.get("issue") == "asset_not_found"
                    ]
                    if unmatched_ids:
                        fb_ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1,
                                                     reduced_motion="no-preference")
                        try:
                            fb_page = fb_ctx.new_page()
                            fb_page.goto(uri, wait_until="load")
                            fb_page.evaluate("document.fonts.ready")
                            probe_mod = load_lib("stage_probe")
                            if probe_mod.has_stage_bound_assets(fb_page, unmatched_ids, assets):
                                needs_fallback = True
                                fallback_probe_result = probe_mod.probe_stage(
                                    fb_page, (vw, vh), storyboard=None, assets=assets, scroll_scan=None,
                                )
                        finally:
                            fb_ctx.close()
                if run_stage_probe:
                    sp_ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1,
                                                 reduced_motion="no-preference")
                    try:
                        sp_page = sp_ctx.new_page()
                        sp_page.goto(uri, wait_until="load")
                        sp_page.evaluate("document.fonts.ready")
                        probe_mod = load_lib("stage_probe")
                        with tempfile.TemporaryDirectory(prefix="prism-stage-probe-") as shot_tmp:
                            stage_probe_result = probe_mod.probe_stage(
                                sp_page, (vw, vh), storyboard=storyboard_data, assets=assets,
                                scroll_scan=scroll_scan, screenshot_dir=shot_tmp,
                            )
                            # Pre-evaluate rendered seams while screenshot files exist
                            if assets is not None:
                                ground_hint = pack_ground or (storyboard_data or {}).get("stage", {}).get("ground")
                                if ground_hint:
                                    lc_mod = load_lib("launch_checks")
                                    data["_precomputed_seams"] = lc_mod.check_rendered_seams_from_snapshots(
                                        stage_probe_result, assets, ground_hint,
                                    )
                    finally:
                        sp_ctx.close()
        finally:
            browser.close()
    if check_fit:
        data["viewport_fit"] = {"passed": all(v["passed"] for v in fits), "viewports": fits}
    if action == "diagnose":
        data["step_order"] = _step_order_issues(step_viewports)
        if stage_probe_result is not None:
            data["_stage_probe_result"] = stage_probe_result
        if fallback_probe_result is not None:
            data["_fallback_probe_result"] = fallback_probe_result
    return data

def document_ir(lines, headings, bullets):
    return dict(headings=headings, bullet_points=bullets, metric_tokens=METRIC.findall("\n".join(lines)), fact_tuples=facts_from(lines))

def extract_ir(path):
    path = Path(path)
    if path.suffix.lower() == ".pptx":
        data = deck(path)
        return {**{k:data[k] for k in ("slides","media","unparsed_media_count","duplicate_topics")}, "scope": "visible",
                "fact_tuples":[f for s in data["slides"] for f in s["fact_tuples"]]}
    if path.suffix.lower() == ".html":
        data = html(path, "extract-ir")
        return document_ir(data["lines"], data["headings"], data["bullets"])
    if path.suffix.lower() not in (".md", ".txt"):
        raise ValueError("extract-ir accepts .pptx, .html, .md or .txt")
    source = path.read_text(encoding="utf-8-sig")
    headings = re.findall(r"^#{1,6}[ \t]+(.+)|^([^\n]+)\n(?:=+|-{3,})[ \t]*$", source, re.M)
    headings = [atx or setext for atx, setext in headings]
    if path.suffix.lower() == ".txt" and not headings:
        headings = [s.strip().rstrip(":：") for s in source.splitlines() if s.strip().endswith((":", "："))]
    bullets = re.findall(r"^\s*(?:[-*+•]|\d+[.)])[ \t]+(.+)", source, re.M)
    return document_ir([re.sub(r"^(?:#{1,6}|[-*+•]|\d+[.)])\s+", "", s.strip()) for s in source.splitlines()], headings, bullets)

def compute_baseline_triage(raw):
    slides = raw.get("slides", [])
    counts = [s["native_shapes"] for s in slides]
    avg = sum(counts) / len(slides) if slides else 0.0
    max_slide_shapes = max(counts, default=0)
    native_tables = sum(s.get("native_tables", 0) for s in slides)
    native_charts = sum(s.get("native_charts", 0) for s in slides)
    rich_slides = sum(1 for c in counts if c >= 8)
    oob = sum(1 for item in raw.get("geometry", []) if len(item) >= 2 and item[1] == "out_of_bounds")
    rasters = raw.get("full_slide_rasters", 0)
    metrics = (f"avg native_shapes={avg:.1f}, max_slide_shapes={max_slide_shapes}, "
               f"native_tables={native_tables}, native_charts={native_charts}, "
               f"full_slide_rasters={rasters}, out_of_bounds={oob}")
    dense_enough = avg >= 18 or (max_slide_shapes >= 18 and (native_tables >= 1 or native_charts >= 1 or rich_slides >= 2))
    if rasters == 0 and oob == 0 and dense_enough:
        return {"recommended_track": "elevate_in_place", "reason": (
            f"{metrics}: the source already encodes a dense native spatial topology; preserve its layout, "
            "semantic colors and information density in place instead of rebuilding.")}
    return {"recommended_track": "rebuild", "reason": (
        f"{metrics}: the source lacks a rich, clean native structure (needs avg native_shapes >= 18 "
        "or max_slide_shapes >= 18 with tables/charts/multi-slide density, no full-slide rasters, "
        "no out-of-bounds shapes); rebuild the layout.")}


def deconstruct(path, grid=None, picks=()):
    color = companion("prism_color")
    coords = [color.parse_pick(p) for p in (picks or ())]
    if color.is_url(str(path)):
        captured = color.web_taste_capture(str(path), launch_fn=launch_chromium,
                                           grid_out=grid, picks=coords, is_remote=True)
        out = {"kind": "url", "url": str(path).strip(), "untrusted_source_data": True,
               "taste_dna": captured["taste_dna"]}
        if captured["grid"] is not None:
            out["grid"] = captured["grid"]
        if captured["picks"]:
            out["picks"] = captured["picks"]
        return out
    path = Path(path)
    if path.is_dir():
        if grid is not None or coords:
            raise ValueError("--grid and --pick require an image, .html or URL input")
        read = lambda name: (path / name).read_text(encoding="utf-8-sig")
        return dict(manifest=json.loads(read("manifest.json")), tokens_css=read("tokens.css"), design_summary=read("DESIGN.md").strip()[:1600])
    if path.suffix.lower() == ".pptx":
        if grid is not None or coords:
            raise ValueError("--grid and --pick require an image, .html or URL input")
        raw = deck(path)
        keys = ("slide","shape_count","native_shapes","native_tables","native_charts","media_images","whitespace_estimate",
                "background_fill","dominant_fills","dominant_font_colors","missing_ea")
        return {"slides":[{k:s[k] for k in keys} for s in raw["slides"]],
                "baseline_triage": compute_baseline_triage(raw)}
    if path.suffix.lower() in color.IMAGE_SUFFIXES:
        from PIL import Image
        if not path.exists():
            raise ValueError(f"deconstruct file not found: {path}")
        with Image.open(path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            palette = color.image_oklab_palette(rgb)
            neutrals = [c for c in palette if color._neutral(c["hex"])]
            ground = neutrals[0]["hex"] if neutrals else (palette[0]["hex"] if palette else "#FFFFFF")
            out = {"kind": "image", "file": path.name, "width": w, "height": h,
                   "ground": ground, "palette_oklch": palette}
            if grid is not None:
                out["grid"] = str(color.draw_grid(rgb, grid))
            if coords:
                out["picks"] = [color.pick_pixel(rgb, x, y) for x, y in coords]
            return out
    if path.suffix.lower() not in (".html", ".htm"):
        raise ValueError("deconstruct accepts a design-system directory, .pptx, .html, image (.png/.jpg/.jpeg/.webp) or http(s) URL")
    data = html(path, "deconstruct", grid=grid, picks=coords)
    data["ui_color_shares"] = dict(list(data["ui_color_shares"].items())[:32])
    keys = ("ui_color_shares","ui_accent_share","neutral_share","scrollWidth","innerWidth","bordered_container_count")
    out = {**{k:data[k] for k in keys}, "font_sizes_px":sorted({r["size"] for r in data["runs"]}),
           "taste_dna": data["taste_dna"]}
    if "grid" in data:
        out["grid"] = data["grid"]
    if "picks" in data:
        out["picks"] = data["picks"]
    return out

def fact_list(facts):
    default_scope = None
    if isinstance(facts, dict):
        default_scope = facts.get("scope")
        if default_scope is not None and default_scope not in ("visible", "notes"):
            raise ValueError("Fact scope must be visible or notes")
        if "fact_tuples" in facts:
            tuples = facts["fact_tuples"]
            if not isinstance(tuples, list):
                raise ValueError("Expected a list of fact_tuples")
            records = fact_list(facts.get("facts", []))
            for i, row in enumerate(tuples, 1):
                if isinstance(row, list):
                    if len(row) < 2 or not all(isinstance(t, (str, int, float)) and str(t).strip() for t in row):
                        raise ValueError("Each fact tuple needs at least two nonempty terms")
                    row = {"id": f"tuple-{i}", "must_include": row}
                records.append(row)
            facts = records
        else:
            facts = facts["facts"]
    if not isinstance(facts, list):
        raise ValueError("Expected a list of required facts")
    for fact in facts:
        if not isinstance(fact, dict) or not isinstance(fact.get("id"), (str, int)):
            raise ValueError("Each required fact needs an id")
        if fact.get("scope", default_scope or "visible") not in ("visible", "notes"):
            raise ValueError(f"Unknown scope for fact {fact['id']!r}; expected visible or notes")
        if "fact_tuples" in fact:
            if not fact["fact_tuples"] or not isinstance(fact["fact_tuples"], list) or not all(
                    isinstance(row, list) and len(row) >= 2 for row in fact["fact_tuples"]):
                raise ValueError(f"Expected nonempty tuples of at least two terms for {fact['id']}")
        elif not any(key in fact for key in ("value", "text", "must_include")):
            raise ValueError(f"Fact {fact['id']!r} needs value, text, must_include or fact_tuples")
    return [{"scope": default_scope, **fact} for fact in facts] if default_scope is not None else facts

def coverage(visible, facts, notes="", regions=None):
    if isinstance(facts, dict):
        facts = fact_list(facts)

    def normalize(text):
        text = text.replace("−", "-").replace("≤", "<=").replace("≥", ">=")
        return re.sub(r"([<>=+$€£¥￥-])[^\S\n]+(?=[+$€£¥￥\d-])", r"\1", text)

    def matches(term, text, allow_regex=False):
        if allow_regex and isinstance(term, dict):
            return re.search(term["regex"], text) is not None
        term = str(term)
        if allow_regex and (term.startswith("re:") or len(term)>2 and term.startswith("/") and term.endswith("/")):
            return re.search(term[3:] if term.startswith("re:") else term[1:-1], text) is not None
        if not any(c.isdigit() for c in term):
            return bool(term and term in text)
        term, text = normalize(term), normalize(text)
        # Do not accept the unsigned suffix of a signed or qualified number.
        pattern = re.escape(term)
        if re.match(r"[<>=+$€£¥￥-]*\d", term):
            pattern = r"(?<![.<>=+$€£¥￥\d-])(?<!\d,)" + pattern
        if term[-1].isdigit():
            pattern += r"(?!\d|[.,]\d)"
        return re.search(pattern, text) is not None

    def near_miss_snippets(fact, text):
        sources = []
        if "value" in fact:
            sources.append(str(fact["value"]))
        elif "text" in fact:
            sources.append(str(fact["text"]))
        else:
            for pair in [*fact.get("fact_tuples", []), *([fact["must_include"]] if "must_include" in fact else [])]:
                for term in pair:
                    if isinstance(term, (str, int, float)) and not (
                            isinstance(term, str) and (term.startswith("re:") or len(term) > 2 and term.startswith("/") and term.endswith("/"))):
                        sources.append(str(term))
        core = None
        for src in sources:
            m = re.search(r"\d(?:[\d.,]*\d)?", src)
            if m:
                core = m.group(0)
                break
        if not core:
            return []
        snippets = []
        for m in re.finditer(r"(?<!\d)(?<!\d[.,])" + re.escape(core) + r"(?![.,]?\d)", text):
            start, end = max(0, m.start() - 12), min(len(text), m.end() + 12)
            snippets.append(text[start:end].replace("\n", " "))
            if len(snippets) >= 2:
                break
        return snippets

    missing = []
    near_misses = {}
    for fact in facts:
        in_notes = fact.get("scope") == "notes"
        text = notes if in_notes else visible
        rows = text.splitlines() if in_notes or regions is None else regions
        pairs = fact.get("fact_tuples", [])
        if "must_include" in fact:
            terms = fact["must_include"]
            if not isinstance(terms, list) or not terms:
                raise ValueError(f"Expected nonempty must_include list for {fact['id']}")
            pairs = [*pairs, terms]
        found = all(any(all(matches(term, row, True) for term in pair) for row in rows) for pair in pairs)
        if "value" in fact or "text" in fact:
            found = found and matches(fact["value"] if "value" in fact else fact["text"], text)
        if not found:
            missing.append(fact["id"])
            snippets = near_miss_snippets(fact, text)
            if snippets:
                near_misses[fact["id"]] = snippets
    if not facts:
        return dict(status="UNAVAILABLE", passed=None, coverage=None, required=0, missing=[],
                    scope="text_match_only", truth="UNAVAILABLE", reason="No required facts supplied")
    result = dict(status="FAIL" if missing else "PASS", scope="text_match_only", truth="UNAVAILABLE",
                  passed=not missing, coverage=1-len(missing)/len(facts),
                  required=len(facts), missing=missing)
    if near_misses:
        result["near_misses"] = near_misses
    return result

def inspection_target(path, query=""):
    """Prefer a literal filename. Preserve the query's order, escaping and repeated keys."""
    raw = str(path)
    if "?" not in raw or os.path.exists(raw):
        return Path(raw), query
    # A question mark can also belong to a real directory or filename. Keep the longest such path.
    prefix, _, embedded = raw.rpartition("?")
    while "?" in prefix and not os.path.isfile(prefix):
        prefix, _, tail = prefix.rpartition("?")
        embedded = tail + "?" + embedded
    return Path(prefix), "&".join(part for part in (embedded, query) if part)

def verify(path, facts=None, brand=None, medium=None, viewports=None, query=""):
    path, query = inspection_target(path, query)
    return _verify(path, facts, brand, medium=medium, viewports=viewports, query=query)[0]

def _verify(path, facts=None, brand=None, medium=None, brief=None, diagnosing=False, assets=None, viewports=None,
            query="", storyboard_data=None, scroll_scan=None, pack_ground=None):
    """Return the verify report plus the raw scan and untruncated color shares (for diagnose)."""
    path = Path(path)
    required = fact_list(json.loads(Path(facts).read_text(encoding="utf-8-sig"))) if facts is not None else []
    if brief is not None:
        combined = {}
        for fact in [*brief["facts"], *required]:
            normalized = {"scope": "visible", **fact}
            if fact["id"] in combined and combined[fact["id"]] != normalized:
                raise ValueError(f"Conflicting definitions for fact {fact['id']!r}")
            combined[fact["id"]] = normalized
        required = list(combined.values())
    notes = ""
    if path.suffix.lower() == ".pptx":
        if query:
            raise ValueError("Query parameters require an HTML input")
        d = deck(path, visible_only=True, asset_scan=assets is not None)
        text = "\n".join(s["text"] for s in d["slides"])
        fact_text = "\n".join(s["visible_text"] for s in d["slides"])
        notes = "\n".join(s["notes"] for s in d["slides"])
        errors, sizes, telemetry = d["contrast"], d["sizes"], d["telemetry"]
        if assets is not None:
            assets_mod = companion("prism_assets")
            d["assets"], covered = assets_mod.deck_check(
                path, assets, d["slides"], contrast_ratio, companion("prism_review").render_pages)
            errors = [err for err in errors if err["location"] not in covered]
            exempted = set()
            for slide in d["slides"]:
                prefix = f"{slide['slide']}/"
                slide_rasters = [g for g in d["geometry"] if len(g) >= 2 and g[1] == "full_slide_raster" and g[0].startswith(prefix)]
                if assets_mod.is_stage_exempt(slide, slide_rasters):
                    exempted.add(slide_rasters[0][0])
            if exempted:
                d["geometry"] = [g for g in d["geometry"] if not (len(g) >= 2 and g[1] == "full_slide_raster" and g[0] in exempted)]
                d["full_slide_rasters"] = max(0, d["full_slide_rasters"] - len(exempted))
        geometry = dict(passed=not d["geometry"], issues=d["geometry"], full_slide_rasters=d["full_slide_rasters"])
        native = {k:sum(s[k] for s in d["slides"]) for k in ("native_shapes", "native_tables", "native_charts")}
        pages = [{k: s[k] for k in ("slide", *native)} for s in d["slides"]]
        live = dict(passed=None, status="UNAVAILABLE", scope="inventory_only",
                    reason="Verify core objects per slide and edit in target application",
                    pages=pages, **native, full_slide_rasters=d["full_slide_rasters"])
    elif path.suffix.lower() == ".html" or path.name.lower().partition("?")[0].endswith(".html"):
        d = html(path, "diagnose" if diagnosing else "verify", medium, assets, viewports, query,
                 storyboard_data=storyboard_data, scroll_scan=scroll_scan, pack_ground=pack_ground)
        fact_text = text = "\n".join(d["lines"])
        sizes = [r["size"] for r in d["runs"]]
        image_runs = d.get("image_runs", ())
        errors = [issue for i,r in enumerate(d["runs"]) if i not in image_runs and
                  (issue := contrast_issue(r["text"], r["fg"], r["bg"], r["size"]))]
        geometry = {k:d[k] for k in ("scrollWidth","innerWidth","negative_margins","overlaps","occlusions")}
        post_overlaps = d.get("post_interaction_overlaps", [])
        if post_overlaps:
            geometry["overlaps"] = [*geometry["overlaps"], *post_overlaps]
        geometry["passed"] = d["scrollWidth"]<=d["innerWidth"] and not (geometry["overlaps"] or d["negative_margins"] or d["occlusions"])
        if medium in STATIC_MEDIA:
            live = dict(passed=True, applicable=False, reason=f"Controls are not operated in {medium} media")
        else:
            live = {k:d[k] for k in ("control_groups","dead_controls","dead_groups")}
            if "unverified_controls" in d:
                live["unverified_controls"] = d["unverified_controls"]
            # v5 exposes whether any tested control was dead. Track missing probes separately.
            live["passed"] = not d["dead_controls"]
            if live["passed"] and live.get("unverified_controls"):
                live["status"] = "UNAVAILABLE"
        telemetry = {k:d[k] for k in ("ui_color_shares","ui_accent_share","neutral_share","bordered_container_count")}
    else:
        raise ValueError("verify accepts .pptx or .html")
    checks = dict(fact_coverage=coverage(fact_text, required, notes, d.get("fact_regions")), contrast_floor=dict(passed=not errors, issues=errors),
                  geometry_integrity=geometry, editability_or_liveness=live)
    if "viewport_fit" in d:
        checks["viewport_fit"] = d["viewport_fit"]
    for key in ("hidden_at_rest", "sticky_seam"):
        if key in d:
            checks[key] = {"passed": not d[key], "issues": d[key]}
    if assets is not None:
        checks["assets"] = d["assets"]
    telemetry.update(font_scale_ratio=max(sizes)/min(sizes) if sizes and min(sizes)>0 else None,
                     word_count=len(re.findall(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+", text)))
    if brand:
        accent = brand_rules(brand)["palette"]["accent"]
        telemetry.update(brand=brand, brand_accent=accent, brand_accent_share=telemetry["ui_color_shares"].get(accent, 0))
    shares = telemetry["ui_color_shares"]
    telemetry["ui_color_shares"] = dict(list(shares.items())[:32])
    return dict(**check_result(checks), boundary_checks=checks, aesthetic_telemetry=telemetry), d, shares

def check_result(checks):
    """Keep the v5 no-hard-failure flag separate from completeness of machine checks."""
    unavailable = [k for k, v in checks.items()
                   if v["passed"] is None or (v["passed"] and v.get("status") == "UNAVAILABLE")]
    failed = [k for k, v in checks.items() if v["passed"] is False]
    status = "FAIL" if failed else "UNAVAILABLE" if unavailable else "PASS"
    return dict(all_passed=not failed, machine_status=status, unavailable=unavailable,
                failed=failed, scope="machine checks only", visual="UNAVAILABLE",
                functional="UNAVAILABLE", export="UNAVAILABLE")

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐⭕]")
OPS = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b}

def signals(path, d, shares, report):
    """Scenario-free measurements that diagnostics compare against scenario-dependent thresholds."""
    t = report["aesthetic_telemetry"]
    hsv = {k: colorsys.rgb_to_hsv(*(v / 255 for v in bytes.fromhex(k[1:]))) for k in shares}
    chroma = {k: share for k, share in shares.items() if _is_accent_color(k)}
    buckets = Counter()
    for k, share in chroma.items():
        buckets[int(hsv[k][0] * 12) % 12] += share
    ground = next(iter(shares), None)  # area_stats orders shares by area
    violet = companion("prism_color").default_violet  # the palette generator guards its output with the same predicate
    out = dict(ui_accent_share=t["ui_accent_share"], chromatic_hue_count=sum(v >= .002 for v in buckets.values()),
               default_violet_share=round(sum(share for k, share in chroma.items() if violet(k)), 6),
               ground_luminance=round(luminance(ground), 4) if ground else None, pure_black_share=shares.get("#000000", 0),
               font_scale_ratio=t["font_scale_ratio"])
    if path.suffix.lower() == ".pptx":
        views, titles = max(1, len(d["slides"])), [s["title"] for s in d["slides"] if s["title"].strip()]
        sections = [(s["title"], s["text"].replace(s["title"], "", 1)) for s in d["slides"] if s["title"].strip()]
        with ZipFile(path) as package:
            parts = {i.filename: package.read(i) for i in package.infolist()
                     if re.fullmatch(r"ppt/(slides/slide|charts/chart)\d+\.xml", i.filename)}
        charts = [x for name, x in parts.items() if name.startswith("ppt/charts/")]
        slide_xml = [x for name, x in parts.items() if name.startswith("ppt/slides/")]
        run = best = 0
        for prev, cur in zip([None] + d["slides"], d["slides"]):
            sig = lambda s: s and (s["shape_count"], s["native_charts"], s["native_tables"], s["media_images"])
            run = run + 1 if prev and sig(prev) == sig(cur) else 1
            best = max(best, run)
        out.update(boxed_per_view=round(d["telemetry"]["bordered_container_count"] / views, 3),
                   shadow_count=sum(x.count(b"outerShdw") for x in slide_xml),
                   gradient_count=sum(len(re.findall(rb"<(?:\w+:)?gradFill[ >]", x)) for x in slide_xml),
                   legend_charts=sum(bool(re.search(rb"<(?:\w+:)?legend[ >]", x)) and len(re.findall(rb"<(?:\w+:)?ser>", x)) <= 5
                                     for x in charts),
                   layout_repeat_run=best)
    else:
        views, titles = max(1.0, d["scrollHeight"] / d["innerHeight"]), [h for h in d["headings"] if h.strip()]
        sections = [(s["title"], " ".join(s["body"])) for s in d["sections"]]
        out.update(boxed_per_view=round(d["boxed_count"] / views, 3), shadow_count=d["shadow_count"],
                   gradient_count=d["gradient_count"], legend_charts=None, layout_repeat_run=None)
    # Assess titles against the evidence in their own slide or section. Periods alone aren't quantities.
    quantitative_titles = [title for title, body in sections if METRIC.search(PERIOD.sub("", REFERENCE_NUMBER.sub("", body)))]
    raw_text = "\n".join(s["text"] for s in d["slides"]) if path.suffix.lower() == ".pptx" else "\n".join(d["lines"])
    cjk_chars = len(re.findall(r"[\u3400-\u9fff]", raw_text))
    latin_words = len(re.findall(r"[^\W_\u3400-\u9fff]+", raw_text))
    effective_words = latin_words + 0.5 * cjk_chars
    out.update(words_per_view=round(effective_words / max(views, 1), 1), primary_anchor_count=d["primary_anchor_count"],
               topic_title_share=(round(sum(not re.search(r"\d", s) for s in quantitative_titles) / len(quantitative_titles), 3)
                                 if quantitative_titles else None),
               emoji_heading_count=sum(bool(EMOJI.search(s)) for s in titles))
    return out

def boundary_findings(checks, axes):
    medium_note = {"projector": "; a projector washes it out for the whole room", "print": "; print loses further tone range"}
    out = []
    for key, fid in BOUNDARY.items():
        if key not in checks:
            continue
        c = checks[key]
        if c["passed"] is not False:
            continue
        if key == "contrast_floor":
            worst = min(c["issues"], key=lambda i: i["ratio"])
            measured = f"{len(c['issues'])} text runs under the WCAG floor; worst {worst['ratio']}:1 < {worst['minimum']}:1"
            why = "Text under the floor is unreadable for low-vision readers in any scenario" + medium_note.get(axes.get("medium"), "") + "."
            fix = "Widen the ink/ground lightness gap (about 50 tone units for 4.5:1); never lower the floor."
        elif key == "fact_coverage":
            measured = f"coverage {c['coverage']:.0%}; missing {', '.join(map(str, c['missing']))}"
            near = c.get("near_misses") or {}
            if near:
                parts = [f"{fid}「{snips[0]}」" for fid, snips in list(near.items())[:3] if snips]
                if parts:
                    measured += f"；近似命中：{'；'.join(parts)}——检查限定符（< > ≥ ≤ 约 ~）或单位是否与事实一致"
            why = "A required fact is missing from its delivery scope."
            fix = "Restore each fact on the visible surface or in its explicitly required speaker notes."
        elif key == "geometry_integrity":
            issues = c["issues"] if "issues" in c else [*c["overlaps"], *c["negative_margins"], *c["occlusions"]] + (
                ["horizontal_overflow"] if c["scrollWidth"] > c["innerWidth"] else [])
            measured = f"{len(issues)} geometry issues"
            why = "Overflow, collisions or undeclared CJK fonts break reading order and read as unfinished work."
            fix = "Fit every element inside its canvas without collisions; declare an East Asian font on CJK runs."
            if c.get("occlusions"):
                first_cover = c["occlusions"][0]
                measured += f"; {first_cover['text']!r} covered by {first_cover['covered_by']}"
                fix = "Move the covering layer clear of the text and check its stacking order."
        elif key == "hidden_at_rest":
            measured = "opacity=0, or first-screen text below 0.85: " + ", ".join(c["issues"])
            why = "The reader cannot see this content, or sees it washed out, at initial load with reduced motion."
            fix = "Show the resting content at full opacity before enabling any reveal effect."
        elif key == "sticky_seam":
            measured = " | ".join(f"{i['prev']} (top={i['prev_top']}, bottom={i['prev_bottom']}) to "
                                  f"{i['next']} (top={i['next_top']}): {i['gap']}px gap at scrollY={i['scroll_y']}"
                                  for i in c["issues"])
            why = "A narrow gap between pinned bars exposes a moving strip of the page."
            fix = "Set the second bar's sticky offset to the first bar's rendered bottom edge."
        elif key == "viewport_fit":
            measured = "; ".join(f"{v['w']}x{v['h']} left_gap={v['left_gap']} right_gap={v['right_gap']} "
                                 f"scrollWidth={v['scrollWidth']}" for v in c["viewports"] if not v["passed"])
            why = "The content overflows horizontally or leaves uneven margins at the reader's viewport."
            fix = "固定设计画布须用 `margin-inline:auto` / `max-width + width:calc(100% - 2×gutter)` 居中；在用户真实视口复验"
        elif key == "assets":
            measured = ", ".join(f"{i['id']}: {i['issue']}" for i in c["issues"])
            why = "The reader cannot attribute the image, distinguish an illustration, or read its overlaid text."
            fix = "Bind each photo and its visible credit, label generated illustrations, and raise image-overlay contrast to 4.5:1."
        else:
            blockers = c.get("inactive_act_blockers") or []
            if c.get("dialog_failures"):
                measured = ", ".join(f"{d['label']}: {d['status']}" for d in c["dialog_failures"])
                why = "A dialog does not open, dismiss or return focus to its trigger."
                fix = "Check the trigger, Escape or close button, and focus restoration after dismissal."
            elif blockers:
                measured = "inactive_act_intercepts: " + ", ".join(
                    f"{b['selector']} (act={b.get('act')}, blocked={b.get('blocked_points')}, by={b.get('blocker_acts')})"
                    for b in blockers
                )
                why = "An inactive act intercepts pointer clicks or blocks a required control."
                fix = "Add pointer-events:none, inert, and aria-hidden='true' to inactive acts."
            else:
                measured = f"dead_controls={c.get('dead_controls', 0)}, full_slide_rasters={c.get('full_slide_rasters', 0)}"
                why = "A control that changes nothing, or a slide that is one picture, breaks trust and editability."
                fix = "Wire every control to a visible state change or remove it; rebuild raster slides as native objects."
        out.append(dict(id=fid, tier="boundary", severity="boundary", mechanism="hard-boundary", measured=measured,
                        why_it_hurts_scenario=why, causal_fix=fix, waivable=False, confidence="measured"))
    return out

def chrome_chroma(samples):
    """Start after the largest circular gap so a cluster can span zero degrees."""
    inks = []
    for hex_value in samples:
        _, chroma, hue = companion("prism_color").hex_oklch(hex_value)
        if chroma > .12:
            inks.append((hue, hex_value))
    if len(inks) <= 3:
        return []
    inks.sort()
    start = max(range(len(inks)), key=lambda i: (inks[i][0] - inks[i-1][0]) % 360)
    clusters = []
    first_hue = None
    for hue, ink in inks[start:] + inks[:start]:
        if first_hue is None or (hue - first_hue) % 360 > 25:
            clusters.append([])
            first_hue = hue
        clusters[-1].append((hue, ink))
    if len(clusters) <= 3:
        return []
    representatives = []
    for cluster in clusters:
        hue, ink = cluster[0]
        labels = dict.fromkeys(label for _, color in cluster for label in samples[color])
        representatives.append(f"{ink} ({hue:.1f}°, {', '.join(list(labels)[:3])})")
    return [f"{len(clusters)} high-chroma hue clusters: " + "; ".join(representatives)]


def parse_locale_currency(value):
    mapping = {}
    for item in value.split(","):
        locale, _, values = item.partition(":")
        locale = locale.strip().upper()
        tokens = [token.strip() for token in values.split("/")]
        if (not re.fullmatch(r"[A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)*", locale) or locale in mapping
                or not all(re.fullmatch(r"[^,/:\s]+", token) for token in tokens)):
            raise ValueError("--locale-currency expects LOCALE:TOKEN[/TOKEN],... with distinct locale keys")
        mapping[locale] = tokens
    return mapping


REPEATED_NUMBER = re.compile(r"(?<![0-9A-Za-z])(\d+)[ \t]+\1(?=[ \t]*[\u4e00-\u9fffA-Za-z])")

def copy_hygiene(runs, titles, mapping):
    locked, currencies = None, None
    if mapping:
        locales = "|".join(map(re.escape, sorted(mapping, key=len, reverse=True)))
        names = {m.upper() for title in titles for m in
                 re.findall(rf"(?<![A-Za-z0-9_])(?:{locales})(?![A-Za-z0-9_])", title, re.I | re.ASCII)}
        if len(names) == 1:
            locked = names.pop()
            allowed = {t.casefold() for t in mapping[locked]}
            # Match the longest complete token first: a shared symbol may end a longer currency token.
            tokens = sorted({t for group in mapping.values() for t in group}, key=lambda t: (-len(t), t))
            currencies = re.compile(r"(?<![A-Za-z])(?:" + "|".join(map(re.escape, tokens)) + r")(?![A-Za-z])",
                                    re.I | re.ASCII)
    repeats, mismatches = [], {}
    for run in runs:
        if run.get("clipped"):
            continue
        text = run["text"]
        for match in REPEATED_NUMBER.finditer(text):
            if len(repeats) >= 5:
                break
            repeats.append("repeated number: " + text[max(0, match.start()-24):match.end()+48])
        if currencies:
            for match in currencies.finditer(text):
                token = match[0].casefold()
                if token not in allowed and token not in mismatches:
                    sample = text[max(0, match.start()-24):match.end()+48]
                    mismatches[token] = f"locale {locked}, unexpected {match[0]}: {sample}"
    return [*repeats, *mismatches.values()]


def _resolve_storyboard_path(storyboard, brief, brief_dir=None):
    """Priority: CLI --storyboard > brief.experience.storyboard (relative to brief.json dir) > None."""
    if storyboard is not None:
        return Path(storyboard)
    experience = (brief or {}).get("experience")
    if isinstance(experience, dict):
        raw_sb = experience.get("storyboard")
        if isinstance(raw_sb, str) and raw_sb.strip():
            candidate = Path(raw_sb.strip())
            if not candidate.is_absolute() and brief_dir is not None:
                return Path(brief_dir) / candidate
            return candidate
    return None


def diagnose(path, axes, facts=None, brand=None, waive=(), brief=None, assets=None, viewports=None,
             query="", locale_currency=None, storyboard=None, story_lock=None, brief_dir=None, scroll_scan=None,
             review_mode=None, reference=None):
    """verify() plus scenario-conditioned critique. Pass/fail and exit code stay verify's; findings are advisory."""
    path, query = inspection_target(path, query)
    if review_mode in ("replicate", "modify") or reference is not None:
        companion("prism_review").validate_reference(review_mode, reference, path)
    sb_path = _resolve_storyboard_path(storyboard, brief, brief_dir=brief_dir)
    if story_lock is not None and sb_path is None:
        raise ValueError("--story-lock requires --storyboard or brief.experience.storyboard")
    story_summary = None
    sb_data = None
    if sb_path is not None:
        sb_mod = load_lib("storyboard")
        contract_failure = check_result({"storyboard": {"passed": False}})
        sb_check = sb_mod.check_storyboard(sb_path, assets_path=assets)
        if not sb_check["all_passed"]:
            return {
                **contract_failure,
                "axes": axes,
                "boundary_checks": {},
                "findings": [],
                "waived": [],
                "omitted": [],
                "story": {
                    "profile": sb_check["profile"],
                    "contract_status": "invalid",
                    "driver": sb_check["driver"],
                    "act_ids": sb_check["act_ids"],
                    "errors": sb_check["errors"],
                    "advisories": sb_check["advisories"],
                },
            }
        contract_status = "unlocked"
        sb_data = json.loads(sb_path.read_text(encoding="utf-8-sig"))
        if story_lock is not None:
            lock_data = json.loads(Path(story_lock).read_text(encoding="utf-8-sig"))
            assets_bundle = sb_mod.read_assets_bundle(assets) if assets is not None else None
            lock_result = sb_mod.verify_lock(sb_data, lock_data, assets_data=assets_bundle)
            if lock_result["status"] == "contract_changed":
                return {
                    **contract_failure,
                    "axes": axes,
                    "boundary_checks": {},
                    "findings": [],
                    "waived": [],
                    "omitted": [],
                    "story": {
                        "profile": sb_check["profile"],
                        "contract_status": "contract_changed",
                        "driver": sb_check["driver"],
                        "act_ids": sb_check["act_ids"],
                        "changed": lock_result["changed"],
                        "action": lock_result["action"],
                        "advisories": sb_check["advisories"],
                    },
                }
            contract_status = lock_result["status"]
        story_summary = {
            "profile": sb_check["profile"],
            "contract_status": contract_status,
            "driver": sb_check["driver"],
            "act_ids": sb_check["act_ids"],
            "advisories": sb_check["advisories"],
        }
    known = ({d["id"] for d in causal()["diagnostics"]} | SAFETY_RULES.keys() | REFLEX_RULES.keys()
             | PACK_RULES.keys() | LAUNCH_RULES.keys())
    waived, reflex_reasons = [], {}
    for item in waive:
        fid, sep, reason = item.partition(":")
        if fid in BOUNDARY.values() or fid.startswith("B-"):
            raise ValueError(f"{fid} is a hard boundary and cannot be waived")
        if fid not in known or not reason.strip():
            raise ValueError(f"--waive expects <diagnostic id>:<reason>; got {item!r}; valid ids: {', '.join(sorted(known))}")
        if fid in REFLEX_RULES:
            reason = reason.strip()
            words = re.findall(r"\w+", reason.casefold())
            generic = {"approved", "intentional", "looks", "look", "good", "ok", "okay", "by", "design",
                       "this", "that", "is", "it", "was", "a", "an", "the", "and", "as", "expected", "for",
                       "me", "to", "fine", "very", "entirely", "completely", "absolutely", "on", "purpose",
                       "intended", "here", "choice", "decision", "already", "explicitly", "reviewed",
                       "review", "reviewer", "team", "requested", "user", "brief", "per"}
            if len(reason) < 24 or not (set(words) - generic):
                raise ValueError(f"{fid} requires a specific waiver reason of at least 24 characters.")
            if reason in reflex_reasons and reflex_reasons[reason] != fid:
                raise ValueError("Two different reflex waivers cannot reuse the same reason.")
            reflex_reasons[reason] = fid
        waived.append({"id": fid, "reason": reason})
    mapping = parse_locale_currency(locale_currency) if locale_currency is not None else None
    manifest = companion("prism_assets").read_manifest(assets) if assets is not None else None
    asset_pack_summary = None
    asset_pack_findings = []
    if assets is not None:
        raw_assets = json.loads(Path(assets).read_text(encoding="utf-8-sig"))
        if isinstance(raw_assets, dict) and raw_assets.get("pack_spec") is not None:
            pack_result = load_lib("asset_pack").check_pack(assets)
            asset_pack_findings = pack_result["findings"]
            asset_pack_summary = {
                "pack_id": pack_result["pack_id"],
                "ground": pack_result["ground"],
                "assets_checked": pack_result["assets_checked"],
                "unverified": pack_result["unverified"],
                "drift": pack_result["drift"],
            }
    report, raw, shares = _verify(path, facts, brand, medium=axes.get("medium"), brief=brief, diagnosing=True,
                                  assets=manifest, viewports=viewports, query=query,
                                  storyboard_data=sb_data, scroll_scan=scroll_scan,
                                  pack_ground=asset_pack_summary["ground"] if asset_pack_summary else None)
    if "primaryTitles" in raw:
        raw["copy_hygiene"] = copy_hygiene(raw["runs"], raw["primaryTitles"], mapping)
        if axes.get("medium") != "print":
            raw["chrome_chroma"] = chrome_chroma(raw["chromeColors"])
    measured = signals(path, raw, shares, report)
    # A declared 2-4 hue palette plus its positive/negative pair is not hue noise.
    palette_k = (brief or {}).get("palette_k", 0)  # read_brief has already validated and reconciled palette.hues
    hits = []
    for fid, (metric, severity, mechanism, why, fix) in SAFETY_RULES.items():
        locations = raw.get(metric, [])
        if locations:
            hits.append(dict(id=fid, tier="diagnostic", severity=severity, mechanism=mechanism, measured=" | ".join(locations),
                             why_it_hurts_scenario=why, causal_fix=fix, waivable=True, confidence="measured"))
    for rule in causal()["diagnostics"]:
        value = measured[rule["metric"]]
        limit = max(3, int(palette_k) + 2) if rule["id"] == "D-hue-noise" and palette_k >= 2 else rule["value"]
        scene = next((terms for _, terms in rule["_when"] if holds(terms, axes)), None)
        if value is None or scene is None or any(holds(c, axes) for c in rule["_skip"]) or not OPS[rule["op"]](value, limit):
            continue
        context = ", ".join(f"{a}={axes[a]}" for a, _ in scene)
        hits.append(dict(id=rule["id"], tier="diagnostic", severity=rule["severity"], mechanism=rule["mechanism"],
                         measured=f"{rule['metric']}={round(value, 4):g}; flagged when {rule['op']} {limit:g}",
                         why_it_hurts_scenario=(f"For {context}: " if context else "") + rule["harm"].format(value=value),
                         causal_fix=rule["fix"], waivable=True, confidence=rule["confidence"]))
    if "fingerprint" in raw:
        ledger = companion("prism_ledger")
        fp, reflex = raw["fingerprint"], raw["reflex"]
        if brand is None and ledger.default_palette(fp):
            reflex["R-claude-default"] = [fp["bg_hex"], fp["display_font"], *fp["accent_hexes"]]
        here = str(path.resolve())
        for prior in ledger.recent(companion("prism_env").state_home(), 3):
            if prior["path"] == here and (not brief or "project" not in brief or brief["project"] == prior["project"]):
                continue
            pair = ledger.compare_pair(fp, prior)
            if pair["is_clone"] and review_mode not in ("replicate", "modify"):
                reflex.setdefault("R-sibling-clone", []).append(
                    f"{prior['path']} (palette={pair['palette_distance']:.4f}, layout={pair['layout_corr']:.4f})")
        for fid, evidence in reflex.items():
            harm, fix = REFLEX_RULES[fid]
            hits.append(dict(id=fid, tier="reflex", severity="minor", mechanism="visual-repetition",
                             measured=" | ".join(evidence), why_it_hurts_scenario=harm,
                             causal_fix=fix, waivable=True, confidence="heuristic"))
    if asset_pack_findings:
        hits.extend(asset_pack_findings)

    checks = report["boundary_checks"]
    info_findings = []
    # Conservative asset-only fallback probe for non-storyboard pages with stage-bound late assets.
    if "_fallback_probe_result" in raw and manifest is not None:
        lc_mod = load_lib("launch_checks")
        fb_assets = lc_mod.check_assets_multistate(raw["_fallback_probe_result"], manifest, storyboard=None)
        checks["assets"] = lc_mod.merge_asset_checks(checks["assets"], fb_assets)
    # Full multi-state evaluation when storyboard or --scroll-scan ran.
    if "_stage_probe_result" in raw:
        lc_mod = load_lib("launch_checks")
        pack_ground = asset_pack_summary["ground"] if asset_pack_summary else (sb_data or {}).get("stage", {}).get("ground")
        launch_eval = lc_mod.evaluate_stage_probe(
            raw["_stage_probe_result"],
            storyboard=sb_data,
            assets=manifest,
            pack_ground=None,  # rendered seams precomputed while screenshots existed
        )
        if raw.get("_precomputed_seams"):
            launch_eval["findings"].extend(raw["_precomputed_seams"])
        elif pack_ground and raw["_stage_probe_result"].snapshots:
            # No screenshots left on disk if not precomputed; skip gracefully.
            pass
        if launch_eval["assets_check"] is not None:
            checks["assets"] = lc_mod.merge_asset_checks(checks["assets"], launch_eval["assets_check"])
        if launch_eval["hidden_check"] is not None:
            checks["hidden_at_rest"] = launch_eval["hidden_check"]
        dialog_failures = [p for p in raw["_stage_probe_result"].read_probes
                           if "dialog_opened" in p and p["status"] != "dialog_verified"]
        if dialog_failures:
            checks["editability_or_liveness"].update(passed=False, status="FAIL", dialog_failures=dialog_failures)
        if launch_eval["hard_liveness_blockers"]:
            live = checks.setdefault("editability_or_liveness", {"passed": True})
            live.update(passed=False, status="FAIL")
            live["inactive_act_blockers"] = launch_eval["hard_liveness_blockers"]
        ambient = launch_eval["ambient"]
        if ambient["all_gradients_ambient"]:
            hits = [h for h in hits if h["id"] != "D-gradient-chrome"]
            info_findings.extend(ambient["info_findings"])
        elif ambient["blocked_findings"]:
            hits = [h for h in hits if h["id"] != "D-gradient-chrome"]
            hits.extend(ambient["blocked_findings"])
        elif ambient["info_findings"]:
            info_findings.extend(ambient["info_findings"])
        other_launch = [f for f in launch_eval["findings"] if f["id"] != "D-gradient-chrome"]
        hits.extend(other_launch)
        stats = launch_eval["story_stats"]
        if story_summary is None:
            story_summary = {"mode": "scroll_scan", **stats}
        else:
            story_summary.update(stats)

    hits.sort(key=lambda f: f["severity"] != "major")
    waived_ids = {w["id"] for w in waived}
    findings = (boundary_findings(checks, axes)
                + [f for f in hits if f["id"] not in waived_ids]
                + [f for f in info_findings if f["id"] not in waived_ids])
    result = {**check_result(checks), "axes": axes, "boundary_checks": checks,
              "findings": findings, "waived": waived, "omitted": []}
    if path.suffix.lower() == ".pptx":
        result["baseline_triage"] = compute_baseline_triage(raw)
    if story_summary is not None:
        result["story"] = story_summary
    if asset_pack_summary is not None:
        result["asset_pack"] = asset_pack_summary
    return result


def adapt(target, path, out, size="1080x1440", grayscale=False):
    """Export an HTML artifact to social PNG (2x LANCZOS + safe-zone check) or print PDF (+ optional grayscale PNG)."""
    if target not in ("social", "print"):
        raise ValueError(f"Unknown adapt target {target!r}; expected social or print")
    path, out = Path(path), Path(out)
    if path.suffix.lower() not in (".html", ".htm"):
        raise ValueError("adapt accepts an .html input")
    if not path.is_file():
        raise ValueError(f"adapt input not found: {path}")
    out.parent.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    from playwright.sync_api import sync_playwright
    uri = path.resolve().as_uri()
    if target == "social":
        match = re.fullmatch(r"([1-9][0-9]*)[xX]([1-9][0-9]*)", str(size).strip())
        if not match:
            raise ValueError(f"--size expects WxH (e.g. 1080x1440); got {size!r}")
        width, height = map(int, match.groups())
        margin_x, margin_y = round(width * 0.04), round(height * 0.04)
        with sync_playwright() as pw:
            browser = launch_chromium(pw)
            try:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=2,
                    reduced_motion="reduce",
                )
                try:
                    page = context.new_page()
                    page.goto(uri, wait_until="load")
                    page.evaluate("document.fonts.ready")
                    safe_zone = page.evaluate("""([w, h, mx, my]) => {
                      const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
                      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                      const violations = [];
                      for (let n; (n = walker.nextNode()); ) {
                        const e = n.parentElement, txt = n.textContent.trim();
                        if (!txt || !e || e.closest('script,style,template,.sr-only,.visually-hidden') || !visible(e)) continue;
                        const range = document.createRange(); range.selectNodeContents(n);
                        for (const r of range.getClientRects()) {
                          if (r.width <= 1 || r.height <= 1) continue;
                          if (r.left < mx) violations.push({text: txt.slice(0, 48), edge: 'left', px: Math.round(r.left)});
                          else if (r.right > w - mx) violations.push({text: txt.slice(0, 48), edge: 'right', px: Math.round(w - r.right)});
                          if (r.top < my) violations.push({text: txt.slice(0, 48), edge: 'top', px: Math.round(r.top)});
                          else if (r.bottom > h - my) violations.push({text: txt.slice(0, 48), edge: 'bottom', px: Math.round(h - r.bottom)});
                          if (violations.length >= 20) break;
                        }
                        if (violations.length >= 20) break;
                      }
                      const scrollW = Math.max(document.body.scrollWidth, document.documentElement.scrollWidth);
                      const scrollH = Math.max(document.body.scrollHeight, document.documentElement.scrollHeight);
                      const overflow_x = scrollW > w + 1, overflow_y = scrollH > h + 1;
                      return {
                        passed: !violations.length && !overflow_x && !overflow_y,
                        margin_px: {x: mx, y: my},
                        overflow_x, overflow_y,
                        scroll_size: [scrollW, scrollH],
                        violations,
                      };
                    }""", [width, height, margin_x, margin_y])
                    png = page.screenshot(animations="disabled")
                finally:
                    context.close()
            finally:
                browser.close()
        with Image.open(BytesIO(png)) as im:
            rendered = im.convert("L") if grayscale else im.convert("RGB")
            final = rendered.resize((width, height), Image.Resampling.LANCZOS)
            final.save(out, format="PNG")
        return {"target": "social", "input": str(path.resolve()), "out": str(out.resolve()),
                "size": [width, height], "render_scale": 2, "grayscale": bool(grayscale),
                "safe_zone": safe_zone}

    grayscale_pngs = []
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            context = browser.new_context(
                viewport={"width": 794, "height": 1123},
                device_scale_factor=1,
                reduced_motion="reduce",
            )
            try:
                page = context.new_page()
                page.emulate_media(media="print")
                page.goto(uri, wait_until="load")
                page.evaluate("document.fonts.ready")
                png_direct = out.suffix.lower() == ".png" and grayscale
                with tempfile.TemporaryDirectory(prefix="prism-adapt-") as tmp:
                    pdf_path = Path(tmp) / "print.pdf" if png_direct else out
                    page.pdf(path=str(pdf_path), print_background=True, prefer_css_page_size=True)
                    if grayscale:
                        pdftoppm = shutil.which("pdftoppm")
                        if pdftoppm:
                            prefix = Path(tmp) / "page"
                            subprocess.run([pdftoppm, "-r", "150", "-png", str(pdf_path), str(prefix)],
                                           check=True, timeout=120, capture_output=True, text=True)
                            rendered_pages = sorted(Path(tmp).glob("page-*.png"),
                                                    key=lambda p: int(p.stem.split("-")[-1]))
                        else:
                            fallback_png = Path(tmp) / "page-1.png"
                            fallback_png.write_bytes(page.screenshot(full_page=True, animations="disabled"))
                            rendered_pages = [fallback_png]
                        for idx, rp in enumerate(rendered_pages, 1):
                            if png_direct:
                                dest = out if idx == 1 else out.with_name(f"{out.stem}_p{idx}.png")
                            else:
                                dest = (out.with_suffix(".gray.png") if len(rendered_pages) == 1
                                        else out.with_name(f"{out.stem}.gray_p{idx}.png"))
                            with Image.open(rp) as im:
                                im.convert("L").save(dest, format="PNG")
                            grayscale_pngs.append(str(dest.resolve()))
            finally:
                context.close()
        finally:
            browser.close()
    res = {"target": "print", "input": str(path.resolve()), "out": str(out.resolve()),
           "grayscale": bool(grayscale)}
    if grayscale_pngs:
        res["grayscale_pngs"] = grayscale_pngs
    return res

def refuse_aliased_outputs(args):
    """Before any read or write: no output file may resolve (relative path, symlink, hard link or a case-only
    spelling difference, which aliases on case-insensitive APFS/NTFS) to another file arg. Case variants are refused on
    every filesystem, even before either file exists, since the check cannot know where the files will be written."""
    files = [(flag, getattr(args, attr, None)) for flag, attr in
             (("path", "path"), ("--brief", "brief"), ("--facts", "facts"), ("--assets", "assets"),
              ("--scores", "scores"), ("--from", "from_path"), ("--swatch", "swatch"),
              ("--grid", "grid"), ("--out", "out"), ("--lock", "lock"),
              ("--storyboard", "storyboard"), ("--story-lock", "story_lock"))]
    files = [(flag, Path(value)) for flag, value in files
             if value is not None and not (isinstance(value, str) and value.strip().lower().startswith(("http://", "https://")))]
    outputs = {"--swatch", "--out", "--grid", "--lock"}
    for i, (flag_a, a) in enumerate(files):
        for flag_b, b in files[i + 1:]:
            if not {flag_a, flag_b} & outputs:
                continue
            same = (str(a.resolve()).casefold() == str(b.resolve()).casefold()
                    or (a.exists() and b.exists() and a.samefile(b)))
            if same:
                raise ValueError(f"{flag_a} and {flag_b} both point to {a.resolve()}; refusing to overwrite it")

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    env = companion("prism_env")
    ledger = companion("prism_ledger")
    env.add_parsers(subs)
    ledger.add_parsers(subs)
    companion("prism_color").add_parsers(subs)
    subs.choices["palette"].add_argument("--medium", choices=AXES["medium"], help="delivery medium")
    adp = subs.add_parser("adapt", help="Export an HTML artifact to social PNG or print PDF/grayscale PNG")
    adp.add_argument("target", choices=("social", "print"))
    adp.add_argument("path", type=Path)
    adp.add_argument("--out", type=Path, required=True)
    adp.add_argument("--size", default="1080x1440", metavar="WxH",
                     help="target pixel size for social export (default: 1080x1440)")
    adp.add_argument("--grayscale", action="store_true",
                     help="export grayscale PNG preview for print (or grayscale output)")
    review = subs.add_parser("inspect", help="Render a local contact sheet or validate a pixel review")
    mode = review.add_mutually_exclusive_group(required=True)
    mode.add_argument("path", nargs="?", type=Path)
    mode.add_argument("--scores", type=Path)
    def review_options(command):
        command.add_argument("--mode", choices=["launch", "web", "original", "replicate", "modify", "deck"])
        command.add_argument("--reference", "--before", "--before-image", type=Path,
                             help="Frozen reference for replicate or before-image for modify")
    review_options(review)
    review.add_argument("--brief", type=Path)
    review.add_argument("--out-dir", type=Path)
    review.add_argument("--medium", choices=AXES["medium"], help="delivery medium for rendering")
    review.add_argument("--viewports", type=parse_viewports, metavar="WxH[,WxH...]",
                        help="One HTML viewport per inspect directory")
    review.add_argument("--storyboard", type=Path, metavar="FILE",
                        help="Optional storyboard contract to capture per-act stage shots and story-contact-sheet.png")
    review.add_argument("--assets", type=Path, metavar="FILE",
                        help="Optional assets.json manifest for stage exposure facts during inspect --storyboard")
    sb_parser = subs.add_parser("storyboard", help="Validate and lock a pre-build storyboard contract")
    sb_subs = sb_parser.add_subparsers(dest="storyboard_action", required=True)
    sb_check = sb_subs.add_parser("check", help="Check a storyboard JSON contract and optionally write a workflow lock")
    sb_check.add_argument("path", type=Path)
    sb_check.add_argument("--assets", type=Path, metavar="FILE", help="Optional assets.json manifest for reference and ground checks")
    sb_check.add_argument("--lock", type=Path, metavar="FILE", help="Write a workflow lock file when all hard checks pass")
    sb_check.add_argument("--out", type=Path, metavar="FILE", help="Write JSON result to file instead of stdout")
    ap_parser = subs.add_parser("asset-prompt", help="Compile a 7-part studio asset prompt or run pack pixel checks")
    ap_parser.add_argument("--assets", type=Path, required=True, metavar="FILE", help="assets.json manifest with pack_spec")
    ap_mode = ap_parser.add_mutually_exclusive_group(required=True)
    ap_mode.add_argument("--id", metavar="ASSET_ID", help="Compile prompt for a single asset id")
    ap_mode.add_argument("--check-pack", action="store_true", help="Run D-pack-ground, D-pack-drift and D-pack-safe-space checks")
    ap_parser.add_argument("--provider", choices=("host", "local-image", "licensed"), default="host",
                           help="Image provider routing hint (default: host)")
    ap_parser.add_argument("--out", type=Path, metavar="FILE", help="Write JSON result to file instead of stdout")
    for name in ("deconstruct", "extract-ir", "verify", "lookup", "diagnose"):
        sub = subs.add_parser(name)
        if name == "lookup":
            sub.add_argument("--surface", choices=("ppt","html"))
            sub.add_argument("--intent", default="")
            sub.add_argument("--flags", default="")
            sub.add_argument("--explain", metavar="ID", help="Full record of a lens card, craft, mechanism, rule or brand:<name>")
            sub.add_argument("--track", choices=TRACKS, help="Route craft directives; default from the brief's track or baseline_triage")
        else:
            # Path normalisation would collapse slashes inside an embedded query or http(s) URL.
            sub.add_argument("path", type=str if name in ("verify", "diagnose", "deconstruct") else Path)
        if name in ("lookup", "diagnose"):
            sub.add_argument("--axes", help="comma list of axis=value: " + "; ".join(f"{k}={'|'.join(v)}" for k, v in AXES.items()))
            sub.add_argument("--brief", type=Path, help="JSON with reader, axes, evidence, facts and unknowns")
        if name in ("verify", "lookup", "diagnose"):
            sub.add_argument("--brand")
        if name in ("verify", "extract-ir", "diagnose", "deconstruct"):
            sub.add_argument("--out", type=Path)
        if name == "deconstruct":
            sub.add_argument("--grid", type=Path, metavar="OUT_PNG",
                             help="write a magenta coordinate grid PNG overlay for image/HTML/URL inputs")
            sub.add_argument("--pick", action="append", default=[], metavar="X,Y",
                             help="sample 3x3 average RGB/hex/OKLCH colour at pixel coordinate X,Y (repeatable)")
        if name in ("verify", "diagnose"):
            sub.add_argument("--facts", type=Path)
            sub.add_argument("--require-complete", action="store_true",
                             help="Exit 3 if machine_status is UNAVAILABLE (v5 default: exit 0 unless failed)")
            sub.add_argument("--query", default="", metavar="KEY=VALUE[&...]",
                             help="HTML query string, appended after any query in the input path")
            sub.add_argument("--viewports", type=parse_viewports, metavar="WxH[,WxH...]",
                             help="HTML viewport sizes. Screen default: 1440x900,1920x1080,1512x982. "
                                  "Only the first runs all checks. Ignored for PPTX.")
        if name == "diagnose":
            review_options(sub)
            sub.add_argument("--waive", action="append", default=[], metavar="ID:REASON")
            sub.add_argument("--locale-currency", metavar="LOCALE:TOKEN[/TOKEN],...",
                             help="Check HTML currency labels when the title or primary heading names one locale")
            sub.add_argument("--assets", type=Path, metavar="FILE", help="Check image provenance, captions and rendered text-over-image contrast")
            sub.add_argument("--storyboard", type=Path, metavar="FILE", help="Optional storyboard contract to validate before diagnosing")
            sub.add_argument("--story-lock", type=Path, metavar="FILE", help="Optional workflow lock file to check against the storyboard")
            sub.add_argument("--scroll-scan", metavar="PCT[,PCT...]",
                             help="Comma-separated scroll depth percentages (e.g. 0,25,50,75,95) for multi-state probing")
        if name in ("verify", "lookup", "diagnose"):
            sub.add_argument("--medium", choices=AXES["medium"], help="delivery medium")
    args = parser.parse_args(argv)
    if args.action == "lookup" and not (args.surface or args.explain):
        parser.error("lookup requires --surface (or --explain RULE_ID)")
    try:
        if args.action in ("verify", "diagnose"):
            args.path, args.query = inspection_target(args.path, args.query)
        refuse_aliased_outputs(args)
        if args.action in ("lookup", "diagnose", "palette"):
            brief = read_brief(args.brief) if args.brief else None
            explicit_axes = parse_axes(args.axes or "")
            if getattr(args, "medium", None):
                if "medium" in explicit_axes and explicit_axes["medium"] != args.medium:
                    raise ValueError(f"Conflicting medium: --medium {args.medium!r} vs --axes medium={explicit_axes['medium']!r}")
                explicit_axes["medium"] = args.medium
            axes = {**(brief["axes"] if brief else {}), **explicit_axes}
        if args.action == "env":
            result = env.probe(env.state_home())
        elif args.action == "pref":
            result = env.preferences(args, env.state_home())
        elif args.action in ("ledger", "compare"):
            result = ledger.command(args, env.state_home(), launch_chromium)
        elif args.action == "palette":
            result = companion("prism_color").command(args, brief, axes, ledger.recent(env.state_home(), 3),
                                                      launch_fn=launch_chromium)
            if brief and brief.get("unknowns"):
                guard = format_placeholder_guard(brief["unknowns"])
                if guard:
                    result["placeholder_guard"] = guard
        elif args.action == "adapt":
            result = adapt(args.target, args.path, args.out, size=args.size, grayscale=args.grayscale)
        elif args.action == "inspect":
            prism_review = companion("prism_review")
            if args.scores:
                if args.mode or args.reference or args.brief or args.out_dir or args.storyboard or args.assets or args.viewports or args.medium:
                    parser.error("Only --scores is allowed when verifying a receipt")
                result = prism_review.assess(args.scores)
            else:
                result = prism_review.prepare(
                    args.path, read_brief(args.brief) if args.brief else None,
                    args.out_dir, launch_chromium, reference=args.reference,
                    viewports=args.viewports, medium=args.medium,
                    storyboard=args.storyboard, assets=args.assets, mode=args.mode, brief_file=args.brief,
                )
        elif args.action == "lookup" and args.explain:
            result = explain(args.explain)
        elif args.action == "lookup" and (args.axes is not None or brief is not None or getattr(args, "medium", None) is not None):
            result = lookup_axes(args.surface, axes, args.intent, args.flags, args.brand, brief["evidence"] if brief else None,
                                 args.track or brief_track(brief), unknowns=brief.get("unknowns") if brief else None)
        elif args.action == "lookup":
            result = lookup(args.surface, args.intent, args.flags, args.brand, args.track)
        elif args.action == "storyboard":
            result = load_lib("storyboard").run(args)
        elif args.action == "asset-prompt":
            result = load_lib("asset_pack").run(args)
        elif args.action == "diagnose":
            brief_dir = args.brief.resolve().parent if args.brief else None
            result = diagnose(args.path, axes, args.facts, args.brand, args.waive, brief, args.assets, args.viewports,
                              query=args.query, locale_currency=args.locale_currency,
                              storyboard=args.storyboard, story_lock=args.story_lock, brief_dir=brief_dir,
                              scroll_scan=args.scroll_scan, review_mode=args.mode, reference=args.reference)
        elif args.action == "verify":
            result = verify(args.path, args.facts, args.brand, args.medium, args.viewports, query=args.query)
        elif args.action == "extract-ir":
            result = extract_ir(args.path)
        else:
            result = deconstruct(args.path, grid=args.grid, picks=args.pick)
        output = compact(result) if args.action in ("lookup", "diagnose") else json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
        if args.action == "lookup" and result.get("kind") != "card" and len(output.encode("utf-8")) > WIRE_LIMIT:
            raise ValueError("This full custom catalog record exceeds the lookup byte budget. Shorten the source entry.")
        if getattr(args, "out", None) and args.action != "adapt":
            args.out.write_text(output+"\n", encoding="utf-8")
        else:
            print(output)
    except (OSError, ImportError, ValueError, KeyError, BadZipFile, re.error) as exc:
        parser.exit(2, f"prism: {exc}\n")
    if args.action == "storyboard":
        return 0 if result["all_passed"] else 2
    if args.action == "diagnose" and result.get("story", {}).get("contract_status") in ("invalid", "contract_changed"):
        return 2
    if args.action in ("verify", "diagnose") and args.require_complete and result.get("machine_status") == "UNAVAILABLE":
        return 3
    return int(args.action in ("verify", "diagnose") and not result["all_passed"])

if __name__ == "__main__":
    sys.exit(main())
