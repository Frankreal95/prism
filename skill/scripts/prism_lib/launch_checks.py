"""Pure decision rules consuming StageSnapshot / ProbeResult for Prism v5.0 Milestone C."""
import math
import re
import statistics

from .storyboard import DEFAULT_FORBIDDEN_POLARITY_FLIPS

try:
    from prism_lib.asset_pack import check_rendered_seam as _check_rendered_seam
    from prism_lib.stage_probe import compute_transition_windows as _transition_windows
except ImportError:
    from .asset_pack import check_rendered_seam as _check_rendered_seam
    from .stage_probe import compute_transition_windows as _transition_windows

AMBIENT_MAX_P95_DL = 0.10
AMBIENT_MAX_P95_DAB = 0.025
AMBIENT_MIN_AREA_RATIO = 0.15

POLARITY_DARK_MAX_L = 0.35
POLARITY_LIGHT_MIN_L = 0.75
POLARITY_MIN_DELTA_L = 0.40

HARD_CUT_VISIBILITY = 0.05

STICKY_TOP_TOL_PX = 4.0
OCCLUSION_MIN_OVERLAP = 0.25

LAUNCH_RULES = {
    "D-stage-unsettled": (
        "stage_unsettled",
        "major",
        "motion-discipline",
        "A scroll stage state failed to settle within 1.5s, leaving probe evidence incomplete.",
        "Ensure scroll-stage.js snaps to target when |q - p| < 0.0001 and avoid layout thrashing during scroll.",
    ),
    "D-stage-polarity": (
        "stage_polarity",
        "major",
        "visual-continuity",
        "Adjacent acts within one local stage flip between dark and light backgrounds while forbidden_polarity_flips is true.",
        "Keep stage backgrounds within one polarity band or set forbidden_polarity_flips=false if intentional.",
    ),
    "D-read-stability": (
        "read_stability",
        "major",
        "reading-continuity",
        "Within 120 px after a navigation jump, readable content becomes hidden or falls below 0.5 effective opacity.",
        "Move the jump earlier into a stable hold or keep reading and specifications in normal document flow.",
    ),
    "D-sticky-travel": (
        "sticky_travel",
        "major",
        "layout-integrity",
        "The sticky stage pin drifts off top:0 during scroll or has no positive travel distance.",
        "Remove overflow:hidden/auto/scroll from sticky ancestors or give the story root positive scroll travel.",
    ),
    "D-subject-occlusion": (
        "subject_occlusion",
        "minor",
        "composition",
        "Required text leaves the declared safe_rect and overlaps >=25% of the declared subject_box.",
        "Reposition text back into safe_rect or adjust the image object-position/layout for this viewport.",
    ),
    "D-inactive-hit": (
        "inactive_hit",
        "minor",
        "interaction-safety",
        "An inactive act retains focusable or partially overlapping controls without full inert isolation.",
        "Add pointer-events:none, inert, and aria-hidden='true' to inactive acts when switching active state.",
    ),
    "D-hard-cut": (
        "hard_cut",
        "major",
        "visual-continuity",
        "Adjacent acts swap visibility instantly at the boundary (opacity = active ? 1 : 0) with no overlapping hand-off frame or persistent carrier.",
        "Drive acts with actTimeline(): mark both acts data-transitioning inside the span, crossfade/carry a shared anchor, keep inert on the non-owner; or declare device='cut' with a why.",
    ),
}


def _make_launch_finding(rule_id, measured, severity=None, **extra):
    _, default_sev, mechanism, why, fix = LAUNCH_RULES[rule_id]
    finding = {
        "id": rule_id,
        "tier": "diagnostic",
        "severity": severity or default_sev,
        "mechanism": mechanism,
        "measured": measured,
        "why_it_hurts_scenario": why,
        "causal_fix": fix,
        "waivable": True,
        "confidence": "measured",
    }
    finding.update(extra)
    return finding


def _expected_acts_map(storyboard):
    """Map asset_id -> ordered list of expected act ids from storyboard."""
    mapping = {}
    if not isinstance(storyboard, dict):
        return mapping
    for act in storyboard.get("acts") or []:
        if not isinstance(act, dict) or not act.get("id"):
            continue
        act_id = str(act["id"])
        for ref in act.get("assets") or []:
            if isinstance(ref, str) and ref.strip():
                mapping.setdefault(ref.strip(), [])
                if act_id not in mapping[ref.strip()]:
                    mapping[ref.strip()].append(act_id)
    return mapping


