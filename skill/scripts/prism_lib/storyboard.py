"""Pre-build storyboard contract validation and workflow lock verification."""
import copy
import hashlib
import json
import math
import re
from pathlib import Path

try:
    import jsonschema
except ImportError:  # Optional fallback; explicit checks still enforce the contract.
    jsonschema = None

SCHEMA_VERSION = 1
# Applies within the single declared stage, never across document chapters.
DEFAULT_FORBIDDEN_POLARITY_FLIPS = True
MIN_ACTS = 2
MAX_ACTS = 12
SHORT_ACT_THRESHOLD = 0.08
ADVISORY_ACT_COUNT = 7
END_TOLERANCE = 1e-6
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "storyboard.v1.schema.json"


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _is_finite_number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _is_valid_selector(selector):
    """Conservative CSS selector sanity check accepting standard selectors and rejecting clear garbage."""
    if not _nonempty_str(selector):
        return False
    text = selector.strip()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return False
    if "://" in text:
        return False
    if text[0] in ">+~," or text[-1] in ">+~,#.":
        return False
    if re.search(r"##|\.\.|,,|>>|\+\+|~~", text):
        return False
    # Check balanced brackets, parentheses, and quotes.
    in_quote = None
    escaped = False
    stack = []
    pairs = {")": "(", "]": "["}
    for ch in text:
        if escaped:
            escaped = False
            continue
        if in_quote:
            if ch == "\\":
                escaped = True
            elif ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
        elif ch in ("(", "["):
            stack.append(ch)
        elif ch in (")", "]"):
            if not stack or stack[-1] != pairs[ch]:
                return False
            stack.pop()
        elif ch in ("{", "}", ";"):
            return False
    if in_quote or stack or escaped:
        return False
    # Reject bare combinator/punctuation tokens or leading unescaped digit in ID/class/type.
    if re.fullmatch(r"[\s#.>+~,:*=-]+", text):
        return False
    for segment in (seg.strip() for seg in text.split(",")):
        if not segment or segment[0] in ">+~" or segment[-1] in ">+~#.":
            return False
        if re.fullmatch(r"\d+", segment):
            return False
        # Require at least one valid selector token start.
        if not re.match(r"^[A-Za-z_*#.:\[]", segment):
            return False
        if re.search(r"[#.](?=$|[\s#.>+~,\[\]():])", segment):
            return False
        # Reject unquoted whitespace-only double combinators.
        if re.search(r"[>+~]\s*[>+~]", segment):
            return False
    return True


def _format_path(parts):
    if not parts:
        return "$"
    out = []
    for part in parts:
        if isinstance(part, int):
            if out:
                out[-1] = f"{out[-1]}[{part}]"
            else:
                out.append(f"[{part}]")
        else:
            out.append(str(part))
    return ".".join(out)


def _canonical_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def read_assets_bundle(path):
    """Read assets.json preserving optional top-level pack_spec without touching prism_assets."""
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(raw, list):
        return {"assets": raw, "pack_spec": None}
    if not isinstance(raw, dict):
        raise ValueError("--assets requires a JSON object with an assets array or a JSON array")
    entries = raw.get("assets")
    if not isinstance(entries, list):
        raise ValueError("--assets requires an assets array")
    pack_spec = raw.get("pack_spec")
    if pack_spec is not None and not isinstance(pack_spec, dict):
        raise ValueError("--assets pack_spec must be a JSON object")
    return {"assets": entries, "pack_spec": pack_spec}