def _check_asset_provenance(asset, caption_texts):
    """Validate credit/license/caption requirements; returns list of reason codes."""
    reasons = []
    combined_text = " ".join(t for t in caption_texts if t)
    if asset.get("role") == "evidence":
        if not str(asset.get("license") or "").strip():
            reasons.append("missing_credit")
        credit = " ".join(str(asset.get("credit") or "").split())
        if not credit or credit not in " ".join(combined_text.split()):
            if "missing_credit" not in reasons:
                reasons.append("missing_credit")
    if asset.get("kind") == "generated":
        caption = " ".join(str(asset.get("caption") or "").split())
        if asset.get("role") == "stage":
            trace = " ".join(
                " ".join(str(v).split())
                for v in (caption, asset.get("notes", ""), asset.get("credit", ""), combined_text)
                if isinstance(v, str) and v.strip()
            )
            if not re.search(r"示意|\billustration\b", trace, re.I):
                reasons.append("missing_caption")
        else:
            if not re.search(r"示意|\billustration\b", caption, re.I) or caption not in " ".join(combined_text.split()):
                reasons.append("missing_caption")
    return reasons


def merge_asset_checks(document, stage):
    """An initial miss can be resolved by a later mount, never by ignoring document failures."""
    mounted = {s["id"] for s in stage["states"] if s["mounted"]}
    issues = [i for i in document["issues"]
              if not (i["issue"] == "asset_not_found" and i["id"] in mounted)]
    issues.extend(stage["issues"])
    return {"passed": not issues, "checked": document["checked"], "issues": issues,
            "overlays": document["overlays"] + stage["overlays"],
            "states": document["states"] + stage["states"],
            "scopes": [{"scope": "document", "images": len(document["states"])},
                       {"scope": "stage", "checked": stage["checked"]}]}


def check_assets_multistate(probe_result, assets, storyboard=None, scan_complete=None):
    """Evaluate B-assets across all sampled states, separating registered/mounted/decoded/exposed."""
    if scan_complete is None:
        scan_complete = probe_result.scan_status == "complete"
    expected_map = _expected_acts_map(storyboard)
    snapshots = probe_result.snapshots
    issues = []
    states = []
    viewport = list(snapshots[0].viewport) if snapshots else None

    for asset in assets or []:
        aid = asset["id"]
        expected_acts = expected_map.get(aid, [])
        mounted = False
        outside_stage = False
        decoded = False
        load_failed = False
        exposed_anywhere = False
        is_canvas = False
        exposed_acts = set()
        visible_samples = []
        caption_texts = []
        dom_acts = set()

        for snap in snapshots:
            for item in snap.assets:
                if item["id"] != aid:
                    continue
                if item.get("in_stage") is False:
                    outside_stage = True
                    continue
                if item.get("mounted"):
                    mounted = True
                if item.get("is_canvas"):
                    is_canvas = True
                if item.get("decoded"):
                    decoded = True
                if item.get("load_failed"):
                    load_failed = True
                for da in item.get("acts") or []:
                    dom_acts.add(da)
                if item.get("caption_text"):
                    caption_texts.append(item["caption_text"])
                if item.get("visible"):
                    exposed_anywhere = True
                    visible_samples.append(snap.requested_progress)
                    # Attribute exposure to owning act if active, or active acts containing it
                    item_acts = item.get("acts") or []
                    if item_acts:
                        for ia in item_acts:
                            if not snap.active_acts or ia in snap.active_acts:
                                exposed_acts.add(ia)
                    else:
                        for aa in snap.active_acts:
                            exposed_acts.add(aa)

        if not mounted and not expected_acts and outside_stage:
            continue  # Other document assets are outside the sampled timeline.
        asset_reasons = []
        if not mounted:
            asset_reasons.append("asset_not_found" if scan_complete else "exposure_unverified")
        elif load_failed:
            asset_reasons.append("asset_load_failed")
        elif is_canvas and not exposed_anywhere:
            asset_reasons.append("exposure_unverified")
        elif not decoded:
            asset_reasons.append("asset_load_failed" if scan_complete else "exposure_unverified")
        elif not exposed_anywhere:
            asset_reasons.append("asset_never_exposed" if scan_complete else "exposure_unverified")
        elif expected_acts:
            missing_acts = [ea for ea in expected_acts if ea not in exposed_acts]
            if missing_acts:
                if scan_complete:
                    asset_reasons.append("asset_wrong_act")
                else:
                    asset_reasons.append("exposure_unverified")

        if mounted and not load_failed:
            asset_reasons.extend(_check_asset_provenance(asset, caption_texts))

        for reason in dict.fromkeys(asset_reasons):
            entry = {
                "id": aid,
                "issue": reason,
                "expected_acts": expected_acts,
                "exposed_acts": sorted(exposed_acts),
            }
            if viewport:
                entry["viewport"] = f"{viewport[0]}x{viewport[1]}"
            issues.append(entry)

        status = "pass" if not asset_reasons else "fail"
        states.append({
            "id": aid,
            "scope": "stage",
            "registered": True,
            "mounted": mounted,
            "decoded": decoded,
            "load_failed": load_failed,
            "exposed": exposed_anywhere,
            "expected_acts": expected_acts,
            "exposed_acts": sorted(exposed_acts),
            "dom_acts": sorted(dom_acts),
            "visible_samples": sorted(set(visible_samples)),
            "viewport": f"{viewport[0]}x{viewport[1]}" if viewport else None,
            "annotation_verified": not any(r in ("missing_credit", "missing_caption") for r in asset_reasons),
            "status": status,
        })

    return {
        "passed": not issues,
        "scope": "stage",
        "checked": len(states),
        "issues": [dict(i, scope="stage") for i in issues],
        "overlays": [],
        "states": states,
    }


def check_hidden_at_rest_multistate(probe_result, storyboard=None):
    """State-aware B-hidden-at-rest: act-owned elements checked when their act is active & settled;
    first act must be visible at p=0; unreachable acts are never exempted."""
    snapshots = probe_result.snapshots
    if not snapshots:
        return {"passed": True, "issues": []}

    issues = []
    act_order = [a["id"] for a in (storyboard or {}).get("acts") or [] if isinstance(a, dict) and a.get("id")]
    first_act = act_order[0] if act_order else None
    reached = set(probe_result.reached_acts)

    # 1. Check initial snapshot: non-act elements & first act required text must be visible.
    first_snap = snapshots[0]
    for tb in first_snap.text_boxes:
        if tb.get("is_decorative") or not tb.get("is_required"):
            continue
        if tb.get("intentionally_hidden") and not tb.get("in_act"):
            continue
        if not tb.get("in_act"):
            if tb.get("on_screen") and tb.get("computed_opacity", 1.0) < 0.85:
                issues.append(f"{tb['selector']} (opacity={tb['computed_opacity']})")
        elif first_act and tb.get("act") == first_act:
            if tb.get("computed_opacity", 1.0) < 0.85:
                issues.append(f"{tb['selector']} in act '{first_act}' hidden at initial load (opacity={tb['computed_opacity']})")
        elif not first_act and first_snap.active_acts and tb.get("act") == first_snap.active_acts[0]:
            if tb.get("computed_opacity", 1.0) < 0.85:
                issues.append(f"{tb['selector']} in active act '{tb['act']}' hidden at initial load (opacity={tb['computed_opacity']})")

    # 2. For every settled snapshot, required text belonging to an active act must have opacity >= 0.85.
    seen_active_issues = set()
    for snap in snapshots:
        # Boundary hand-off frames are intentionally mid-fade; D-hard-cut owns them.
        if not snap.settled or snap.transition_edge:
            continue
        active_set = set(snap.active_acts)
        for tb in snap.text_boxes:
            if not tb.get("in_act") or tb.get("is_decorative") or not tb.get("is_required"):
                continue
            if tb.get("act") not in active_set:
                continue
            if tb.get("computed_opacity", 1.0) < 0.85:
                key = (tb["act"], tb["selector"])
                if key not in seen_active_issues:
                    seen_active_issues.add(key)
                    issues.append(
                        f"{tb['selector']} in active act '{tb['act']}' (p={snap.requested_progress}) opacity={tb['computed_opacity']}"
                    )

    # 3. Unreachable acts MUST NOT be exempted just because they stayed inactive.
    if probe_result.mode == "storyboard" and act_order:
        for aid in act_order:
            if aid not in reached:
                issues.append(f"unreachable act '{aid}' never became active during scan")

    return {"passed": not issues, "issues": list(dict.fromkeys(issues))}