def build_locked_fields(storyboard_data, assets_data=None):
    """Extract contract-locked fields; intentionally excludes acts[].intent and assets[].src."""
    stage = storyboard_data["stage"]
    acts = storyboard_data["acts"]
    locked = {
        "profile": storyboard_data["profile"].strip(),
        "driver": storyboard_data["driver"],
        "reduced_motion": (
            storyboard_data["reduced_motion"].strip()
            if _nonempty_str(storyboard_data.get("reduced_motion"))
            else None
        ),
        "stage": {
            "root": stage["root"].strip(),
            "pin": stage["pin"].strip(),
            "ground": stage["ground"].strip().lower(),
            "polarity": stage["polarity"],
            "forbidden_polarity_flips": stage.get("forbidden_polarity_flips", DEFAULT_FORBIDDEN_POLARITY_FLIPS),
        },
        "acts": [
            {
                "id": act["id"].strip(),
                "end": float(act["end"]),
                "hero": act["hero"].strip(),
                "enter": act["enter"].strip(),
                "assets": [a.strip() for a in (act.get("assets") or [])],
            }
            for act in acts
        ],
    }
    # Director transitions/bookend are locked only when declared, so legacy digests stay byte-identical.
    if isinstance(storyboard_data.get("transitions"), list):
        locked["transitions"] = [
            {
                "from": t["from"].strip(),
                "to": t["to"].strip(),
                "device": t["device"].strip(),
                "carrier": t["carrier"].strip(),
                "span": [float(t["span"][0]), float(t["span"][1])],
            }
            for t in storyboard_data["transitions"]
        ]
    bookend = storyboard_data.get("bookend")
    if isinstance(bookend, str):
        locked["bookend"] = bookend.strip()
    elif isinstance(bookend, dict):
        locked["bookend"] = {
            "opening_anchor": bookend["opening_anchor"].strip(),
            "closing_callback": bookend["closing_callback"].strip(),
        }
    pack_spec = assets_data.get("pack_spec") if isinstance(assets_data, dict) else None
    if isinstance(pack_spec, dict):
        locked["pack_spec"] = copy.deepcopy(pack_spec)
    return locked


def _digest(locked_fields):
    return "sha256:" + hashlib.sha256(_canonical_json(locked_fields).encode("utf-8")).hexdigest()


def build_lock(storyboard_data, assets_data=None):
    """Construct the lightweight workflow lock payload for a validated storyboard."""
    locked_fields = build_locked_fields(storyboard_data, assets_data=assets_data)
    required_assets = []
    seen = set()
    for act in locked_fields["acts"]:
        for ref in act["assets"]:
            if ref not in seen:
                seen.add(ref)
                required_assets.append(ref)
    return {
        "schema_version": SCHEMA_VERSION,
        "contract_digest": _digest(locked_fields),
        "act_ids": [act["id"] for act in locked_fields["acts"]],
        "ground": storyboard_data["stage"]["ground"].strip(),
        "required_assets": required_assets,
        "locked_fields": locked_fields,
    }


def _diff_values(old, new, path, changed):
    if isinstance(old, dict) and isinstance(new, dict):
        keys = []
        for k in old:
            keys.append(k)
        for k in new:
            if k not in old:
                keys.append(k)
        for key in keys:
            child = f"{path}.{key}" if path else str(key)
            if key not in old or key not in new:
                changed.append(child)
            else:
                _diff_values(old[key], new[key], child, changed)
        return
    if isinstance(old, list) and isinstance(new, list):
        common = min(len(old), len(new))
        for idx in range(common):
            child = f"{path}[{idx}]" if path else f"[{idx}]"
            _diff_values(old[idx], new[idx], child, changed)
        if len(old) != len(new):
            for idx in range(common, max(len(old), len(new))):
                changed.append(f"{path}[{idx}]" if path else f"[{idx}]")
        return
    if isinstance(old, bool) != isinstance(new, bool) or old != new:
        changed.append(path or "$")


def verify_lock(storyboard_data, lock_data, assets_data=None):
    """Compare current storyboard (+ optional pack_spec) against a workflow lock."""
    if not isinstance(lock_data, dict):
        raise ValueError("Storyboard lock must be a JSON object")
    if lock_data.get("schema_version") != SCHEMA_VERSION or isinstance(lock_data.get("schema_version"), bool):
        raise ValueError(f"Unsupported storyboard lock schema_version: {lock_data.get('schema_version')!r}")
    locked_fields = lock_data.get("locked_fields")
    if not isinstance(locked_fields, dict):
        raise ValueError("Storyboard lock is missing locked_fields")

    current_assets = None
    if assets_data is not None:
        if isinstance(assets_data, dict):
            current_assets = assets_data
        elif isinstance(assets_data, list):
            current_assets = {"assets": assets_data, "pack_spec": None}
        else:
            raise ValueError("assets_data must be a dict, list, or None")

    current_fields = build_locked_fields(storyboard_data, assets_data=current_assets)
    compare_locked = copy.deepcopy(locked_fields)
    compare_current = copy.deepcopy(current_fields)

    # Only compare pack_spec when assets_data was supplied (or when lock didn't record pack_spec
    # and current assets now add one).
    if current_assets is None and "pack_spec" in compare_locked:
        compare_locked.pop("pack_spec", None)
    elif "pack_spec" in compare_locked and "pack_spec" in compare_current:
        if isinstance(compare_locked["pack_spec"].get("ground"), str):
            compare_locked["pack_spec"]["ground"] = compare_locked["pack_spec"]["ground"].strip().lower()
        if isinstance(compare_current["pack_spec"].get("ground"), str):
            compare_current["pack_spec"]["ground"] = compare_current["pack_spec"]["ground"].strip().lower()

    changed = []
    _diff_values(compare_locked, compare_current, "", changed)

    expected_digest = lock_data.get("contract_digest")
    if not isinstance(expected_digest, str) or not expected_digest.startswith("sha256:"):
        changed.append("contract_digest")
    elif not changed:
        # Check digest integrity when lock and current share the same pack_spec scope.
        digest_target = current_fields
        if current_assets is None and "pack_spec" in locked_fields:
            digest_target = dict(current_fields)
            digest_target["pack_spec"] = copy.deepcopy(locked_fields["pack_spec"])
        if _digest(digest_target) != expected_digest:
            changed.append("contract_digest")

    if changed:
        return {
            "status": "contract_changed",
            "changed": changed,
            "action": "review_and_relock",
        }
    return {
        "status": "locked",
        "contract_digest": expected_digest,
    }