def classify_ambient_lights(probe_result):
    """Classify data-prism-light candidates via structural + A/B OKLab delta verification.

    Returns dict with:
      - classifications: list of per-candidate verdicts
      - all_gradients_ambient: bool (True only if every gradient on page passed ambient gate)
      - info_findings: list of studio_ambient info records
      - blocked_findings: list of D-gradient-chrome findings for failed/spoofed ambient markers
    """
    probes = probe_result.ambient_probes
    if not probes:
        return {
            "classifications": [],
            "all_gradients_ambient": False,
            "info_findings": [],
            "blocked_findings": [],
        }

    classifications = []
    passing_selectors = set()
    failed_selectors = []

    for p in probes:
        ab = p.get("ab") or {}
        reasons = []
        if p.get("light_type") not in ("ambient", "rim"):
            reasons.append("invalid_light_type")
        if not p.get("in_stage"):
            reasons.append("outside_stage")
        if not p.get("has_radial_gradient"):
            reasons.append("not_radial_gradient")
        if p.get("has_repeating"):
            reasons.append("repeating_gradient")
        if p.get("area_ratio", 0.0) < AMBIENT_MIN_AREA_RATIO:
            reasons.append("area_too_small")
        if p.get("has_text_or_interactive"):
            reasons.append("contains_text_or_interactive")
        if p.get("pointer_events") != "none":
            reasons.append("intercepts_pointer_events")
        if p.get("layout_changed"):
            reasons.append("layout_changed")
        zero_delta = False
        if ab.get("inconclusive"):
            reasons.append(ab.get("reason") or "ab_inconclusive")
        elif ab.get("p95_delta_l") == 0.0 and ab.get("p95_delta_ab") == 0.0:
            # Toggling the layer changed nothing measurable: occluded/invisible light cannot certify ambient.
            zero_delta = True
            reasons.append("ab_zero_delta")
        else:
            if ab.get("p95_delta_l", 1.0) > AMBIENT_MAX_P95_DL:
                reasons.append(f"p95_delta_l={ab['p95_delta_l']:.4f}>{AMBIENT_MAX_P95_DL}")
            if ab.get("p95_delta_ab", 1.0) > AMBIENT_MAX_P95_DAB:
                reasons.append(f"p95_delta_ab={ab['p95_delta_ab']:.4f}>{AMBIENT_MAX_P95_DAB}")

        is_ambient = not reasons
        if is_ambient:
            passing_selectors.add(p["selector"])
        else:
            failed_selectors.append((p, reasons))

        classifications.append({
            "selector": p["selector"],
            "light_type": p.get("light_type"),
            "classification": (
                "studio_ambient" if is_ambient else ("inconclusive" if zero_delta else "decorative_gradient")
            ),
            "severity": "info" if is_ambient else "minor",
            "reasons": reasons,
            "p95_delta_l": ab.get("p95_delta_l"),
            "p95_delta_ab": ab.get("p95_delta_ab"),
        })

    # Combined multi-layer ambient check
    combo = probe_result.combined_ambient_probe
    combo_exceeded = False
    if combo and not combo.get("inconclusive") and len(passing_selectors) >= 2:
        if (combo.get("p95_delta_l", 0.0) > AMBIENT_MAX_P95_DL
                or combo.get("p95_delta_ab", 0.0) > AMBIENT_MAX_P95_DAB):
            combo_exceeded = True
            passing_selectors.clear()
            for item in classifications:
                if item["classification"] == "studio_ambient":
                    item["classification"] = "decorative_gradient"
                    item["severity"] = "minor"
                    item["reasons"].append("combined_ambient_exceeded")

    info_findings = []
    blocked_findings = []
    for item in classifications:
        if item["classification"] == "studio_ambient":
            info_findings.append({
                "id": "D-gradient-chrome",
                "classification": "studio_ambient",
                "severity": "info",
                "reason": "Low-chroma radial illumination",
                "selector": item["selector"],
                "measured": f"p95_dL={item['p95_delta_l']}, p95_dab={item['p95_delta_ab']}",
                "waivable": True,
                "confidence": "measured",
            })
        else:
            blocked_findings.append({
                "id": "D-gradient-chrome",
                "tier": "diagnostic",
                "severity": "minor",
                "mechanism": "committed-direction",
                "selector": item["selector"],
                "classification": item["classification"],
                "measured": (
                    f"Ambient marker inconclusive on {item['selector']}: A/B toggle produced p95_dL=0 and p95_dab=0 "
                    "(light has no measurable visual effect; it may be occluded, transparent or off-stage)"
                    if item["classification"] == "inconclusive"
                    else f"Ambient marker rejected on {item['selector']}: {', '.join(item['reasons'])}"
                ),
                "why_it_hurts_scenario": "High-chroma or improperly structured gradients cannot bypass D-gradient-chrome with data-prism-light.",
                "causal_fix": "Reduce chroma/opacity to subtle studio radial illumination or use a flat stage ground.",
                "waivable": True,
                "confidence": "measured",
            })

    if combo_exceeded and not blocked_findings:
        blocked_findings.append({
            "id": "D-gradient-chrome",
            "tier": "diagnostic",
            "severity": "minor",
            "mechanism": "committed-direction",
            "measured": f"Combined ambient layers exceed budget: p95_dL={combo.get('p95_delta_l')}, p95_dab={combo.get('p95_delta_ab')}",
            "why_it_hurts_scenario": "Stacking multiple ambient layers creates excessive glow.",
            "causal_fix": "Reduce intensity of overlapping radial ambient lights.",
            "waivable": True,
            "confidence": "measured",
        })

    # Determine whether EVERY gradient element across snapshots was classified as valid studio_ambient
    all_grad_selectors = set()
    for snap in probe_result.snapshots:
        for ge in snap.gradient_elements:
            all_grad_selectors.add(ge["selector"])
    all_gradients_ambient = bool(passing_selectors) and not blocked_findings and all_grad_selectors.issubset(passing_selectors)

    return {
        "classifications": classifications,
        "all_gradients_ambient": all_gradients_ambient,
        "info_findings": info_findings,
        "blocked_findings": blocked_findings,
    }