def _load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _validate_with_jsonschema(data, covered_paths):
    if jsonschema is None:
        return []
    schema = _load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    extra = []
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        path = _format_path(list(err.absolute_path))
        if err.validator == "required":
            # Skip required errors whose field path is already reported by a granular check.
            m = re.search(r"'([^']+)' is a required property", err.message)
            missing = m.group(1) if m else None
            target = f"{path}.{missing}" if (path != "$" and missing) else (missing or path)
            if target in covered_paths or path in covered_paths:
                continue
        elif path in covered_paths:
            continue
        if path.startswith(("transitions", "bookend")) and any(
            path.startswith(c) for c in covered_paths if c.startswith(("transitions", "bookend"))
        ):
            continue  # granular S-transition/S-schema checks already reported this subtree
        extra.append({"id": "S-schema", "path": path, "message": err.message})
    return extra


def _check_transitions(data, act_bounds, add_error):
    """Hard S-transition checks; returns [(edge_label, device)] in act-boundary order for advisories."""
    transitions = data["transitions"]
    if not isinstance(transitions, list):
        add_error("S-schema", "transitions", "transitions must be an array of {from, to, device, carrier, span}")
        return []
    allowed = {"from", "to", "device", "carrier", "span", "why"}
    edges = {}
    for idx, item in enumerate(transitions):
        base = f"transitions[{idx}]"
        if not isinstance(item, dict):
            add_error("S-schema", base, f"{base} must be a JSON object")
            continue
        extra_keys = sorted(set(item) - allowed)
        if extra_keys:
            add_error("S-schema", base, f"{base} has unexpected keys {extra_keys}")
        ok = True
        for key in ("from", "to", "device", "carrier"):
            if not _nonempty_str(item.get(key)):
                add_error("S-transition", f"{base}.{key}", f"{base}.{key} must be a nonempty string")
                ok = False
        span = item.get("span")
        span_ok = (
            isinstance(span, list) and len(span) == 2 and all(_is_finite_number(v) for v in span)
            and 0.0 <= float(span[0]) < float(span[1]) <= 1.0
        )
        if not span_ok:
            add_error("S-transition", f"{base}.span", f"{base}.span must be [a, b] with 0 <= a < b <= 1; got {span!r}")
            ok = False
        if "why" in item and not _nonempty_str(item["why"]):
            add_error("S-transition", f"{base}.why", f"{base}.why must be a nonempty string when present")
        if _nonempty_str(item.get("device")) and item["device"].strip() == "cut" and not _nonempty_str(item.get("why")):
            add_error("S-transition", f"{base}.why", f"{base} uses device='cut' and must explain the hard cut in why")
        if not ok:
            continue
        key = (item["from"].strip(), item["to"].strip())
        if key in edges:
            add_error("S-transition", base, f"Duplicate transition {key[0]}->{key[1]}")
            continue
        edges[key] = (idx, item["device"].strip(), (float(span[0]), float(span[1])))

    if act_bounds is None:
        return []
    adjacent = {(act_bounds[i][0], act_bounds[i + 1][0]): act_bounds[i][1] for i in range(len(act_bounds) - 1)}
    for (src, dst), (idx, _, _) in edges.items():
        if (src, dst) not in adjacent:
            add_error(
                "S-transition",
                f"transitions[{idx}]",
                f"Transition {src}->{dst} does not join adjacent acts (expected one of {[f'{a}->{b}' for a, b in adjacent]})",
            )
    ordered = []
    for (src, dst), boundary in adjacent.items():
        label = f"{src}->{dst}"
        if (src, dst) not in edges:
            add_error("S-transition", "transitions", f"Missing transition for act boundary {label} (end={boundary})")
            continue
        idx, device, (a, b) = edges[(src, dst)]
        if not a < boundary < b:
            add_error(
                "S-transition",
                f"transitions[{idx}].span",
                f"Transition {label} span [{a}, {b}] must straddle the boundary {boundary} (a < end < b)",
            )
        ordered.append((label, device))
    return ordered


def check_storyboard(storyboard_path, assets_path=None, lock_path=None):
    """Validate storyboard.json hard checks (incl. optional S-transition) and soft advisories.

    Writes lock_path only when all hard checks pass.
    """
    sb_path = Path(storyboard_path)
    try:
        raw_text = sb_path.read_text(encoding="utf-8-sig")
    except OSError:
        raise
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return {
            "all_passed": False,
            "schema_version": None,
            "profile": None,
            "driver": None,
            "act_ids": [],
            "ground": None,
            "required_assets": [],
            "errors": [{"id": "S-schema", "path": "$", "message": f"Invalid JSON: {exc.msg}"}],
            "advisories": [],
        }

    assets_data = None
    if assets_path is not None:
        assets_data = read_assets_bundle(assets_path)

    errors = []
    advisories = []
    covered_paths = set()

    def add_error(rule_id, path, message):
        errors.append({"id": rule_id, "path": path, "message": message})
        covered_paths.add(path)

    if not isinstance(data, dict):
        add_error("S-schema", "$", "Storyboard root must be a JSON object")
        return {
            "all_passed": False,
            "schema_version": None,
            "profile": None,
            "driver": None,
            "act_ids": [],
            "ground": None,
            "required_assets": [],
            "errors": errors,
            "advisories": [],
        }

    # 1. S-schema: top-level structural checks
    sv = data.get("schema_version")
    if isinstance(sv, bool) or sv != SCHEMA_VERSION:
        add_error("S-schema", "schema_version", f"Unsupported schema_version: {sv!r} (expected {SCHEMA_VERSION})")

    profile = data.get("profile")
    if not _nonempty_str(profile):
        add_error("S-schema", "profile", "profile must be a nonempty string")

    driver = data.get("driver")
    if driver not in ("native-scroll", "static"):
        add_error("S-schema", "driver", f"driver must be 'native-scroll' or 'static'; got {driver!r}")

    stage = data.get("stage")
    if not isinstance(stage, dict):
        add_error("S-schema", "stage", "stage must be a JSON object")
        stage_valid_dict = False
    else:
        stage_valid_dict = True

    acts = data.get("acts")
    if not isinstance(acts, list):
        add_error("S-schema", "acts", "acts must be an array")
        acts_list = []
    else:
        acts_list = acts
        if len(acts_list) < MIN_ACTS or len(acts_list) > MAX_ACTS:
            add_error(
                "S-schema",
                "acts",
                f"acts must contain between {MIN_ACTS} and {MAX_ACTS} items; got {len(acts_list)}",
            )

    if "continuity" in data:
        cont = data["continuity"]
        if not isinstance(cont, list) or not all(_nonempty_str(item) for item in cont):
            add_error("S-schema", "continuity", "continuity must be an array of nonempty strings")

    # 8. S-motion-fallback
    if driver == "native-scroll":
        if not _nonempty_str(data.get("reduced_motion")):
            add_error(
                "S-motion-fallback",
                "reduced_motion",
                "driver='native-scroll' requires a nonempty reduced_motion fallback strategy",
            )
    elif "reduced_motion" in data and not _nonempty_str(data["reduced_motion"]):
        add_error("S-schema", "reduced_motion", "reduced_motion must be a nonempty string")

    # 2. S-stage
    ground_valid = False
    forbidden_flips = DEFAULT_FORBIDDEN_POLARITY_FLIPS
    if stage_valid_dict:
        root_sel = stage.get("root")
        pin_sel = stage.get("pin")
        root_ok = _is_valid_selector(root_sel)
        pin_ok = _is_valid_selector(pin_sel)
        if not root_ok:
            add_error("S-stage", "stage.root", f"Invalid or empty stage.root selector: {root_sel!r}")
        if not pin_ok:
            add_error("S-stage", "stage.pin", f"Invalid or empty stage.pin selector: {pin_sel!r}")
        if root_ok and pin_ok and root_sel.strip() == pin_sel.strip():
            add_error("S-stage", "stage.pin", f"stage.root and stage.pin must be distinct selectors (both {root_sel!r})")

        ground = stage.get("ground")
        if not isinstance(ground, str) or not HEX_COLOR_RE.fullmatch(ground.strip()):
            add_error("S-stage", "stage.ground", f"stage.ground must be #RRGGBB; got {ground!r}")
        else:
            ground_valid = True

        polarity = stage.get("polarity")
        if polarity not in ("dark", "light"):
            add_error("S-stage", "stage.polarity", f"stage.polarity must be 'dark' or 'light'; got {polarity!r}")

        if "forbidden_polarity_flips" in stage:
            if not isinstance(stage["forbidden_polarity_flips"], bool):
                add_error("S-schema", "stage.forbidden_polarity_flips", "forbidden_polarity_flips must be a boolean")
            else:
                forbidden_flips = stage["forbidden_polarity_flips"]

    # Per-act checks: S-schema (type), S-act-id, S-range, S-hero, S-asset-ref
    known_asset_ids = None
    if assets_data is not None:
        known_asset_ids = {
            entry["id"].strip()
            for entry in assets_data["assets"]
            if isinstance(entry, dict) and _nonempty_str(entry.get("id"))
        }

    seen_act_ids = set()
    act_ids = []
    required_assets = []
    seen_required = set()
    prev_end = 0.0
    valid_spans = []
    act_tuples = []

    for idx, act in enumerate(acts_list):
        base = f"acts[{idx}]"
        if not isinstance(act, dict):
            add_error("S-schema", base, f"{base} must be a JSON object")
            continue

        # 3. S-act-id
        act_id = act.get("id")
        if not _nonempty_str(act_id):
            add_error("S-act-id", f"{base}.id", f"{base}.id must be a nonempty string")
            norm_id = ""
        else:
            norm_id = act_id.strip()
            if norm_id in seen_act_ids:
                add_error("S-act-id", f"{base}.id", f"Duplicate act id: {norm_id!r}")
            else:
                seen_act_ids.add(norm_id)
            act_ids.append(norm_id)

        # 4. S-range
        end_val = act.get("end")
        if not _is_finite_number(end_val):
            add_error("S-range", f"{base}.end", f"{base}.end must be a finite number; got {end_val!r}")
        else:
            end_f = float(end_val)
            if end_f <= 0.0 or end_f > 1.0:
                add_error("S-range", f"{base}.end", f"{base}.end must be in (0, 1]; got {end_val!r}")
            elif idx > 0 and end_f <= prev_end:
                add_error("S-range", f"{base}.end", f"{base}.end ({end_f}) must be strictly greater than {prev_end}")
            else:
                valid_spans.append((norm_id or base, end_f - prev_end))
            prev_end = max(prev_end, end_f) if (0.0 < end_f <= 1.0) else prev_end

        if "sample_at" in act:
            sample_at = act["sample_at"]
            if not _is_finite_number(sample_at) or not 0.0 <= float(sample_at) <= 1.0:
                add_error("S-schema", f"{base}.sample_at", f"{base}.sample_at must be a number in [0, 1]; got {sample_at!r}")

        # 5. S-hero
        hero_val = act.get("hero")
        intent_val = act.get("intent")
        enter_val = act.get("enter")
        for field_name, val in (("hero", hero_val), ("intent", intent_val), ("enter", enter_val)):
            if field_name == "enter" and isinstance(val, dict):
                add_error("S-hero", f"{base}.enter", f"{base}.enter must be a semantic action string, not an object")
            elif not _nonempty_str(val):
                add_error("S-hero", f"{base}.{field_name}", f"{base}.{field_name} must be a nonempty string")

        # 6. S-asset-ref
        act_assets = act.get("assets")
        norm_assets = []
        if act_assets is not None:
            if not isinstance(act_assets, list):
                add_error("S-schema", f"{base}.assets", f"{base}.assets must be an array of nonempty strings")
            else:
                for a_idx, ref in enumerate(act_assets):
                    if not _nonempty_str(ref):
                        add_error("S-schema", f"{base}.assets[{a_idx}]", f"{base}.assets[{a_idx}] must be a nonempty string")
                    else:
                        norm_ref = ref.strip()
                        norm_assets.append(norm_ref)
                        if known_asset_ids is not None and norm_ref not in known_asset_ids:
                            add_error(
                                "S-asset-ref",
                                f"{base}.assets",
                                f"Act {norm_id or base!r} references missing asset id {norm_ref!r}",
                            )
                        if norm_ref not in seen_required:
                            seen_required.add(norm_ref)
                            required_assets.append(norm_ref)

        act_tuples.append(
            (
                norm_id or base,
                hero_val.strip() if _nonempty_str(hero_val) else "",
                tuple(norm_assets),
                enter_val.strip() if _nonempty_str(enter_val) else "",
            )
        )

    # Final act must reach 1.0 within END_TOLERANCE.
    if acts_list and isinstance(acts_list[-1], dict):
        last_end = acts_list[-1].get("end")
        if _is_finite_number(last_end) and 0.0 < float(last_end) <= 1.0:
            if abs(float(last_end) - 1.0) >= END_TOLERANCE:
                add_error(
                    "S-range",
                    f"acts[{len(acts_list) - 1}].end",
                    f"Final act end must equal 1.0 (got {last_end})",
                )

    # Director transitions & bookend (optional; legacy storyboards without them are unaffected).
    act_bounds = None
    if acts_list and all(
        isinstance(a, dict) and _nonempty_str(a.get("id")) and _is_finite_number(a.get("end")) for a in acts_list
    ):
        act_bounds = [(a["id"].strip(), float(a["end"])) for a in acts_list]
    transition_devices = _check_transitions(data, act_bounds, add_error) if "transitions" in data else []
    if "bookend" in data:
        bookend = data["bookend"]
        if isinstance(bookend, dict):
            for key in ("opening_anchor", "closing_callback"):
                if not _nonempty_str(bookend.get(key)):
                    add_error("S-schema", f"bookend.{key}", f"bookend.{key} must be a nonempty string")
            extra_keys = sorted(set(bookend) - {"opening_anchor", "closing_callback"})
            if extra_keys:
                add_error("S-schema", "bookend", f"bookend has unexpected keys {extra_keys}")
        elif not _nonempty_str(bookend):
            add_error("S-schema", "bookend", "bookend must be a nonempty string or {opening_anchor, closing_callback}")

    # 7. S-ground-conflict
    if assets_data is not None and isinstance(assets_data.get("pack_spec"), dict):
        pack_ground = assets_data["pack_spec"].get("ground")
        if isinstance(pack_ground, str) and pack_ground.strip() and ground_valid and forbidden_flips:
            stage_ground = stage["ground"].strip()
            if pack_ground.strip().lower() != stage_ground.lower():
                add_error(
                    "S-ground-conflict",
                    "stage.ground",
                    f"pack_spec.ground ({pack_ground.strip()}) conflicts with stage.ground ({stage_ground}) "
                    "while forbidden_polarity_flips is true",
                )

    # Catch any remaining JSON Schema issues (e.g., unexpected extra properties).
    errors.extend(_validate_with_jsonschema(data, covered_paths))

    # 5 soft advisories (never fail check_storyboard).
    for act_label, span in valid_spans:
        if span < SHORT_ACT_THRESHOLD:
            advisories.append(
                {
                    "id": "S-short-act",
                    "path": "acts",
                    "message": f"Act {act_label!r} span {span:.3f} is below {SHORT_ACT_THRESHOLD:.2f}; verify reading time",
                }
            )

    # S-repeat-enter: 3 consecutive acts with identical enter verb.
    enter_streak = 0
    for idx in range(len(act_tuples)):
        cur_enter = act_tuples[idx][3]
        if idx > 0 and cur_enter and cur_enter == act_tuples[idx - 1][3]:
            enter_streak += 1
        else:
            enter_streak = 1 if cur_enter else 0
        if enter_streak == 3:
            ids_slice = [act_tuples[j][0] for j in range(idx - 2, idx + 1)]
            advisories.append(
                {
                    "id": "S-repeat-enter",
                    "path": f"acts[{idx}].enter",
                    "message": f"Acts {ids_slice} repeat enter action {cur_enter!r}",
                }
            )

    # S-repeat-hero: 3 consecutive acts with identical (hero, assets, enter).
    hero_streak = 0
    for idx in range(len(act_tuples)):
        cur_key = act_tuples[idx][1:]
        if idx > 0 and cur_key[0] and cur_key[2] and cur_key == act_tuples[idx - 1][1:]:
            hero_streak += 1
        else:
            hero_streak = 1 if (cur_key[0] and cur_key[2]) else 0
        if hero_streak == 3:
            ids_slice = [act_tuples[j][0] for j in range(idx - 2, idx + 1)]
            advisories.append(
                {
                    "id": "S-repeat-hero",
                    "path": f"acts[{idx}].hero",
                    "message": f"Acts {ids_slice} repeat the same (hero, assets, enter) state",
                }
            )

    # S-repeat-transition: two or more consecutive boundaries reuse the same device.
    device_streak = 0
    for idx, (edge_label, device) in enumerate(transition_devices):
        if idx > 0 and device == transition_devices[idx - 1][1]:
            device_streak += 1
        else:
            device_streak = 1
        if device_streak == 2:
            advisories.append(
                {
                    "id": "S-repeat-transition",
                    "path": "transitions",
                    "message": (
                        f"Boundaries {transition_devices[idx - 1][0]} and {edge_label} repeat device {device!r}; "
                        "vary the hand-off so each boundary reads as a deliberate choice"
                    ),
                }
            )

    if len(acts_list) > ADVISORY_ACT_COUNT:
        advisories.append(
            {
                "id": "S-act-count",
                "path": "acts",
                "message": f"Storyboard has {len(acts_list)} acts (>{ADVISORY_ACT_COUNT}); consider splitting",
            }
        )

    continuity = data.get("continuity")
    has_continuity = isinstance(continuity, list) and any(_nonempty_str(item) for item in continuity)
    if len(acts_list) >= MIN_ACTS and not has_continuity:
        advisories.append(
            {
                "id": "S-no-continuity",
                "path": "continuity",
                "message": "Multi-act storyboard has no continuity anchors (lighting, axis, or material)",
            }
        )

    # S-motion-capability: warn when rotate-split has no separable layers or multi-asset pair.
    if assets_data is not None:
        assets_by_id = {
            entry["id"].strip(): entry
            for entry in assets_data["assets"]
            if isinstance(entry, dict) and _nonempty_str(entry.get("id"))
        }
        for idx, (act_label, _, norm_assets, enter_action) in enumerate(act_tuples):
            if enter_action != "rotate-split":
                continue
            unique_refs = list(dict.fromkeys(norm_assets))
            if not unique_refs:
                continue
            known_refs = [ref for ref in unique_refs if ref in assets_by_id]
            if not known_refs:
                continue
            has_layers = any(
                isinstance(assets_by_id[ref].get("layers"), list) and len(assets_by_id[ref]["layers"]) > 0
                for ref in known_refs
            )
            is_multi_asset = len(unique_refs) >= 2
            if not has_layers and not is_multi_asset:
                advisories.append(
                    {
                        "id": "S-motion-capability",
                        "path": f"acts[{idx}].enter",
                        "message": (
                            f"Act {act_label!r} uses enter='rotate-split' with non-separable asset(s) {unique_refs} "
                            "(no layers and single flat asset); add independent layers/assets, use a 3D model, "
                            "or downgrade enter to a match-cut"
                        ),
                    }
                )

    all_passed = not errors
    result = {
        "all_passed": all_passed,
        "schema_version": sv,
        "profile": profile.strip() if _nonempty_str(profile) else None,
        "driver": driver if driver in ("native-scroll", "static") else None,
        "act_ids": act_ids,
        "ground": stage["ground"].strip() if ground_valid else None,
        "required_assets": required_assets,
        "errors": errors,
        "advisories": advisories,
    }

    if all_passed and lock_path is not None:
        lock_payload = build_lock(data, assets_data=assets_data)
        target = Path(lock_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(lock_payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        result["lock"] = {
            "status": "written",
            "path": str(target.resolve()),
            "contract_digest": lock_payload["contract_digest"],
        }

    return result


def run(args):
    """CLI handler for `prism.py storyboard ...`."""
    if args.storyboard_action == "check":
        return check_storyboard(args.path, assets_path=args.assets, lock_path=args.lock)
    raise ValueError(f"Unknown storyboard action: {args.storyboard_action!r}")