def check_stage_polarity(probe_result, storyboard):
    """Compare adjacent acts inside the declared stage, excluding normal-flow chapters."""
    if not isinstance(storyboard, dict):
        return []
    stage = storyboard.get("stage") or {}
    if not stage.get("forbidden_polarity_flips", DEFAULT_FORBIDDEN_POLARITY_FLIPS):
        return []

    act_order = [a["id"] for a in storyboard.get("acts") or [] if isinstance(a, dict) and a.get("id")]
    if len(act_order) < 2:
        return []

    # Median background OKLab L per act across settled snapshots
    act_ls = {}
    for snap in probe_result.snapshots:
        if not snap.settled or not snap.background_samples or snap.transition_edge:
            continue
        if snap.sticky_info.get("has_stage") is False:
            continue
        x0, y0, x1, y1 = snap.sticky_info.get("pin_rect", (0, 0, *snap.viewport))
        ls = [s["oklab"][0] for s in snap.background_samples if not s.get("covered")
              and x0 <= s.get("x", 0) < x1 and y0 <= s.get("y", 0) < y1]
        if len(ls) < 3:
            continue
        med_l = statistics.median(ls)
        for aid in snap.active_acts:
            act_ls.setdefault(aid, []).append(med_l)

    findings = []
    for i in range(len(act_order) - 1):
        a_id, b_id = act_order[i], act_order[i + 1]
        if a_id not in act_ls or b_id not in act_ls:
            continue
        la = statistics.median(act_ls[a_id])
        lb = statistics.median(act_ls[b_id])
        delta = abs(la - lb)
        dark_to_light = (la <= POLARITY_DARK_MAX_L and lb >= POLARITY_LIGHT_MIN_L)
        light_to_dark = (lb <= POLARITY_DARK_MAX_L and la >= POLARITY_LIGHT_MIN_L)
        if (dark_to_light or light_to_dark) and delta >= POLARITY_MIN_DELTA_L:
            findings.append(
                _make_launch_finding(
                    "D-stage-polarity",
                    f"{a_id} (L={la:.3f}) -> {b_id} (L={lb:.3f}), delta_L={delta:.3f}",
                    acts=[a_id, b_id],
                    delta_l=round(delta, 4),
                    abrupt_cut=True,
                )
            )
    return findings


def check_read_stability(probe_result):
    """Report a loss of previously readable content, never an unmeasured jump."""
    findings = []
    for sample in probe_result.read_probes:
        if sample["status"] != "measured":
            continue
        before, after = sample["opacity_before"], sample["opacity_after"]
        if after < 0.5 <= before:
            findings.append(_make_launch_finding(
                "D-read-stability",
                f"{sample['label']} -> {sample['target']} ({sample['element']}), "
                f"+{sample['scroll_delta']}px: effective opacity {before:.3f} -> {after:.3f}",
                **sample,
            ))
    return findings


def check_sticky_travel(probe_result):
    """Detect broken sticky stage pins using runtime top drift at p=0.20/0.50/0.80 and travel distance."""
    probes = probe_result.sticky_probes
    if not probes:
        return []
    first = probes[0]
    if not first.get("has_stage"):
        return []
    travel = float(first.get("travel") or 0)
    expected_top = float(first.get("expected_top") or 0.0)
    suspects = first.get("suspect_ancestors") or []
    suspect = suspects[0] if suspects else None

    if travel <= 1.0:
        return [
            _make_launch_finding(
                "D-sticky-travel",
                f"selector={first.get('pin_selector')}, travel={travel:.0f}px (no positive scroll travel)",
                selector=first.get("pin_selector"),
                expected_top=expected_top,
                observed_top=[p.get("observed_top") for p in probes],
                suspect_ancestor=suspect["selector"] if suspect else None,
                computed_overflow_y=suspect["overflow_y"] if suspect else None,
            )
        ]

    # Even short local stages must reach their requested offsets and hold the pin.
    missed = [p["target_y"] for p in probes if "target_y" in p
              and abs(p["scroll_y"] - p["target_y"]) > STICKY_TOP_TOL_PX]
    deviations = [
        p for p in probes
        if p.get("observed_top") is not None and abs(float(p["observed_top"]) - expected_top) > STICKY_TOP_TOL_PX
    ]
    if missed or len(deviations) >= 2:
        obs = [p.get("observed_top") for p in probes]
        extra = {
            "selector": first.get("pin_selector"),
            "expected_top": expected_top,
            "observed_top": obs,
            "missed_scroll_targets": missed,
        }
        if suspect:
            extra["suspect_ancestor"] = suspect["selector"]
            extra["computed_overflow_y"] = suspect["overflow_y"]
        return [
            _make_launch_finding(
                "D-sticky-travel",
                f"selector={first.get('pin_selector')}, expected_top={expected_top:g}, observed_top={obs}, missed={missed}",
                **extra,
            )
        ]
    return []


def _parse_object_position(pos_str, box_w, box_h, render_w, render_h):
    parts = (pos_str or "50% 50%").split()
    if len(parts) == 1:
        parts.append("50%")

    def _coord(tok, free):
        t = tok.strip().lower()
        if t in ("left", "top"):
            return 0.0
        if t in ("right", "bottom"):
            return free
        if t == "center":
            return free * 0.5
        if t.endswith("%"):
            try:
                return free * (float(t[:-1]) / 100.0)
            except ValueError:
                return free * 0.5
        if t.endswith("px"):
            try:
                return float(t[:-2])
            except ValueError:
                return free * 0.5
        return free * 0.5

    return _coord(parts[0], box_w - render_w), _coord(parts[1], box_h - render_h)


def project_image_norm_rect(asset_obs, norm_rect):
    """Project normalized [x0,y0,x1,y1] from natural image space to viewport CSS rect."""
    box = asset_obs.get("box")
    nat_w = float(asset_obs.get("natural_width") or 0)
    nat_h = float(asset_obs.get("natural_height") or 0)
    if not box or len(box) != 4:
        return None
    bx0, by0, bx1, by1 = (float(v) for v in box)
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 0 or bh <= 0:
        return None
    fit = (asset_obs.get("object_fit") or "fill").strip().lower()
    if fit == "fill" or nat_w <= 0 or nat_h <= 0:
        rx0, ry0, rw, rh = bx0, by0, bw, bh
    else:
        scale_x = bw / nat_w
        scale_y = bh / nat_h
        if fit == "contain":
            scale = min(scale_x, scale_y)
        elif fit == "cover":
            scale = max(scale_x, scale_y)
        elif fit == "none":
            scale = 1.0
        elif fit == "scale-down":
            scale = min(1.0, min(scale_x, scale_y))
        else:
            scale = min(scale_x, scale_y)
        rw, rh = nat_w * scale, nat_h * scale
        ox, oy = _parse_object_position(asset_obs.get("object_position"), bw, bh, rw, rh)
        rx0, ry0 = bx0 + ox, by0 + oy

    nx0, ny0, nx1, ny1 = (float(v) for v in norm_rect)
    px0 = max(bx0, rx0 + nx0 * rw)
    py0 = max(by0, ry0 + ny0 * rh)
    px1 = min(bx1, rx0 + nx1 * rw)
    py1 = min(by1, ry0 + ny1 * rh)
    if px1 <= px0 or py1 <= py0:
        return None
    return [px0, py0, px1, py1]


def _rect_overlap_area(a, b):
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    return (ix1 - ix0) * (iy1 - iy0) if (ix1 > ix0 and iy1 > iy0) else 0.0


def _rect_area(r):
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def check_subject_occlusion(probe_result, assets):
    """Flag required text that leaves safe_rect and overlaps >=25% of subject_box (minor)."""
    by_id = {a["id"]: a for a in (assets or []) if "safe_rect" in a and "subject_box" in a}
    if not by_id:
        return []
    findings = []
    seen = set()
    for snap in probe_result.snapshots:
        if not snap.settled:
            continue
        active_set = set(snap.active_acts)
        for obs in snap.assets:
            aid = obs["id"]
            if aid not in by_id or not obs.get("visible"):
                continue
            spec = by_id[aid]
            safe_px = project_image_norm_rect(obs, spec["safe_rect"])
            subj_px = project_image_norm_rect(obs, spec["subject_box"])
            if not safe_px or not subj_px:
                continue
            asset_acts = set(obs.get("acts") or [])
            for tb in snap.text_boxes:
                if not tb.get("is_required") or tb.get("is_decorative") or tb.get("computed_opacity", 0) < 0.5:
                    continue
                if tb.get("in_act") and tb.get("act") not in active_set:
                    continue
                if asset_acts and tb.get("in_act") and tb.get("act") not in asset_acts:
                    continue
                t_rect = tb.get("rect")
                t_area = _rect_area(t_rect) if t_rect else 0.0
                if t_area <= 0:
                    continue
                safe_overlap = _rect_overlap_area(t_rect, safe_px) / t_area
                subj_overlap = _rect_overlap_area(t_rect, subj_px) / t_area
                # Text left safe_rect (less than 75% inside safe_rect) AND >=25% falls into subject_box
                if safe_overlap < 0.75 and subj_overlap >= OCCLUSION_MIN_OVERLAP:
                    key = (aid, tb["selector"])
                    if key in seen:
                        continue
                    seen.add(key)
                    findings.append(
                        _make_launch_finding(
                            "D-subject-occlusion",
                            f"{tb['selector']} overlaps {subj_overlap:.0%} of {aid} subject_box (safe_overlap={safe_overlap:.0%})",
                            asset_id=aid,
                            selector=tb["selector"],
                            text_rect=t_rect,
                            subject_rect=[round(v, 1) for v in subj_px],
                            safe_rect=[round(v, 1) for v in safe_px],
                        )
                    )
    return findings


def check_inactive_hit(probe_result):
    """Classify inactive-act click interception (hard B-liveness vs minor D-inactive-hit)."""
    hard_blockers = []
    minor_risks = []
    seen_hard = set()
    seen_minor = set()

    for snap in probe_result.snapshots:
        if not snap.settled:
            continue
        for t in snap.hit_targets:
            key = (t.get("act"), t.get("selector"))
            if t.get("is_active"):
                checked = int(t.get("points_checked") or 0)
                blocked = int(t.get("blocked_by_inactive") or 0)
                actionable = t.get("actionable")
                if checked > 0 and (blocked >= 3 or actionable is False):
                    if key not in seen_hard:
                        seen_hard.add(key)
                        hard_blockers.append({
                            "issue": "inactive_act_intercepts",
                            "selector": t["selector"],
                            "act": t.get("act"),
                            "blocked_points": f"{blocked}/{checked}",
                            "blocker_acts": t.get("blocker_acts", []),
                            "progress": snap.requested_progress,
                        })
                elif blocked > 0:
                    if key not in seen_minor:
                        seen_minor.add(key)
                        minor_risks.append(
                            _make_launch_finding(
                                "D-inactive-hit",
                                f"{t['selector']} in act '{t.get('act')}' has {blocked}/{checked} points occluded by inactive act {t.get('blocker_acts')}",
                                selector=t["selector"],
                                act=t.get("act"),
                            )
                        )
            elif t.get("focus_in_inactive"):
                if key not in seen_minor:
                    seen_minor.add(key)
                    minor_risks.append(
                        _make_launch_finding(
                            "D-inactive-hit",
                            f"inactive act '{t.get('act')}' keeps focusable control {t['selector']} without inert",
                            selector=t["selector"],
                            act=t.get("act"),
                        )
                    )
    return hard_blockers, minor_risks


def check_rendered_seams_from_snapshots(probe_result, assets, ground_hex):
    """Run asset_pack.check_rendered_seam on settled snapshots with saved screenshots."""
    if not ground_hex:
        return []
    stage_ids = {a["id"] for a in (assets or []) if a.get("role") == "stage"}
    if not stage_ids:
        return []
    findings = []
    seen = set()
    for snap in probe_result.snapshots:
        if not snap.settled or not snap.screenshot_path:
            continue
        boxes = [
            {"id": obs["id"], "box": obs["box"], "blend_with_ground": True}
            for obs in snap.assets
            if obs["id"] in stage_ids and obs.get("visible") and obs.get("box")
        ]
        if not boxes:
            continue
        res = _check_rendered_seam(snap.screenshot_path, boxes, ground_hex, scale=1.0)
        for f in res.get("findings") or []:
            key = (f.get("asset_id"), f.get("measured"))
            if key not in seen:
                seen.add(key)
                findings.append(f)
    return findings


def _act_opacity_map(snap):
    rows = snap.act_opacities or snap.act_states
    return {str(r.get("id")): float(r.get("opacity") or 0.0) for r in rows}


def _visible_carriers(snap):
    vw, vh = getattr(snap, "viewport", None) or (1440, 900)
    viewport = (0, 0, vw, vh)
    return {
        c["carrier"] for c in snap.carrier_boxes
        if c.get("carrier") and (c.get("opacity") or 0) > HARD_CUT_VISIBILITY
        and len(c.get("rect") or ()) == 4 and _rect_overlap_area(c["rect"], viewport) > 0
    }


def check_hard_cut(probe_result, storyboard):
    """Flag boundaries where visible acts swap with no overlapping frame (D-hard-cut, major).

    A boundary passes if both acts exceed 0.05 opacity in the same frame, a named carrier
    stays visible on screen throughout the window, or the storyboard declares device='cut'.
    Too few samples -> no finding (unverified).
    """
    if not isinstance(storyboard, dict) or probe_result.mode != "storyboard":
        return []
    findings = []
    threshold = HARD_CUT_VISIBILITY
    for window in _transition_windows(storyboard):
        if window["device"] == "cut":
            continue
        lo, hi = window["span"]
        frames = sorted(
            (s for s in probe_result.snapshots if lo - 1e-4 <= s.requested_progress <= hi + 1e-4),
            key=lambda s: s.requested_progress,
        )
        src, dst = window["from"], window["to"]
        states = []
        for snap in frames:
            ops = _act_opacity_map(snap)
            if src not in ops or dst not in ops:
                continue
            states.append((snap, ops[src], ops[dst]))
        if len(states) < 2:
            continue
        if any(a > threshold and b > threshold for _, a, b in states):
            continue
        src_only = [i for i, (_, a, b) in enumerate(states) if a > threshold and b <= threshold]
        dst_only = [i for i, (_, a, b) in enumerate(states) if b > threshold and a <= threshold]
        if not src_only or not dst_only or min(src_only) > max(dst_only):
            continue
        if set.intersection(*(_visible_carriers(snap) for snap in frames)):
            continue
        last_src = states[max(i for i in src_only if i < max(dst_only))][0].requested_progress
        first_dst = states[min(i for i in dst_only if i > min(src_only))][0].requested_progress
        evidence = [
            {"progress": snap.requested_progress, src: round(a, 3), dst: round(b, 3)} for snap, a, b in states
        ]
        findings.append(
            _make_launch_finding(
                "D-hard-cut",
                (
                    f"{window['edge']}: visible act swaps between p={last_src} and p={first_dst} "
                    f"with no overlapping frame across {len(states)} samples in span {window['span']}"
                ),
                boundary=window["edge"],
                acts=[src, dst],
                span=window["span"],
                declared_device=window["device"],
                samples=evidence,
            )
        )
    return findings


def evaluate_stage_probe(probe_result, storyboard=None, assets=None, pack_ground=None):
    """Run all Milestone C checks on a ProbeResult and return structured results."""
    findings = []
    info_findings = []

    # Unsettled stages -> D-stage-unsettled (major)
    for item in probe_result.unsettled:
        findings.append(
            _make_launch_finding(
                "D-stage-unsettled",
                f"act={item.get('act')} target={item['target_progress']} actual={item['actual_progress']} reason={item.get('reason')}",
                act=item.get("act"),
                target_progress=item["target_progress"],
                actual_progress=item["actual_progress"],
                settled=False,
            )
        )

    assets_check = check_assets_multistate(probe_result, assets, storyboard=storyboard) if assets is not None else None
    hidden_check = check_hidden_at_rest_multistate(probe_result, storyboard=storyboard) if probe_result.mode == "storyboard" else None

    ambient = classify_ambient_lights(probe_result)
    info_findings.extend(ambient["info_findings"])
    findings.extend(ambient["blocked_findings"])

    findings.extend(check_stage_polarity(probe_result, storyboard))
    findings.extend(check_hard_cut(probe_result, storyboard))
    findings.extend(check_sticky_travel(probe_result))
    findings.extend(check_read_stability(probe_result))
    findings.extend(check_subject_occlusion(probe_result, assets))
    hard_blockers, minor_hit_findings = check_inactive_hit(probe_result)
    findings.extend(minor_hit_findings)

    if pack_ground:
        findings.extend(check_rendered_seams_from_snapshots(probe_result, assets, pack_ground))

    return {
        "assets_check": assets_check,
        "hidden_check": hidden_check,
        "ambient": ambient,
        "hard_liveness_blockers": hard_blockers,
        "findings": findings,
        "info_findings": info_findings,
        "story_stats": {
            "scan_status": probe_result.scan_status,
            "planned_samples": probe_result.planned_samples,
            "settled_samples": probe_result.settled_samples,
            "act_coverage": dict(probe_result.act_coverage),
            **({"read_probes": list(probe_result.read_probes)} if probe_result.read_probes else {}),
        },
    }
