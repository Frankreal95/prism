"""Dynamic OKLCH multi-hue palettes, solved for WCAG, grayscale and colour-vision separation.

`prism.py palette` seeds a hue from the material, repels recent ledger hues and returns
three schemes (A light counterpoint, B tinted paper, C stage contrast) with paste-ready CSS variables.
Standard library only; `--from` on a .pptx lazily imports python-pptx.
"""
import colorsys
import hashlib
import html
import importlib.util
from io import BytesIO
import math
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

MARKERS = ["●", "▲", "■", "◆"]
RATIOS = {2: "70:30", 3: "60:25:15", 4: "25:25:25:25"}
SHARES = {2: (70, 30), 3: (60, 25, 15), 4: (25, 25, 25, 25)}
SLOP_BAND = (250.0, 292.0)       # Tailwind default violet/indigo on light grounds
SLOP_CLEARANCE = 8.0
REPEL_WINDOW = 32.0
GRAY_STEP = .06
CVD_MIN = .06
INK_MIN, MUTED_MIN, ROLE_MIN, TINT_INK_MIN, FILL_MIN = 10.5, 4.8, 4.5, 7.0, 4.5
FILL_INKS = ("#FFFFFF", "#111318")

# Broad subject attractors. `en` stems match word prefixes (>=4 letters) or whole words; `zh` matches substrings.
THEMES = [
    {"id": "investigation", "name_zh": "新闻调查", "hue": 22,
     "en": ("news", "investigat", "fact", "myth", "rumor", "rumour", "journal", "scandal", "evidence", "verify"),
     "zh": ("新闻", "调查", "辟谣", "真相", "谣言", "核查", "事实"), "axes": (("task", "scan"),)},
    {"id": "industry", "name_zh": "工业能源", "hue": 48,
     "en": ("energy", "industr", "manufactur", "power", "factory", "carbon", "steel", "battery", "grid", "fuel"),
     "zh": ("能源", "工业", "制造", "电力", "工厂", "碳", "电池", "钢"), "axes": ()},
    {"id": "craft", "name_zh": "工艺人文", "hue": 75,
     "en": ("craft", "ceramic", "history", "culture", "museum", "heritage", "artisan", "poetry", "literat", "archive"),
     "zh": ("工艺", "器物", "人文", "历史", "文化", "博物", "非遗", "诗", "文学", "陶"), "axes": (("tone", "warm"),)},
    {"id": "education", "name_zh": "教育学习", "hue": 102,
     "en": ("learn", "course", "school", "student", "teach", "lesson", "curricul", "exam", "tutorial", "class"),
     "zh": ("教育", "课程", "学生", "教学", "课堂", "考试", "教程", "学习"), "axes": (("task", "learn"),)},
    {"id": "environment", "name_zh": "环境农业", "hue": 132,
     "en": ("climate", "nature", "farm", "food", "forest", "ocean", "ecolog", "agricultur", "garden", "water"),
     "zh": ("环境", "气候", "农业", "食品", "生态", "森林", "海洋", "种植"), "axes": ()},
    {"id": "commerce", "name_zh": "商业零售", "hue": 155,
     "en": ("retail", "commerce", "logistic", "supply", "sales", "shop", "store", "customer", "consumer", "brand"),
     "zh": ("零售", "电商", "物流", "供应链", "销售", "门店", "消费", "客户"), "axes": (("audience", "operator"),)},
    {"id": "health", "name_zh": "生物医疗", "hue": 178,
     "en": ("health", "medic", "biolog", "clinic", "hospital", "patient", "drug", "gene", "care", "pharma"),
     "zh": ("医疗", "健康", "生物", "药", "医院", "患者", "基因", "临床"), "axes": ()},
    {"id": "technology", "name_zh": "科技量化", "hue": 203,
     "en": ("tech", "data", "software", "quant", "algorithm", "model", "cloud", "chip", "code", "api", "ai", "ml"),
     "zh": ("科技", "数据", "算法", "量化", "模型", "芯片", "软件", "智能"), "axes": (("tone", "precise"), ("audience", "expert"))},
    {"id": "finance", "name_zh": "金融策略", "hue": 228,
     "en": ("financ", "revenue", "profit", "invest", "valuation", "strategy", "budget", "market", "margin", "capital"),
     "zh": ("财务", "营收", "利润", "投资", "估值", "战略", "预算", "市场", "资金", "金融"),
     "axes": (("audience", "exec"), ("task", "decide"))},
    {"id": "policy", "name_zh": "公共政策", "hue": 305,
     "en": ("policy", "government", "regulat", "city", "public", "law", "civic", "election", "tax", "welfare"),
     "zh": ("政策", "政府", "监管", "公共", "城市", "法规", "治理", "税"), "axes": (("audience", "public"),)},
    {"id": "media", "name_zh": "创意媒体", "hue": 335,
     "en": ("design", "media", "film", "music", "art", "fashion", "creative", "festival", "launch", "campaign"),
     "zh": ("创意", "媒体", "设计", "音乐", "电影", "艺术", "时尚", "发布"), "axes": (("task", "persuade"),)},
]
# Entity counts. A number counts only as a whole value (no decimal or longer-number fragment) followed by an
# entity word; English number words also count alone. Hyphen-joined English counts only as a compound followed by an
# entity word (`twenty-four vendors`, always >= 4) or as `<number>-<entity>` (`four-vendor`, `two-sided`); other
# hyphen modifiers (`seven-page`, `three-step`, `two-way`) never count. Page, version, chapter, section, step and
# ordinal contexts never count. Chinese numerals cover 2-99 (`十一`, `二十三`).
ZH_DIGITS = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
EN_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
EN_TENS = r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-(?:one|two|three|four|five|six|seven|eight|nine)"
EN_ENTITY = (r"(?:brand|competitor|rival|player|option|vendor|dimension|category|segment|market|product|team|region|"
             r"entity|series|stage|phase|pillar|act|plan|scenario|company|country|sided)\b")
ZH_UNIT = r"(?:支柱|阶段|部分|家|个|維|维|类|類|种|款|方|位|条|项|大|组|步|幕|层|期)"
EN_NOUN = (r"(?:brands|competitors|rivals|players|options|vendors|dimensions|categories|segments|markets|products|teams|"
           r"regions|entities|series|stages|phases|pillars|steps|acts|parts|plans|scenarios|companies|countries)\b")
COUNT = re.compile(rf"(?<![\d.])(?P<arabic>\d+)(?!\.?\d)\s*(?:{ZH_UNIT}|{EN_NOUN})|"
                   rf"(?<![一两二三四五六七八九十百千第])(?P<zh>[二三四五六七八九]?十[一二三四五六七八九]?|"
                   rf"[两二三四五六七八九]){ZH_UNIT}|"
                   rf"(?<!-)\b(?P<en_tens>{EN_TENS})\s+{EN_NOUN}|"
                   rf"(?<!-)\b(?P<en_mod>{'|'.join(EN_NUMBERS)})-{EN_ENTITY}(?!-)|"
                   rf"(?<!-)\b(?P<en>{'|'.join(EN_NUMBERS)})\b(?!-)|\b(?P<pillar>three[- ]act|pillars?)\b", re.I)
NOT_A_COUNT = re.compile(r"(?:\b(?:page|pp?\.|version|ver\.?|v\.?|chapter|ch\.|section|sec\.|no\.|vol\.?|part|step)"
                         r"\s*|#\s*|"
                         r"(?:第|版本|版|页|章|节)\s*)$", re.I)
BINARY = re.compile(r"\bvs\.?(?=\W|$)|\bversus\b|\bbefore\b.*\bafter\b|\bas[- ]is\b|\bto[- ]be\b|\bmyth|fact[- ]?check|"
                    r"\bA/B\b|现状|目标|对比|对账|辟谣|真假|谣言|二选一", re.I)
BRIEF_LISTS = ("entities", "competitors", "comparison", "compare", "series", "options", "players", "dimensions", "categories")


def _sibling(name):
    spec = importlib.util.spec_from_file_location("prism_color_" + name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- colour physics
def _decode(c):
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def _encode(c):
    return 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def linear_oklab(r, g, b):
    l = (.4122214708*r + .5363325363*g + .0514459929*b)
    m = (.2119034982*r + .6806995451*g + .1073969566*b)
    s = (.0883024619*r + .2817188376*g + .6299787005*b)
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (.2104542553*l + .7936177850*m - .0040720468*s,
            1.9779984951*l - 2.4285922050*m + .4505937099*s,
            .0259040371*l + .7827717662*m - .8086757660*s)


LMS_AB = ((.3963377774, .2158037573), (-.1055613458, -.0638541728), (-.0894841775, -1.2914855480))
RGB_LMS = ((4.0767416621, -3.3077115913, .2309699292),
           (-1.2684380046, 2.6097574011, -.3413193965),
           (-.0041960863, -.7034186147, 1.7076147010))


def oklab_linear(L, a, b):
    lms = [(L + ka * a + kb * b) ** 3 for ka, kb in LMS_AB]
    return tuple(sum(w * v for w, v in zip(row, lms)) for row in RGB_LMS)


def hex_oklab(value):
    return linear_oklab(*(_decode(c / 255) for c in hex_rgb(value)))


def hex_oklch(value):
    L, a, b = hex_oklab(value)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _in_gamut(rgb):
    return all(-1e-7 <= c <= 1 + 1e-7 for c in rgb)


def oklch_hex(L, C, h):
    """OKLCH -> sRGB hex. An in-gamut request is returned as is. An out-of-gamut request keeps L and h and takes the
    upper edge of the first in-gamut chroma interval reachable from the neutral axis. The sRGB boundary along a
    fixed-L, fixed-h ray is not monotonic (e.g. L=.452, h=264° is in gamut at C=.26, out at .28-.31 and back in at
    .313), so a higher disjoint interval can exist; it is deliberately not used, so that raising C never jumps to a
    disconnected colour. Along the ray every linear channel is a cubic in C, so its turning points are the roots of a
    quadratic. Between consecutive turning points all channels are monotonic and the in-gamut set is one interval;
    the first piece whose far end leaves the gamut is bisected, which finds the first edge without a sampling step."""
    L = min(max(L, 0.), 1.)
    rad = math.radians(h)
    ks = [ka * math.cos(rad) + kb * math.sin(rad) for ka, kb in LMS_AB]

    def at(c):
        return oklab_linear(L, c * math.cos(rad), c * math.sin(rad))
    rgb = at(C)
    if not _in_gamut(rgb):
        stops = {C}
        for row in RGB_LMS:  # d/dC sum w (L + C k)^3 = 3 sum w k (L + C k)^2 = 3 (qa C^2 + qb C + qc)
            qa = sum(w * k ** 3 for w, k in zip(row, ks))
            qb = 2 * L * sum(w * k ** 2 for w, k in zip(row, ks))
            qc = L * L * sum(w * k for w, k in zip(row, ks))
            if abs(qa) > 1e-12:
                disc = qb * qb - 4 * qa * qc
                roots = [(-qb + sign * math.sqrt(disc)) / (2 * qa) for sign in (1, -1)] if disc >= 0 else []
            else:
                roots = [-qc / qb] if abs(qb) > 1e-12 else []
            stops.update(r for r in roots if 0 < r < C)
        lo = 0.
        for hi in sorted(stops):
            if not _in_gamut(at(hi)):
                break
            lo = hi
        for _ in range(40):
            mid = (lo + hi) / 2
            if _in_gamut(at(mid)):
                lo = mid
            else:
                hi = mid
        rgb = at(lo)
    return "#" + "".join(f"{_quantise(c):02X}" for c in rgb)


def _quantise(linear):
    """Clip a linear-light channel to [0, 1] and encode it as the 8-bit sRGB value a display would receive."""
    return round(min(max(_encode(min(max(linear, 0.), 1.)), 0.), 1.) * 255)


def luminance(value):
    r, g, b = (_decode(c / 255) for c in hex_rgb(value))
    return .2126*r + .7152*g + .0722*b


def contrast(fg, bg):
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + .05) / (lo + .05)


# Viénot, Brettel & Mollon 1999 dichromat projections in linear sRGB.
CVD = {"protanopia": ((.11238, .88762, 0.), (.11238, .88762, 0.), (.00401, -.00401, 1.)),
       "deuteranopia": ((.29275, .70725, 0.), (.29275, .70725, 0.), (-.02234, .02234, 1.))}


def simulate(value, kind):
    """OKLab of the dichromat view as an sRGB display shows it: project, clip to [0, 1], quantise to 8 bits."""
    rgb = [_decode(c / 255) for c in hex_rgb(value)]
    shown = (_decode(_quantise(sum(w * c for w, c in zip(row, rgb))) / 255) for row in CVD[kind])
    return linear_oklab(*shown)


def cvd_delta(a, b):
    """Smallest OKLab distance between two colours under normal, protan and deutan vision (displayable sRGB)."""
    return min([math.dist(hex_oklab(a), hex_oklab(b))] + [math.dist(simulate(a, k), simulate(b, k)) for k in CVD])


def hue_gap(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def default_violet(value):
    """The single sRGB-hex predicate behind D-default-violet; prism.py measures page area with the same function.
    Template violet/indigo: a chromatic colour (channel spread >= 32) with HSV hue 235-295°, S >= .35 and V >= .45."""
    rgb = hex_rgb(value)
    if max(rgb) - min(rgb) < 32:
        return False
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return 235 <= h * 360 <= 295 and s >= .35 and v >= .45


def unslop(h, forward=False):
    """Leave the default violet/indigo band with clearance, since its edges still read as the same violet.
    A forward rotation exits past the far edge so repeated rotation cannot oscillate back into the band."""
    h %= 360
    lo, hi = SLOP_BAND[0] - SLOP_CLEARANCE, SLOP_BAND[1] + SLOP_CLEARANCE
    if lo <= h <= hi:
        return hi if forward or h >= (lo + hi) / 2 else lo
    return h


def solve_lightness(h, C, grounds, minimum, light, bound):
    """Light ground: the lightest L <= bound meeting `minimum` on every ground. Dark: the darkest L >= bound."""
    def ok(L):
        value = oklch_hex(L, C, h)
        return all(contrast(value, g) >= minimum for g in grounds)
    if ok(bound):
        return bound
    lo, hi = (.02, bound) if light else (bound, .995)
    if not ok(lo if light else hi):
        raise ValueError(f"No lightness reaches {minimum}:1 at hue {h:.0f} on {', '.join(grounds)}")
    for _ in range(30):
        mid = (lo + hi) / 2
        if ok(mid) == light:
            lo = mid
        else:
            hi = mid
    return lo if light else hi


# ---------------------------------------------------------------- inference
def _text_of(intent, brief):
    reader = (brief or {}).get("reader") or {}
    return " ".join(filter(None, [intent, reader.get("action", "")]))


def entity_count(text):
    """Largest entity count the text states, clamped to 4, with the matched phrase; (None, None) if none."""
    best = (None, None)
    for match in COUNT.finditer(text):
        if NOT_A_COUNT.search(text[:match.start()]):
            continue
        if match["arabic"]:
            n = int(match["arabic"])
        elif match["zh"]:
            tens, ten, units = match["zh"].rpartition("十")
            n = (ZH_DIGITS[tens] if tens else 1) * 10 + (ZH_DIGITS[units] if units else 0) if ten else ZH_DIGITS[units]
        elif match["en_tens"]:
            n = 20  # every twenty-one .. ninety-nine clamps to 4
        elif match["en_mod"] or match["en"]:
            n = EN_NUMBERS[(match["en_mod"] or match["en"]).lower()]
        else:
            n = 3
        if n >= 2 and (best[0] is None or min(n, 4) > best[0]):
            best = (min(n, 4), match.group(0).strip())
    return best


def infer_k(text, axes, brief):
    """Priority: the brief's chosen palette, structured entity lists, stated counts, a binary cue, then the task axis."""
    brief = brief or {}
    hues = (brief.get("palette") or {}).get("hues") if isinstance(brief.get("palette"), dict) else None
    if brief.get("palette_k") in (2, 3, 4):
        return brief["palette_k"], "brief.palette_k"
    if isinstance(hues, list) and 2 <= len(hues) <= 4:
        return len(hues), f"brief.palette has {len(hues)} hues"
    for key in BRIEF_LISTS:
        items = brief.get(key)
        if isinstance(items, list) and len(items) >= 2:
            return min(len(items), 4), f"brief.{key} has {len(items)} items"
    k, phrase = entity_count(text)
    if k:
        label = {2: "two parallel entities", 3: "three pillars, stages or entities", 4: "four or more parallel entities"}[k]
        return k, f"intent mentions {label} ({phrase!r})"
    match = BINARY.search(text)
    if match:
        return 2, f"intent mentions a two-sided comparison ({match.group(0).strip()!r})"
    task = axes.get("task")
    if task in ("decide", "scan"):
        return 2, f"task={task} without three or more entities"
    if task in ("learn", "persuade", "explore"):
        return 3, f"task={task} carries a multi-voice narrative"
    return 2, "no task or entity count; two-colour counterpoint"


def seed_hue(text, axes):
    folded = text.casefold()
    tokens = re.findall(r"[a-z]+", folded)
    digest = hashlib.sha256((text + "|" + ",".join(f"{k}={v}" for k, v in sorted(axes.items()))).encode()).digest()

    def topic(theme):
        en = sum(any(t == stem or (len(stem) >= 4 and t.startswith(stem)) for t in tokens) for stem in theme["en"])
        return en + sum(word in folded for word in theme["zh"])

    # Subject words decide; axes only break a tie between equally named subjects (or pick when none is named).
    pool = THEMES
    for score in (topic, lambda t: sum(axes.get(a) == v for a, v in t["axes"])):
        scores = [score(t) for t in pool]
        if max(scores):
            pool = [t for t, s in zip(pool, scores) if s == max(scores)]
    theme = pool[digest[0] % len(pool)]
    offset = int.from_bytes(digest[1:3], "big") % 45 - 22
    return theme, offset, digest


def entry_hue(entry):
    """Identity hue of a ledger entry: the largest chromatic palette item that is not the page ground itself."""
    ground = hex_oklab(entry["bg_hex"]) if entry.get("bg_hex") else None
    for item in entry["palette"]:  # sorted by area share
        lab = linear_oklab(*(_decode(c / 255) for c in item["rgb"]))
        if ground is not None and math.dist(lab, ground) < .04:
            continue
        if math.hypot(lab[1], lab[2]) > .04:
            return math.degrees(math.atan2(lab[2], lab[1])) % 360
    return None


def _allowed(h, hues, avoid_slop):
    lo, hi = SLOP_BAND[0] - SLOP_CLEARANCE, SLOP_BAND[1] + SLOP_CLEARANCE
    return all(hue_gap(x, h) > REPEL_WINDOW for x in hues) and not (avoid_slop and lo < h % 360 < hi)


def repel(h0, entries, digest, avoid_slop):
    """Move h0 to the allowed hue nearest a forward rotation, clear of every recent hue by more than REPEL_WINDOW.
    The allowed set is the circle minus each recent hue's window (and the slop band). The nearest allowed point
    to the target is the target itself or an edge of a forbidden window, so testing those candidates is exact."""
    hues = [h for h in map(entry_hue, entries) if h is not None]
    polar = len(entries) == 3 and len({e["bg_class"] == "dark" for e in entries}) == 1
    step = 55 + digest[3] % 41
    clash = [round(h) for h in hues if hue_gap(h, h0) <= REPEL_WINDOW]
    info = {"checked": len(entries), "recent_hues": [round(h) for h in hues], "repelled": False, "rotation": 0, "reasons": []}
    if clash:
        info["reasons"].append(f"recent hue {clash[0]} within ±{REPEL_WINDOW:.0f}° of {round(h0)}")
    if polar:
        info["reasons"].append(f"last 3 used the same {'dark' if entries[0]['bg_class'] == 'dark' else 'light'} ground")
    if not info["reasons"]:
        return h0, info
    target = (h0 + step) % 360
    edge = REPEL_WINDOW + 1e-3
    candidates = [target] + [(x + s * edge) % 360 for x in hues for s in (-1, 1)]
    if avoid_slop:
        candidates += [SLOP_BAND[0] - SLOP_CLEARANCE, SLOP_BAND[1] + SLOP_CLEARANCE]
    allowed = [h for h in candidates if _allowed(h, hues, avoid_slop)]
    if not allowed:
        info["reasons"].append(f"no hue lies more than ±{REPEL_WINDOW:.0f}° from every recent hue; seed kept")
        return h0, info
    h = min(allowed, key=lambda x: (hue_gap(x, target), (x - target) % 360))
    info.update(repelled=True, rotation=round((h - h0) % 360))
    return h, info


# ---------------------------------------------------------------- scheme construction
def _roles(hues, chromas, grounds, light, k, avoid_slop, paper_guard, violet_guard, role_min=ROLE_MIN, fill_nudge=False,
           gray_step=None):
    """Solve each role's lightness for contrast and grayscale order; rotate a hue until the roles are CVD-separable,
    clear of the warm-paper/terracotta default on every light ground, and (unbranded) not default violet as final hex."""
    hues = [unslop(h) if avoid_slop else h % 360 for h in hues]
    ledger = _sibling("prism_ledger") if paper_guard else None
    for _ in range(80):
        step = gray_step if gray_step is not None else (GRAY_STEP + .006 if k <= 3 else .045)
        bound = .62 if light else .72
        roles = []
        for h, C in zip(hues, chromas):
            L = solve_lightness(h, C, grounds, role_min, light, bound)
            # Remaster: a mid-grey lightness where neither fill ink reaches 4.5:1 moves away from the ground, which
            # only raises its ground contrast.
            while fill_nudge and max(contrast(ink, oklch_hex(L, C, h)) for ink in FILL_INKS) < FILL_MIN:
                L += -.005 if light else .005
                if not 0 < L < 1:
                    raise ValueError(f"No lightness at hue {h:.0f} keeps a fill ink at {FILL_MIN}:1")
            roles.append((L, C, h, oklch_hex(L, C, h)))
            bound = L - step if light else L + step
        hexes = [r[3] for r in roles]
        rotate = next((j for i in range(k) for j in range(i + 1, k) if cvd_delta(hexes[i], hexes[j]) < CVD_MIN), None)
        if rotate is None and violet_guard:
            def _role_has_violet(role):
                _, C, h, value = role
                if default_violet(value):
                    return True
                vivid, _, graphic = _vivid_and_graphic(h, C, grounds, light)
                return default_violet(vivid) or default_violet(graphic)
            rotate = next((i for i, role in enumerate(roles) if _role_has_violet(role)), None)
        if rotate is None and ledger and any(ledger.default_palette({"headline_serif": True, "bg_hex": g,
                                                                     "accent_hexes": hexes}) for g in grounds):
            # Same reference accent as prism_ledger.default_palette.
            rotate = min(range(k), key=lambda i: math.dist(ledger.oklab(hex_rgb(hexes[i])), ledger.oklab((217, 119, 87))))
        if rotate is None:
            return roles
        hues[rotate] = unslop(hues[rotate] + 7, forward=True) if avoid_slop else (hues[rotate] + 7) % 360
    raise ValueError("Could not separate these hues for colour-vision safety; pass a different --anchor.")


def _tint(h, ink, ground, light):
    L, C = (.955, .032) if light else (.3, .05)
    while contrast(ink, oklch_hex(L, C, h)) < TINT_INK_MIN:
        L += .004 if light else -.004
        if not 0 < L < 1:
            raise ValueError("No tint keeps the ink at 7:1")
    return oklch_hex(L, C, h)


def _on_fill(value):
    best = max(FILL_INKS, key=lambda ink: contrast(ink, value))
    if contrast(best, value) < FILL_MIN:
        raise ValueError(f"No text colour reaches {FILL_MIN}:1 on {value}")
    return best


def _vivid_and_graphic(h, C, grounds, light, anchor_lc=None):
    """Solve identity-preserving large-area fill (`vivid`), readable ink (`vivid_ink`), and WCAG 1.4.11 graphic colour."""
    vL, vC = anchor_lc if anchor_lc is not None else ((.78 if light else .72), C)
    vivid = oklch_hex(vL, vC, h)
    vivid_ink = max(FILL_INKS, key=lambda ink: contrast(ink, vivid))
    if contrast(vivid_ink, vivid) < FILL_MIN:
        step = .005 if luminance(vivid_ink) < .5 else -.005
        while contrast(vivid_ink, vivid) < FILL_MIN:
            vL += step
            if not 0 < vL < 1:
                raise ValueError(f"No vivid lightness at hue {h:.0f} keeps a fill ink at {FILL_MIN}:1")
            vivid = oklch_hex(vL, vC, h)
    graphic = oklch_hex(solve_lightness(h, vC, grounds, 3.0, light, vL), vC, h)
    return vivid, vivid_ink, graphic


def _ui_tokens(focal, h0, light, medium):
    L, C, h = hex_oklch(focal)
    hover, active = (-.06, -.11) if light else (.07, .12)
    disabled_bg, disabled_ink = (.925, .48) if light else (.30, .69)
    # The opaque focal role is already solved against both ground and surface.
    if medium == "print":
        shadow_sm = shadow_md = "none"
    else:
        r, g, b = hex_rgb(oklch_hex(.18, .035, h0))
        shadow_sm = f"0 2px 6px rgba({r}, {g}, {b}, 0.10)"
        shadow_md = f"0 8px 24px rgba({r}, {g}, {b}, 0.16)"
    return {
        "--p-action": focal,
        "--p-action-ink": _on_fill(focal),
        "--p-action-hover": oklch_hex(L + hover, C, h),
        "--p-action-active": oklch_hex(L + active, C, h),
        "--p-focus-ring": focal,
        "--p-disabled-bg": oklch_hex(disabled_bg, .012, h0),
        "--p-disabled-ink": oklch_hex(disabled_ink, .016, h0),
        "--p-shadow-sm": shadow_sm,
        "--p-shadow-md": shadow_md,
    }


def build_scheme(sid, harmony, h0, k, medium, avoid_slop, theme_name, anchor=None):
    stage_dark = sid == "C" and medium not in ("print", "projector")
    light = not stage_dark
    if sid == "A":
        ground = "#FFFFFF"
        surface = ground if medium == "print" else oklch_hex(.976, .005, h0)
        offsets = {2: (0, 168), 3: (0, 150, 205), 4: (0, 85, 175, 265)}[k]
        chromas = [.17] * k
        focal_index = 0
        name, summary = "清爽对撞", f"白底上用 {k} 个隔开约半圈色相的颜色分清主次，面积按 {RATIOS[k]} 分配，读者一眼看出谁和谁在对比。"
    elif sid == "B":
        ground, surface = oklch_hex(.965, .014, h0), oklch_hex(.985, .008, h0)
        offsets = {2: (-26, 158), 3: (-26, 32, 158), 4: (-26, 32, 158, 212)}[k]
        chromas = [.14 if o in (158, 212) else .09 for o in offsets]
        focal_index = offsets.index(158)
        name, summary = "人文纸本", "带一点主色相的纸底，相邻两色撑结构，一枚对面的宝石色点题；比纯白更有材质感，但不落暖纸陶土的老套路。"
    elif stage_dark:
        ground, surface = oklch_hex(.175, .016, h0), oklch_hex(.215, .02, h0)
        offsets = {2: (20, 200), 3: (20, 140, 260), 4: (20, 110, 200, 290)}[k]
        chromas = [.15] * k
        focal_index = 0
        name, summary = "暗场聚光", "深墨底上用高亮度光谱色对撞，像舞台打光；适合屏幕现场与夜间阅读，不适合打印。"
    else:
        ground, surface = "#FFFFFF", oklch_hex(.972, .006, h0 + 95)
        offsets = {2: (95, 275), 3: (95, 215, 335), 4: (95, 185, 275, 5)}[k]
        chromas = [.18] * k
        focal_index = 0
        name, summary = "脆白正交", "打印与投影只用浅底：主色相转开 95° 后成正交对撞，颜色压深保证投影仍清楚。"
    grounds = [ground, surface]
    paper = sid == "B" or (light and avoid_slop)  # every unbranded light ground, plus B's tinted paper always
    roles = _roles([h0 + o for o in offsets], chromas, grounds, light, k, avoid_slop and light, paper, avoid_slop)
    if light:
        ink = oklch_hex(solve_lightness(h0, .02, grounds, INK_MIN, True, .4), .02, h0)
        muted = oklch_hex(solve_lightness(h0, .02, grounds, MUTED_MIN, True, .6), .02, h0)
        hairline = oklch_hex(hex_oklch(ground)[0] - .1, .012, h0)
    else:
        ink = oklch_hex(solve_lightness(h0, .012, grounds, INK_MIN, False, .9), .012, h0)
        muted = oklch_hex(solve_lightness(h0, .014, grounds, MUTED_MIN, False, .7), .014, h0)
        hairline = oklch_hex(hex_oklch(ground)[0] + .12, .02, h0)
    anchor_oklch = hex_oklch(anchor) if anchor is not None else None
    anchor_lc = anchor_oklch[:2] if anchor_oklch is not None else None
    anchor_h = anchor_oklch[2] if anchor_oklch is not None else None
    hues = []
    for i, (L, C, h, value) in enumerate(roles):
        tint = _tint(h, ink, ground, light)
        use_anchor = anchor_lc if anchor_h is not None and hue_gap(h, anchor_h) <= 3 else None
        vivid, vivid_ink, graphic = _vivid_and_graphic(h, C, grounds, light, use_anchor)
        lab_L, lab_C, lab_h = hex_oklch(value)
        hues.append({"role": f"c{i + 1}", "share": SHARES[k][i], "hex": value, "tint": tint, "on_fill": _on_fill(value),
                     "vivid": vivid, "vivid_ink": vivid_ink, "graphic": graphic,
                     "contrast_on_ground": round(contrast(value, ground), 2),
                     "contrast_on_surface": round(contrast(value, surface), 2),
                     "oklch": [round(lab_L, 3), round(lab_C, 3), round(lab_h, 1)]})
    css = {"--p-ground": ground, "--p-bg": ground, "--p-surface": surface, "--p-ink": ink, "--p-muted": muted, "--p-line": hairline}
    css.update({f"--p-{x['role']}": x["hex"] for x in hues})
    css.update({f"--p-{x['role']}-tint": x["tint"] for x in hues})
    css.update({f"--p-{x['role']}-fill-ink": x["on_fill"] for x in hues})
    css.update({f"--p-{x['role']}-vivid": x["vivid"] for x in hues})
    css.update({f"--p-{x['role']}-vivid-ink": x["vivid_ink"] for x in hues})
    css.update({f"--p-{x['role']}-graphic": x["graphic"] for x in hues})
    css["--p-focal"] = hues[focal_index]["hex"]
    css.update(_ui_tokens(css["--p-focal"], h0, light, medium))
    if avoid_slop:
        stray = [v for v in css.values() if isinstance(v, str) and v.startswith("#") and default_violet(v)]
        if stray:
            raise ValueError(f"Generated colour {stray[0]} reads as default violet; pass a different --anchor or --intent.")
    scheme = {"id": sid, "recommended": sid == "A", "k": k, "harmony": harmony,
              "name_zh": f"{name} · {theme_name}", "summary_zh": summary, "ratio": RATIOS[k],
              "polarity": "light" if light else "dark", "ground": ground, "surface": surface, "ink": ink,
              "ink_muted": muted, "hairline": hairline, "focal": hues[focal_index]["hex"], "hues": hues, "css_vars": css}
    if k == 4:
        scheme["markers"] = MARKERS
    return scheme


def _vivid_drift_warnings(schemes):
    warnings = []
    for s in schemes:
        for x in s["hues"]:
            vL, _, vh = hex_oklch(x["vivid"])
            hL = hex_oklch(x["hex"])[0]
            if 55 <= vh <= 125 and vL >= .70 and vL - hL >= .15:
                msg = (f"{x['role']} 正文色 {x['hex']} 与大面积色 {x['vivid']} 观感差异大："
                       f"色块、柱子、底图用 --p-{x['role']}-vivid（配 --p-{x['role']}-vivid-ink 文字），"
                       f"只有正文与小字用 --p-{x['role']}。")
                if msg not in warnings:
                    warnings.append(msg)
    return warnings


def generate(intent="", axes=None, brief=None, k="auto", count=3, anchor=None, recent=()):
    axes = dict(axes or {})
    if not 1 <= count <= 3:
        raise ValueError("--count must be 1, 2 or 3 (schemes A, B, C)")
    text = _text_of(intent, brief)
    if k == "auto":
        k, basis = infer_k(text, axes, brief)
    else:
        k, basis = int(k), "set by --k"
    if k not in (2, 3, 4):
        raise ValueError("--k must be auto, 2, 3 or 4")
    theme, offset, digest = seed_hue(f"{text}|k={k}", axes)
    branded = anchor is not None
    if branded:
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", anchor):
            raise ValueError("--anchor expects #RRGGBB")
        anchor = "#" + anchor.lstrip("#").upper()
        _, chroma, h0 = hex_oklch(anchor)
        if chroma < .02:
            raise ValueError("--anchor needs a chromatic colour; a grey has no hue to build on")
        seed = {"source": "anchor", "anchor": anchor, "hue": round(h0, 1)}
        ledger_info = {"checked": len(recent), "repelled": False, "rotation": 0,
                       "reasons": ["--anchor is explicit; recent hues are not repelled"]}
    else:
        h0 = unslop(theme["hue"] + offset)
        seed = {"source": "theme", "theme": theme["id"], "theme_zh": theme["name_zh"], "offset": offset}
        h0, ledger_info = repel(h0, list(recent), digest, True)
    medium = axes.get("medium")
    plan = [("A", "counterpoint"), ("B", "wada-analogous-clash"), ("C", "stage-contrast")][:count]
    theme_name = "品牌锚色" if branded else theme["name_zh"]
    schemes = [build_scheme(sid, harmony, h0, k, medium, not branded, theme_name, anchor=anchor) for sid, harmony in plan]
    palette_warnings = _vivid_drift_warnings(schemes)
    result = {"mode": "fresh", "k": k, "k_basis": basis, "h0": round(h0, 1), "seed": seed, "medium": medium, "ledger": ledger_info,
              "brief_hint": {"palette_k": k}, "schemes": schemes}
    if palette_warnings:
        result["palette_warnings"] = palette_warnings
    return result


# ---------------------------------------------------------------- remaster (--from) & multimodal taste capture
SOURCE_SUFFIXES = (".pptx", ".html", ".htm")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
NEUTRAL_C = .035
HIGH_CHROMA_MIN = .08
RESIDUAL_MIN_SHARE = .005
CLUSTER_GAP = 28.0
_DECODE_LUT = tuple(_decode(i / 255) for i in range(256))
_Q5_LUT = [min(255, (i & 0xF8) + 4) for i in range(256)] * 3
CSS_COLOR = re.compile(r"#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})(?![0-9A-Fa-f])|"
                       r"\brgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", re.I)
CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
GROUND_SELECTOR = re.compile(r"(?:^|[\s,>+~])(?:html|body|:root)(?![\w-])", re.I)


def is_url(value):
    return isinstance(value, str) and bool(re.match(r"^https?://", value.strip(), re.I))


def _source_path(path):
    if is_url(str(path)):
        return str(path).strip()
    path = Path(path)
    if not path.exists():
        raise ValueError(f"--from file not found: {path}")
    if path.suffix.lower() not in (*SOURCE_SUFFIXES, *IMAGE_SUFFIXES):
        raise ValueError(f"--from expects .pptx, .html or .htm, image ({', '.join(IMAGE_SUFFIXES)}) "
                         f"or http(s) URL, got {path.suffix or 'no suffix'!r}")
    return path


def _oklab_hex(L, a, b):
    rgb = oklab_linear(L, a, b)
    return "#" + "".join(f"{_quantise(c):02X}" for c in rgb)


def image_oklab_palette(img_or_path, k=10, merge_dist=0.045):
    """Pure-Pillow deterministic OKLab k-means (<15ms): thumbnail to 220px, MEDIANCUT to <=64 weighted bins,
    lightness-quantile seeds, weighted OKLab k-means, merge near-identical perceptual clusters, then residual-cluster
    small-area high-chroma pixels (OKLCH C >= 0.08, even 1%-5% area) so brand accents are not swallowed."""
    from PIL import Image
    close_after = not isinstance(img_or_path, Image.Image)
    im = Image.open(img_or_path) if close_after else img_or_path
    try:
        rgb = im.convert("RGB")
        rgb.thumbnail((220, 220), Image.Resampling.BILINEAR)
        quant = rgb.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
        pal = quant.getpalette() or []
        hist = quant.histogram()
        pts = []
        for idx, count in enumerate(hist):
            if count > 0 and idx * 3 + 2 < len(pal):
                r, g, b = pal[idx * 3], pal[idx * 3 + 1], pal[idx * 3 + 2]
                lab = linear_oklab(_DECODE_LUT[r], _DECODE_LUT[g], _DECODE_LUT[b])
                pts.append((lab[0], lab[1], lab[2], float(count)))
        if not pts:
            r, g, b = rgb.getpixel((0, 0))
            lab = linear_oklab(_DECODE_LUT[r], _DECODE_LUT[g], _DECODE_LUT[b])
            pts = [(lab[0], lab[1], lab[2], 1.0)]
        raw_colors = rgb.getcolors(maxcolors=4096)
        if raw_colors is None:
            raw_colors = rgb.point(_Q5_LUT).getcolors(maxcolors=32768) or []
    finally:
        if close_after:
            im.close()
    pts.sort(key=lambda p: (p[0], p[1], p[2]))
    total = sum(p[3] for p in pts)
    kk = min(k, len(pts))
    # Deterministic lightness-quantile seeding (eliminates random seed drift).
    centers = []
    cum = 0.0
    targets = [total * (i + 0.5) / kk for i in range(kk)]
    t_idx = 0
    for L, a, b, w in pts:
        cum += w
        while t_idx < kk and cum >= targets[t_idx]:
            centers.append([L, a, b])
            t_idx += 1
    while len(centers) < kk:
        centers.append([pts[-1][0], pts[-1][1], pts[-1][2]])
    # Weighted OKLab k-means (8 iterations on <=64 weighted bins).
    for _ in range(8):
        sums = [[0.0, 0.0, 0.0, 0.0] for _ in range(kk)]
        for L, a, b, w in pts:
            best_i = 0
            best_d = 1e9
            for i, (cL, ca, cb) in enumerate(centers):
                d = (L - cL) ** 2 + (a - ca) ** 2 + (b - cb) ** 2
                if d < best_d:
                    best_d = d
                    best_i = i
            s = sums[best_i]
            s[0] += L * w
            s[1] += a * w
            s[2] += b * w
            s[3] += w
        for i, (sL, sa, sb, sw) in enumerate(sums):
            if sw > 0:
                centers[i] = [sL / sw, sa / sw, sb / sw]
    # Final assignment weights
    clusters = [[0.0, 0.0, 0.0, 0.0] for _ in range(kk)]
    for L, a, b, w in pts:
        best_i = min(range(kk), key=lambda i: (L - centers[i][0]) ** 2 + (a - centers[i][1]) ** 2 + (b - centers[i][2]) ** 2)
        c = clusters[best_i]
        c[0] += L * w
        c[1] += a * w
        c[2] += b * w
        c[3] += w
    raw = sorted([[c[0] / c[3], c[1] / c[3], c[2] / c[3], c[3]] for c in clusters if c[3] > 0], key=lambda x: -x[3])
    merged = []
    for L, a, b, w in raw:
        home = next((m for m in merged if math.dist((m[0], m[1], m[2]), (L, a, b)) < merge_dist), None)
        if home:
            tw = home[3] + w
            home[0] = (home[0] * home[3] + L * w) / tw
            home[1] = (home[1] * home[3] + a * w) / tw
            home[2] = (home[2] * home[3] + b * w) / tw
            home[3] = tw
        else:
            merged.append([L, a, b, w])
    merged.sort(key=lambda x: -x[3])
    # Residual scan for small-area high-chroma accents (OKLCH C >= 0.08, even 1%-5% area).
    existing = [
        (m[0], m[1], m[2], math.hypot(m[1], m[2]), math.degrees(math.atan2(m[2], m[1])) % 360)
        for m in merged
    ]
    hi_pts = []
    for count, (r, g, b) in raw_colors:
        if max(r, g, b) - min(r, g, b) < 24:
            continue
        L, a, bb = linear_oklab(_DECODE_LUT[r], _DECODE_LUT[g], _DECODE_LUT[b])
        C = math.hypot(a, bb)
        if C < HIGH_CHROMA_MIN:
            continue
        h = math.degrees(math.atan2(bb, a)) % 360
        covered = False
        for mL, ma, mb, mC, mh in existing:
            if math.dist((mL, ma, mb), (L, a, bb)) < merge_dist:
                covered = True
                break
            if mC >= HIGH_CHROMA_MIN and hue_gap(mh, h) <= 22.0 and mC >= C * 0.85:
                covered = True
                break
        if not covered:
            hi_pts.append((L, a, bb, float(count), C, h))
    residual = []
    if hi_pts:
        hi_pts.sort(key=lambda p: (-p[3], -p[4], p[0], p[1], p[2]))
        raw_res = []
        res_dist = max(merge_dist * 1.6, 0.07)
        for L, a, bb, w, C, h in hi_pts:
            home = next(
                (r for r in raw_res
                 if math.dist((r[0], r[1], r[2]), (L, a, bb)) < res_dist
                 or (hue_gap(r[4], h) <= 22.0 and abs(r[0] - L) < 0.18)),
                None,
            )
            if home is not None:
                tw = home[3] + w
                home[0] = (home[0] * home[3] + L * w) / tw
                home[1] = (home[1] * home[3] + a * w) / tw
                home[2] = (home[2] * home[3] + bb * w) / tw
                home[3] = tw
                home[4] = math.degrees(math.atan2(home[2], home[1])) % 360
            else:
                raw_res.append([L, a, bb, w, h])
        for L, a, bb, w, _ in sorted(raw_res, key=lambda x: -x[3]):
            if w / total < RESIDUAL_MIN_SHARE or math.hypot(a, bb) < HIGH_CHROMA_MIN:
                continue
            if any(math.dist((m[0], m[1], m[2]), (L, a, bb)) < merge_dist for m in merged):
                continue
            residual.append([L, a, bb, w])
            if len(residual) >= min(4, k):
                break
    if residual:
        merged = merged[:max(0, k - len(residual))] + residual
        merged.sort(key=lambda x: -x[3])
    out = []
    for L, a, b, w in merged:
        hx = _oklab_hex(L, a, b)
        oL, oC, oh = hex_oklch(hx)
        out.append({"hex": hx, "oklch": [round(oL, 3), round(oC, 3), round(oh, 1)], "share": round(w / total, 4)})
    return out


def _image_samples(img_or_path):
    palette = image_oklab_palette(img_or_path)
    samples, grounds = [], {}
    for item in palette:
        if _neutral(item["hex"]):
            grounds[item["hex"]] = grounds.get(item["hex"], 0.0) + item["share"]
        else:
            chroma = item["oklch"][1]
            salience = (chroma / HIGH_CHROMA_MIN) ** 2 if chroma >= HIGH_CHROMA_MIN else max(chroma / HIGH_CHROMA_MIN, 0.25)
            samples.append((item["hex"], item["share"] * salience))
    return samples, grounds, palette


def parse_pick(value):
    m = re.fullmatch(r"\s*(\d+)\s*,\s*(\d+)\s*", str(value))
    if not m:
        raise ValueError(f"--pick expects x,y non-negative integers; got {value!r}")
    return int(m.group(1)), int(m.group(2))


def pick_pixel(img, x, y):
    """3x3 average pixel colour around (x, y) as RGB, #RRGGBB and OKLCH."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    if not (0 <= x < w and 0 <= y < h):
        raise ValueError(f"--pick coordinate ({x},{y}) out of bounds for {w}x{h} image")
    rs, gs, bs = [], [], []
    for yy in range(max(0, y - 1), min(h, y + 2)):
        for xx in range(max(0, x - 1), min(w, x + 2)):
            r, g, b = rgb.getpixel((xx, yy))
            rs.append(r)
            gs.append(g)
            bs.append(b)
    r, g, b = round(sum(rs) / len(rs)), round(sum(gs) / len(gs)), round(sum(bs) / len(bs))
    hx = f"#{r:02X}{g:02X}{b:02X}"
    L, C, hue = hex_oklch(hx)
    return {"x": x, "y": y, "rgb": [r, g, b], "hex": hx, "oklch": [round(L, 3), round(C, 3), round(hue, 1)]}


def draw_grid(img, out_path):
    """Overlay a magenta (#C0007F) coordinate grid and axis labels onto an image and save PNG."""
    from PIL import Image, ImageDraw, ImageFont
    base = img.convert("RGBA")
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = ImageFont.load_default()
    step = 20 if max(w, h) <= 320 else 50 if max(w, h) <= 900 else 100
    major = (192, 0, 127, 175)
    minor = (192, 0, 127, 65)
    label_bg = (192, 0, 127, 220)
    if step >= 50:
        half = step // 2
        for x in range(half, w, step):
            draw.line([(x, 0), (x, h)], fill=minor, width=1)
        for y in range(half, h, step):
            draw.line([(0, y), (w, y)], fill=minor, width=1)
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=major, width=1)
        if x > 0:
            txt = str(x)
            draw.rectangle([x + 2, 2, x + 6 + len(txt) * 6, 14], fill=label_bg)
            draw.text((x + 4, 3), txt, fill=(255, 255, 255, 255), font=font)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=major, width=1)
        if y > 0:
            txt = str(y)
            draw.rectangle([2, y + 2, 6 + len(txt) * 6, y + 14], fill=label_bg)
            draw.text((4, y + 3), txt, fill=(255, 255, 255, 255), font=font)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.alpha_composite(base, overlay).convert("RGB").save(out_path, format="PNG")
    return out_path.resolve()


CONSENT_AND_SETTLE_JS = r"""async () => {
  const BANNER = /cookie|consent|gdpr|privacy|banner|cmp|onetrust|didomi|quantcast/i;
  const BTN = /^(accept|agree|allow|got it|ok|reject|decline|dismiss|close|continue|同意|接受|知道了|关闭|跳过|继续|aceptar|rechazar|cerrar|tout accepter|akzeptieren)/i;
  let clicks = 0;
  for (const el of document.querySelectorAll('div,section,aside,dialog,[role="dialog"],[role="region"]')) {
    const sig = [el.id, typeof el.className === 'string' ? el.className : '', el.getAttribute('aria-label') || ''].join(' ');
    if (!BANNER.test(sig)) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    for (const btn of el.querySelectorAll('button,a,[role="button"]')) {
      if (clicks < 2 && BTN.test((btn.textContent || '').trim())) {
        try { btn.click(); clicks++; } catch {}
        break;
      }
    }
    if (['fixed', 'sticky'].includes(s.position)) el.style.setProperty('display', 'none', 'important');
  }
  try { document.activeElement?.blur?.(); } catch {}
  const maxY = Math.max(0, document.documentElement.scrollHeight - innerHeight);
  const step = Math.max(200, Math.round(innerHeight * 0.8));
  for (let i = 1, y = step; i <= 4 && y <= maxY; i++, y += step) {
    window.scrollTo({left: 0, top: Math.min(y, maxY), behavior: 'instant'});
    await new Promise(r => setTimeout(r, 60));
  }
  window.scrollTo({left: 0, top: 0, behavior: 'instant'});
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
}"""

TASTE_DIGEST_JS = r"""() => {
  const visible = e => e.checkVisibility({opacityProperty: true, visibilityProperty: true});
  const toHex = c => {
    const m = c && c.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/i);
    if (!m) return null;
    const a = m[4] === undefined ? 1 : (m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
    if (a < 0.15) return null;
    return '#' + [m[1], m[2], m[3]].map(v => Math.round(+v).toString(16).padStart(2, '0')).join('').toUpperCase();
  };
  const alphaOf = c => {
    const m = c && c.match(/rgba?\([^,]+,[^,]+,[^,]+[,/]\s*([\d.]+%?)\s*\)/i);
    if (!m) return null;
    return m[1].endsWith('%') ? parseFloat(m[1]) / 100 : parseFloat(m[1]);
  };
  const bgWeights = new Map(), textWeights = new Map(), typeMap = new Map();
  const radii = new Set(), borderAlphas = new Set(), hairlines = new Set();
  const usedAnims = new Set(), allKeyframes = new Set();

  for (const el of [document.documentElement, document.body, ...document.body.querySelectorAll('*')]) {
    if (!el || el.matches('script,style,template,svg,svg *')) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility !== 'visible' || Number(s.opacity) <= 0.05) continue;
    const anim = s.animationName;
    if (anim && anim !== 'none') anim.split(',').forEach(n => { const t = n.trim(); if (t && t !== 'none') usedAnims.add(t); });
    const r = el.getBoundingClientRect();
    const area = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0)) *
                 Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
    const bgHex = toHex(s.backgroundColor);
    if (bgHex) {
      const w = (el === document.documentElement || el === document.body) ? innerWidth * innerHeight : area;
      if (w > 0) bgWeights.set(bgHex, (bgWeights.get(bgHex) || 0) + w);
    }
    const rad = Math.round(parseFloat(s.borderTopLeftRadius) || 0);
    if (rad > 0 && rad < 900) radii.add(rad);
    const bw = parseFloat(s.borderTopWidth) || parseFloat(s.borderBottomWidth) || 0;
    if (bw > 0 && bw <= 2) {
      const ba = alphaOf(s.borderTopColor || s.borderBottomColor);
      if (ba !== null && ba > 0 && ba < 1) borderAlphas.add(Math.round(ba * 100) / 100);
      const bh = toHex(s.borderTopColor || s.borderBottomColor);
      if (bh) hairlines.add(bh);
    }
  }

  for (const sheet of document.styleSheets) {
    let rules;
    try { rules = sheet.cssRules; } catch { continue; }
    const walk = list => {
      for (const rule of list) {
        if (rule.type === CSSRule.KEYFRAMES_RULE) allKeyframes.add(rule.name);
        else if (rule.cssRules) walk(rule.cssRules);
      }
    };
    walk(rules);
  }

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while (node = walker.nextNode()) {
    const e = node.parentElement, txt = node.textContent.trim();
    if (!txt || !e || e.closest('script,style,template,svg') || !visible(e)) continue;
    const s = getComputedStyle(e);
    const chars = [...txt].length;
    const fg = toHex(s.color);
    if (fg) textWeights.set(fg, (textWeights.get(fg) || 0) + chars);
    const fam = s.fontFamily.split(',')[0].replace(/^["']|["']$/g, '').trim();
    const size = Math.round(parseFloat(s.fontSize) * 10) / 10;
    const lh = s.lineHeight === 'normal' ? 'normal' : String(Math.round(parseFloat(s.lineHeight) * 10) / 10);
    const key = `${fam}|${size}|${lh}|${s.fontWeight}|${s.letterSpacing}|${e.localName}`;
    const prev = typeMap.get(key);
    if (prev) prev.chars += chars;
    else typeMap.set(key, {family: fam, size_px: size, line_height: lh, weight: s.fontWeight,
                           tracking: s.letterSpacing, tag: e.localName, chars, sample: txt.slice(0, 36)});
  }

  let drawnArea = 0;
  const vpArea = Math.max(1, innerWidth * innerHeight);
  for (const el of document.querySelectorAll('canvas,video,iframe')) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    const ox = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0));
    const oy = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
    drawnArea += ox * oy;
  }

  const solid = [], ghost = [];
  for (const el of document.querySelectorAll('button,a[href],[role="button"]')) {
    if (!visible(el) || el.matches(':disabled,[aria-disabled="true"]')) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 36 || r.height < 20 || r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth) continue;
    const s = getComputedStyle(el);
    const bgHex = toHex(s.backgroundColor);
    const item = {
      label: (el.textContent || el.getAttribute('aria-label') || el.localName).trim().slice(0, 32),
      cx: Math.round((r.left + r.right) / 2), cy: Math.round((r.top + r.bottom) / 2),
      transition: s.transition, rest_bg: s.backgroundColor, rest_color: s.color,
      rest_border: s.borderColor, rest_transform: s.transform, rest_opacity: s.opacity,
    };
    if (bgHex) solid.push(item);
    else ghost.push(item);
  }
  const hoverTargets = [...solid.slice(0, 2), ...ghost.slice(0, 2)];

  const usedKf = [...allKeyframes].filter(n => usedAnims.has(n)).sort();
  const unusedKf = [...allKeyframes].filter(n => !usedAnims.has(n)).sort();
  return {
    bg_weights: [...bgWeights.entries()],
    text_weights: [...textWeights.entries()],
    type_scale: [...typeMap.values()].sort((a, b) => b.chars - a.chars).slice(0, 10),
    surface_tokens: {
      radii_px: [...radii].sort((a, b) => a - b).slice(0, 8),
      border_alphas: [...borderAlphas].sort((a, b) => a - b).slice(0, 6),
      hairline_colors: [...hairlines].slice(0, 6),
    },
    keyframes: {used: usedKf, unused: unusedKf},
    drawn_ratio: Math.round(Math.min(1, drawnArea / vpArea) * 1000) / 1000,
    hover_targets: hoverTargets,
  };
}"""


def _default_launch_chromium(pw):
    from playwright.sync_api import Error
    try:
        return pw.chromium.launch()
    except Error as exc:
        if sys.platform != "darwin" or "bootstrap_check_in" not in str(exc):
            raise
        return pw.chromium.launch(args=["--single-process", "--no-zygote", "--in-process-gpu"])


def _proxy_for_url(url):
    host = (urlparse(url).hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return None
    proxy = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
             or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy"))
    if not proxy:
        return None
    bypass = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or "localhost,127.0.0.1,::1"
    return {"server": proxy, "bypass": bypass}


def probe_taste_on_page(page, *, grid_out=None, picks=(), is_remote=False, settle=False):
    """Extract compact Taste DNA from an already-loaded Playwright page, plus optional grid/pick sampling."""
    if settle:
        page.evaluate(CONSENT_AND_SETTLE_JS)
    digest = page.evaluate(TASTE_DIGEST_JS)
    hover_diffs = []
    if digest["hover_targets"]:
        page.mouse.move(2, 2)
        for target in digest["hover_targets"]:
            page.mouse.move(target["cx"], target["cy"])
            page.wait_for_timeout(120)
            after = page.evaluate("""({x, y}) => {
              const el = document.elementFromPoint(x, y)?.closest('button,a[href],[role="button"]') || document.elementFromPoint(x, y);
              if (!el) return null;
              const s = getComputedStyle(el);
              return {bg: s.backgroundColor, color: s.color, border: s.borderColor, transform: s.transform, opacity: s.opacity};
            }""", {"x": target["cx"], "y": target["cy"]})
            if after:
                changed = any(after[k] != target["rest_" + k] for k in ("bg", "color", "border", "transform", "opacity"))
                hover_diffs.append({"label": target["label"], "transition": target["transition"],
                                    "rest_bg": target["rest_bg"], "hover_bg": after["bg"],
                                    "rest_color": target["rest_color"], "hover_color": after["color"],
                                    "changed": changed})
        page.mouse.move(2, 2)
    need_pixels = digest["drawn_ratio"] >= 0.15 or grid_out is not None or bool(picks) or is_remote
    pixel_palette = []
    grid_path = None
    pick_results = []
    if need_pixels:
        from PIL import Image
        png = page.screenshot(animations="disabled")
        with Image.open(BytesIO(png)) as im:
            rgb = im.convert("RGB")
            pixel_palette = image_oklab_palette(rgb)
            if grid_out is not None:
                grid_path = str(draw_grid(rgb, grid_out))
            if picks:
                pick_results = [pick_pixel(rgb, x, y) for x, y in picks]
    # Build area/char-weighted DOM samples + pixel fallback when drawn >= 15%
    samples, grounds = [], {}
    total_bg = sum(w for _, w in digest["bg_weights"]) or 1.0
    total_txt = sum(w for _, w in digest["text_weights"]) or 1.0
    for hx, w in digest["bg_weights"]:
        share = w / total_bg
        if _neutral(hx):
            grounds[hx] = grounds.get(hx, 0.0) + share
        else:
            samples.append((hx, share))
    for hx, w in digest["text_weights"]:
        share = 0.25 * (w / total_txt)
        if not _neutral(hx):
            samples.append((hx, share))
    pixel_fallback = digest["drawn_ratio"] >= 0.15 or not samples
    if pixel_fallback and pixel_palette:
        for item in pixel_palette:
            if _neutral(item["hex"]):
                grounds[item["hex"]] = grounds.get(item["hex"], 0.0) + item["share"]
            else:
                samples.append((item["hex"], item["share"]))
    palette_oklch = pixel_palette
    if not palette_oklch:
        merged = {}
        for hx, w in digest["bg_weights"]:
            merged[hx] = merged.get(hx, 0.0) + w / total_bg
        for hx, w in sorted(merged.items(), key=lambda kv: -kv[1])[:8]:
            L, C, h = hex_oklch(hx)
            palette_oklch.append({"hex": hx, "oklch": [round(L, 3), round(C, 3), round(h, 1)], "share": round(w, 4)})
    taste_dna = {
        "palette_oklch": palette_oklch[:10],
        "type_scale": digest["type_scale"],
        "surface_tokens": digest["surface_tokens"],
        "keyframes": digest["keyframes"],
        "drawn_ratio": digest["drawn_ratio"],
        "pixel_fallback": pixel_fallback,
        "hover_diffs": hover_diffs,
        "untrusted_source_data": True,
    }
    return {"samples": samples, "grounds": grounds, "taste_dna": taste_dna,
            "grid": grid_path, "picks": pick_results}


def web_taste_capture(target, launch_fn=None, *, grid_out=None, picks=(), is_remote=False):
    """Hardened Playwright capture for URLs (proxy passthrough, consent dismiss, lazy settle, canvas fallback)."""
    from playwright.sync_api import sync_playwright
    uri = target if is_remote else Path(target).resolve().as_uri()
    options = {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1}
    if is_remote:
        proxy = _proxy_for_url(uri)
        if proxy:
            options["proxy"] = proxy
    with sync_playwright() as pw:
        browser = (launch_fn or _default_launch_chromium)(pw)
        try:
            context = browser.new_context(**options)
            try:
                page = context.new_page()
                page.goto(uri, wait_until="load", timeout=30000)
                page.evaluate("document.fonts.ready")
                return probe_taste_on_page(page, grid_out=grid_out, picks=picks,
                                           is_remote=is_remote, settle=is_remote)
            finally:
                context.close()
        finally:
            browser.close()


def _neutral(value):
    return hex_oklch(value)[1] < NEUTRAL_C


def _css_colors(text):
    """Every #RRGGBB, #RGB and rgb(r,g,b) token in a CSS fragment, as #RRGGBB."""
    out = []
    for m in CSS_COLOR.finditer(text):
        if m.group(1):
            digits = m.group(1) if len(m.group(1)) == 6 else "".join(c * 2 for c in m.group(1))
            out.append("#" + digits.upper())
        else:
            rgb = [int(m.group(i)) for i in (2, 3, 4)]
            if max(rgb) <= 255:
                out.append("#" + "".join(f"{c:02X}" for c in rgb))
    return out


def _html_samples(text):
    """(hex, weight, is_background, is_root) for every colour in <style> declarations and style="..." attributes."""
    samples = []

    def declarations(body, root):
        for decl in body.split(";"):
            prop, _, value = decl.partition(":")
            is_bg = prop.strip().lower() in ("background", "background-color")
            samples.extend((value_hex, 1.0, is_bg, root) for value_hex in _css_colors(value))
    for block in re.findall(r"<style\b[^>]*>(.*?)</style>", text, re.I | re.S):
        block = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
        for selector, body in CSS_RULE.findall(block):
            declarations(body, bool(GROUND_SELECTOR.search(selector.strip())))
    for tag, double, single in re.findall(r"""<([a-zA-Z][\w-]*)\b[^>]*?\bstyle\s*=\s*(?:"([^"]*)"|'([^']*)')""", text):
        declarations(re.sub(r"/\*.*?\*/", "", html.unescape(double or single), flags=re.S), tag.lower() in ("html", "body"))
    return samples


def _pptx_samples(path):
    """(hex, weight) chromatic candidates and a {hex: weight} tally of neutral slide grounds."""
    from pptx import Presentation
    from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    deck = Presentation(str(path))
    sw, sh = deck.slide_width, deck.slide_height
    samples, grounds = [], {}

    def rgb_of(fill):
        if fill.type == MSO_FILL.SOLID and fill.fore_color.type == MSO_COLOR_TYPE.RGB:
            return "#" + str(fill.fore_color.rgb).upper()
        return None

    def runs(frame):
        for para in frame.paragraphs:
            for run in para.runs:
                if run.font.color.type == MSO_COLOR_TYPE.RGB:
                    samples.append(("#" + str(run.font.color.rgb).upper(), .02))

    def hidden(shape):
        props = shape._element.xpath("./*[1]/p:cNvPr")
        return bool(props) and props[0].get("hidden") in ("1", "true")

    def walk(shapes):
        for shape in shapes:
            if hidden(shape) or shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                continue
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                walk(shape.shapes)
                continue
            w, h = shape.width or 0, shape.height or 0
            if shape.has_table:
                table = shape.table
                for r, row in enumerate(table.rows):
                    for c, cell in enumerate(row.cells):
                        share = table.columns[c].width * row.height / (sw * sh)
                        value = rgb_of(cell.fill)
                        if value:
                            samples.append((value, max(.05, share)))
                        runs(cell.text_frame)
                continue
            if hasattr(shape, "fill"):
                value = rgb_of(shape.fill)
                full = w >= sw * .95 and h >= sh * .95
                if value and full and _neutral(value):
                    grounds[value] = grounds.get(value, 0) + 1
                elif value and not (h < sh * .025 and w >= sw * .8):
                    samples.append((value, max(.05, (w / sw) * (h / sh))))
            if hasattr(shape, "line") and shape.line.fill.type == MSO_FILL.SOLID \
                    and shape.line.color.type == MSO_COLOR_TYPE.RGB:
                samples.append(("#" + str(shape.line.color.rgb).upper(), .02))
            if shape.has_text_frame:
                runs(shape.text_frame)
    for slide in deck.slides:
        if not slide.follow_master_background:
            value = rgb_of(slide.background.fill)
            if value and _neutral(value):
                grounds[value] = grounds.get(value, 0) + 1
            elif value:
                samples.append((value, 1.0))
        walk(slide.shapes)
    return samples, grounds


def extract_source_palette(path, launch_fn=None):
    """Semantic hues of an existing deck, page, image or URL: chromatic colours (OKLCH C >= .035) clustered by hue
    within 28°, ranked by area-weighted use, top 1-4, plus the neutral ground they sit on."""
    src = _source_path(path)
    extra = {}
    if isinstance(src, str):
        captured = web_taste_capture(src, launch_fn=launch_fn, is_remote=True)
        samples, grounds = captured["samples"], captured["grounds"]
        label = src
        extra = {"source_kind": "url", "untrusted_source_data": True,
                 "drawn_ratio": captured["taste_dna"]["drawn_ratio"],
                 "pixel_fallback": captured["taste_dna"]["pixel_fallback"]}
    elif src.suffix.lower() in IMAGE_SUFFIXES:
        samples, grounds, _ = _image_samples(src)
        label = src.name
        extra = {"source_kind": "image"}
    elif src.suffix.lower() == ".pptx":
        samples, grounds = _pptx_samples(src)
        label = src.name
    else:
        found = _html_samples(src.read_text(encoding="utf-8", errors="replace"))
        samples = [(value, weight) for value, weight, _, _ in found]
        grounds = {}
        for value, weight, is_bg, root in found:
            if is_bg and _neutral(value):
                grounds[value] = grounds.get(value, 0) + weight + (100 if root else 0)
        label = src.name
    ground = max(grounds, key=grounds.get) if grounds else "#FFFFFF"
    weights = {}
    for value, weight in samples:
        if not _neutral(value):
            weights[value] = weights.get(value, 0) + weight
    clusters = []
    for value, weight in sorted(weights.items(), key=lambda kv: (-kv[1], kv[0])):
        h = hex_oklch(value)[2]
        home = next((c for c in clusters if hue_gap(c["h"], h) <= CLUSTER_GAP), None)
        if home:
            home["weight"] += weight
        else:
            clusters.append({"rep": value, "h": h, "weight": weight})
    total = sum(c["weight"] for c in clusters)
    extracted = []
    for c in sorted(clusters, key=lambda c: -c["weight"])[:4]:
        L, C, h = hex_oklch(c["rep"])
        extracted.append({"hex": c["rep"], "oklch": [round(L, 3), round(C, 3), round(h, 1)],
                          "weight_share": round(c["weight"] / total, 3)})
    return {"file": label, **extra, "ground": ground, "extracted": extracted}


def refine_remaster_hue(h):
    """Jewel calibration: acidic lemon yellow (88-118°) folds into amber-gold 72-82°, pastel grass green (136-164°)
    shifts +16° into teal-emerald 156-176°. Every other hue, including a deck's own violet, is kept."""
    h %= 360.0
    if 88.0 <= h <= 118.0:
        return 72.0 + (h - 88.0) / 30.0 * 10.0
    if 136.0 <= h <= 164.0:
        return min(176.0, max(156.0, h + 16.0))
    return h


def _synthesize(hues, k):
    """Fill up to k hues around the primary: +168° first, then +85° / +255°, skipping any within 28° of a taken hue."""
    hues = list(hues)
    for offset in (168, 85, 255, 40, 125, 210, 300):
        if len(hues) >= k:
            break
        h = (hues[0] + offset) % 360
        if all(hue_gap(h, x) > CLUSTER_GAP for x in hues):
            hues.append(h)
    if len(hues) < k:
        raise ValueError(f"Could not synthesize {k} separable hues from {hues}")
    return hues


REMASTER = {
    "A": {"harmony": "remaster-architectural", "name_zh": "推荐 · 暖石深墨高管风", "chroma": .145,
          "summary_zh": "暖石灰底托白卡片，深墨压舱条稳住页眉，原稿语义色校准为珠宝色阶；保留原稿每种颜色的含义，只提升质感与对比。",
          "fixed": {"ground": "#F4F5F0", "surface": "#FFFFFF", "anchor_dark": "#0F172A", "anchor_ink": "#FFFFFF",
                    "recessed": "#EEF1F4", "recessed_line": "#94A3B8", "recessed_ink": "#475569"}},
    "B": {"harmony": "remaster-mineral", "name_zh": "清冷矿石研报风", "chroma": .108,
          "summary_zh": "主色相微染的冷灰纸底，同色相深矿石压舱，语义色降饱和；适合长篇研报与数据密集页。"},
    "C": {"harmony": "remaster-obsidian", "name_zh": "暗场路演旗舰风", "chroma": .145,
          "summary_zh": "黑曜石深底与浮起卡面，语义色提亮成发光色；适合屏幕路演与大屏现场，不适合打印。",
          "fixed": {"ground": "#0B1220", "surface": "#131C2E", "anchor_dark": "#060A12", "anchor_ink": "#F8FAFC",
                    "recessed": "#182338", "recessed_line": "#334155", "recessed_ink": "#CBD5E1"}},
    "C-print": {"harmony": "remaster-print", "name_zh": "脆白高反差打印风", "chroma": .145,
                "summary_zh": "纯白纸面，语义色压深到 5.5:1 以上，深墨页眉与浅灰退避槽保证黑白打印仍分得清层级。",
                "fixed": {"ground": "#FFFFFF", "surface": "#F8FAFC", "anchor_dark": "#0F172A", "anchor_ink": "#FFFFFF",
                          "recessed": "#F1F5F9", "recessed_line": "#64748B", "recessed_ink": "#334155"}},
}


PRINT_GRAY_STEPS = {2: .12, 3: .10, 4: .075}


def build_remaster_scheme(sid, base_hues, k, medium, h_primary):
    key = "C-print" if sid == "C" and medium in ("print", "projector") else sid
    spec = REMASTER[key]
    light = key != "C"
    if key == "B":
        recessed = oklch_hex(.942, .010, h_primary)
        paper_tint = oklch_hex(.968, .008, h_primary)
        ground_b, surface_b = ("#FFFFFF", paper_tint) if medium == "print" else (paper_tint, "#FFFFFF")
        layers = {"ground": ground_b, "surface": surface_b,
                  "anchor_dark": oklch_hex(.22, .024, h_primary), "anchor_ink": "#FFFFFF", "recessed": recessed,
                  "recessed_line": oklch_hex(.70, .018, h_primary),
                  "recessed_ink": oklch_hex(solve_lightness(h_primary, .02, [recessed], 4.8, True, .45), .02, h_primary)}
    else:
        layers = dict(spec["fixed"])
        if key == "A" and medium == "print":
            layers["ground"], layers["surface"] = "#FFFFFF", layers["ground"]
    ground, surface = layers["ground"], layers["surface"]
    grounds = [ground, surface]
    role_min = 5.5 if key == "C-print" else ROLE_MIN
    gray_step = PRINT_GRAY_STEPS[k] if medium == "print" else None
    roles = _roles(list(base_hues), [spec["chroma"]] * k, grounds, light, k, False, False, False,
                   role_min=role_min, fill_nudge=True, gray_step=gray_step)
    h_ink = hex_oklch(layers["anchor_dark"])[2] if key != "B" else h_primary
    if light:
        ink = oklch_hex(solve_lightness(h_ink, .02, grounds, INK_MIN, True, .4), .02, h_ink)
        muted = oklch_hex(solve_lightness(h_ink, .02, grounds, MUTED_MIN, True, .6), .02, h_ink)
        hairline = oklch_hex(hex_oklch(ground)[0] - .1, .012, h_ink)
    else:
        ink = oklch_hex(solve_lightness(h_ink, .012, grounds, INK_MIN, False, .9), .012, h_ink)
        muted = oklch_hex(solve_lightness(h_ink, .014, grounds, MUTED_MIN, False, .7), .014, h_ink)
        hairline = oklch_hex(hex_oklch(ground)[0] + .12, .02, h_ink)
    hues = []
    for i, (L, C, h, value) in enumerate(roles):
        vivid, vivid_ink, graphic = _vivid_and_graphic(h, C, grounds, light)
        lab_L, lab_C, lab_h = hex_oklch(value)
        hues.append({"role": f"c{i + 1}", "share": SHARES[k][i], "hex": value, "tint": _tint(h, ink, ground, light),
                     "on_fill": _on_fill(value), "vivid": vivid, "vivid_ink": vivid_ink, "graphic": graphic,
                     "contrast_on_ground": round(contrast(value, ground), 2),
                     "contrast_on_surface": round(contrast(value, surface), 2),
                     "oklch": [round(lab_L, 3), round(lab_C, 3), round(lab_h, 1)]})
    css = {"--p-ground": ground, "--p-bg": ground, "--p-surface": surface, "--p-ink": ink, "--p-muted": muted, "--p-line": hairline}
    css.update({f"--p-{x['role']}": x["hex"] for x in hues})
    css.update({f"--p-{x['role']}-tint": x["tint"] for x in hues})
    css.update({f"--p-{x['role']}-fill-ink": x["on_fill"] for x in hues})
    css.update({f"--p-{x['role']}-vivid": x["vivid"] for x in hues})
    css.update({f"--p-{x['role']}-vivid-ink": x["vivid_ink"] for x in hues})
    css.update({f"--p-{x['role']}-graphic": x["graphic"] for x in hues})
    css["--p-focal"] = hues[0]["hex"]
    css.update({f"--p-{name.replace('_', '-')}": layers[name] for name in
                ("anchor_dark", "anchor_ink", "recessed", "recessed_line", "recessed_ink")})
    css.update(_ui_tokens(css["--p-focal"], h_primary, light, medium))
    scheme = {"id": sid, "recommended": sid == "A", "k": k, "harmony": spec["harmony"], "name_zh": spec["name_zh"],
              "summary_zh": spec["summary_zh"], "ratio": RATIOS[k], "polarity": "light" if light else "dark",
              "ground": ground, "surface": surface, "ink": ink, "ink_muted": muted, "hairline": hairline,
              "focal": hues[0]["hex"], "hues": hues, **{name: layers[name] for name in
              ("anchor_dark", "anchor_ink", "recessed", "recessed_line", "recessed_ink")}, "css_vars": css}
    if k == 4:
        scheme["markers"] = MARKERS
    return scheme


def generate_remaster(from_path, axes=None, brief=None, k="auto", count=3, intent="", launch_fn=None, brand=None):
    """Remaster an existing deck, page, image or URL: keep its semantic hues (jewel-calibrated), rebuild the ground,
    surface, anchor and recessed layers as three architectural schemes. Emits palette_warnings on unbranded default violet."""
    axes = dict(axes or {})
    if not 1 <= count <= 3:
        raise ValueError("--count must be 1, 2 or 3 (schemes A, B, C)")
    if k not in ("auto", 2, 3, 4, "2", "3", "4"):
        raise ValueError("--k must be auto, 2, 3 or 4")
    source = extract_source_palette(from_path, launch_fn=launch_fn)
    extracted, name = source["extracted"], source["file"]
    if k == "auto":
        k = min(4, max(2, len(extracted)))
        basis = f"{len(extracted)} chromatic hue cluster(s) extracted from {name}"
    else:
        k = int(k)
        basis = f"set by --k (remastered from {name})"
    hues = [refine_remaster_hue(e["oklch"][2]) for e in extracted[:k]]
    if not hues:
        theme, offset, _ = seed_hue(f"{_text_of(intent, brief)}|k={k}", axes)
        hues = [unslop(theme["hue"] + offset)]
        basis += f"; no chromatic source hues found, so hues were synthesized from the {theme['id']} seed"
    if len(hues) < k:
        made = k - len(hues)
        hues = _synthesize(hues, k)
        basis += f"; {made} hue(s) synthesized harmonically from the primary (+168°, +85°, +255°)"
    h_primary = hues[0]
    medium = axes.get("medium")
    schemes = [build_remaster_scheme(sid, hues, k, medium, h_primary) for sid in ("A", "B", "C")[:count]]
    brief_dict = brief if isinstance(brief, dict) else {}
    brief_palette = brief_dict.get("palette") if isinstance(brief_dict.get("palette"), dict) else {}
    has_brand_anchor = bool(brand or brief_dict.get("brand") or brief_dict.get("anchor")
                            or brief_palette.get("anchor") or axes.get("brand"))
    palette_warnings = []
    if not has_brand_anchor and extracted:
        for i, e in enumerate(extracted[:k]):
            if default_violet(e["hex"]) or any(default_violet(s["hues"][i]["hex"]) for s in schemes if i < len(s["hues"])):
                palette_warnings.append(
                    f"D-default-violet: extracted hue {e['hex']} ({e['oklch'][2]:.1f}°) hits default_violet() without an "
                    f"explicit brand anchor (缺陷紫/模板紫风险；若非显式品牌色，建议改用 fresh 色盘或通过 --anchor 指定品牌主色)"
                )
    for msg in _vivid_drift_warnings(schemes):
        if msg not in palette_warnings:
            palette_warnings.append(msg)
    result = {"mode": "remaster", "source_palette": source, "k": k, "k_basis": basis, "h0": round(h_primary, 1),
              "medium": medium, "brief_hint": {"palette_k": k}, "schemes": schemes}
    if palette_warnings:
        result["palette_warnings"] = palette_warnings
    return result


# ---------------------------------------------------------------- offline swatch
def _chart(s):
    """Bars, line and focal dot all paint through --p-* variables, so swapping the variables recolours the chart.
    With four series every bar carries its own series marker (● ▲ ■ ◆) directly above it."""
    hues, k = s["hues"], s["k"]
    bars, w, base = [], 22, 132
    values = [(48, 62, 34, 55), (68, 39, 58, 29), (33, 75, 46, 64)]
    for g in range(3):
        for i, x in enumerate(hues):
            height, left, role = values[g][i], 18 + g * 118 + i * (w + 4), x["role"]
            bars.append(f'<rect data-series="{role}" x="{left}" y="{base - height}" width="{w}" height="{height}" '
                        f'rx="2" style="fill:var(--p-{role})"/>')
            if k == 4:
                bars.append(f'<text data-series="{role}" x="{left + w / 2:g}" y="{base - height - 4}" font-size="11" '
                            f'text-anchor="middle" style="fill:var(--p-{role})">{s["markers"][i]}</text>')
    line_y = (19, 30, 14, 24, 11)
    pts = " ".join(f"{30 + i * 74},{y}" for i, y in enumerate(line_y))
    return (f'<svg viewBox="0 0 380 150" width="380" height="150" role="img" aria-label="多系列柱线预览">'
            f'<line x1="10" y1="{base}" x2="370" y2="{base}" style="stroke:var(--p-line)"/>{"".join(bars)}'
            f'<polyline points="{pts}" fill="none" stroke-width="2" style="stroke:var(--p-ink)"/>'
            f'<circle class="focal" cx="326" cy="{line_y[-1]}" r="5" stroke-width="2" '
            f'style="fill:var(--p-focal);stroke:var(--p-surface)"/></svg>')


def _source_block(source):
    chips = "".join(f'<li><i style="background:{e["hex"]}"></i><code>{e["hex"]}</code>'
                    f'<small>占比 {round(e["weight_share"] * 100)}%</small></li>' for e in source["extracted"])
    chips = chips or "<li><small>原稿没有彩色，色相按主题合成</small></li>"
    return (f'<section class="source"><h2>原稿提取色（Source Baseline）</h2>'
            f'<p>{html.escape(source["file"])}：下列语义色已校准为珠宝色阶，A/B/C 保留其含义，只重建底、卡面、压舱与退避层。</p>'
            f'<ul class="chips srcchips"><li><i style="background:{source["ground"]};border:1px solid #8A8F99"></i><b>原底</b>'
            f'<code>{source["ground"]}</code></li>{chips}</ul></section>')


REMASTER_CSS = """.source{{max-width:{width}px;margin:8px auto 0;padding:16px 24px;background:#F6F7F8;border:1px solid #B8BCC4;border-radius:12px}}
.source h2{{margin:0 0 4px;font-size:17px}}.source p{{margin:0 0 10px;color:#4A4F59}}.srcchips{{display:flex;flex-wrap:wrap;gap:8px 28px}}
.arch{{background:var(--p-ground);margin:4px 0 12px}}
.anchor{{margin:0;padding:8px 14px;background:var(--p-anchor-dark);color:var(--p-anchor-ink);font-weight:600;border-radius:7px 7px 0 0}}
.float{{background:var(--p-surface);padding:10px 14px;border-bottom:2px solid var(--p-line)}}.float p{{margin:0}}
.badge{{font-size:12px;padding:2px 8px;border-radius:99px;font-weight:600}}
.slot{{font-size:12px;padding:2px 8px;border-radius:99px;background:var(--p-recessed);color:var(--p-recessed-ink);border:1px dashed var(--p-recessed-line)}}
"""


def swatch_html(result, intent=""):
    remaster = result.get("mode") == "remaster"
    panels = []
    for s in result["schemes"]:
        style = ";".join(f"{k}:{v}" for k, v in s["css_vars"].items())
        ratio = "".join(f'<span style="flex:{x["share"]};background:var(--p-{x["role"]})"></span>' for x in s["hues"])
        chips = "".join(
            f'<li><i style="background:var(--p-{x["role"]})"></i><b>{s["markers"][i] + " " if s["k"] == 4 else ""}'
            f'{x["role"]}</b><code>{x["hex"]}</code><small>对底 {x["contrast_on_ground"]}:1</small>'
            f'<i class="sub" title="vivid {x["vivid"]}" style="background:var(--p-{x["role"]}-vivid)"></i><small>大面积</small>'
            f'<i class="sub" title="graphic {x["graphic"]}" style="background:var(--p-{x["role"]}-graphic)"></i><small>图形</small></li>'
            for i, x in enumerate(s["hues"]))
        base = "".join(f'<li><i style="background:var({var});border:1px solid var(--p-line)"></i><b>{label}</b>'
                       f'<code>{s[key]}</code></li>' for key, var, label in
                       (("ground", "--p-ground", "底"), ("surface", "--p-surface", "卡片"), ("ink", "--p-ink", "正文"),
                        ("ink_muted", "--p-muted", "注释")))
        focal = next(x for x in s["hues"] if x["hex"] == s["focal"])
        pick = '<p class="pick">推荐先试这一套。</p>' if s["recommended"] else ""
        preview_id = f"ui-preview-{s['id']}"
        arch = ""
        if remaster:
            base += "".join(f'<li><i style="background:var({var});border:1px solid var(--p-line)"></i><b>{label}</b>'
                            f'<code>{s[key]}</code></li>' for key, var, label in
                            (("anchor_dark", "--p-anchor-dark", "压舱色"), ("recessed", "--p-recessed", "退避槽")))
            badges = "".join(f'<span class="badge" style="background:var(--p-{x["role"]});'
                             f'color:var(--p-{x["role"]}-fill-ink)">{x["role"]}</span>' for x in s["hues"][:2])
            arch = (f'<div class="arch"><p class="anchor">压舱页眉：本页结论</p>'
                    f'<div class="float"><p>浮起卡面承载正文与数据</p><div class="tags">{badges}'
                    f'<span class="slot">退避槽：待补数据</span></div></div></div>')
        panels.append(f"""<section class="plan" style="{style}">
<h2>方案 {s['id']}：{html.escape(s['name_zh'])}</h2>{pick}
<p class="sum">{html.escape(s['summary_zh'])}</p>
<div class="ratio" title="面积比例 {s['ratio']}">{ratio}</div><p class="note">面积 {s['ratio']}，{s['k']} 色，{s['harmony']}</p>
<ul class="chips huechips">{chips}</ul><ul class="chips base">{base}</ul>{arch}
<div class="sample mini-ui"><h3>季度结论：两条路径的差距在收窄</h3>
<p>正文用 ink 色排在卡片表面上，检查长段落是否舒适；颜色只负责区分对象，结论仍由文字和位置说清楚。</p>
<div class="ui-actions" role="group" aria-label="按钮状态">
<button type="button" popovertarget="{preview_id}">主操作</button>
<button type="button" class="hover-preview" popovertarget="{preview_id}">悬停态</button>
<button type="button" disabled>禁用态</button>
</div>
<p class="ui-hint" popover id="{preview_id}">按 Tab 查看焦点，按住按钮查看按下态，按 Esc 关闭提示。</p>
{_chart(s)}<div class="tags"><span class="tag">已核实</span><span class="tag pending">待补证</span>
<span class="tag focal" style="background:var(--p-focal);color:var(--p-{focal['role']}-fill-ink)">焦点</span></div>
<p class="muted">注释色示例：数据截至最近一期，未核实项单独列出。</p></div></section>""")
    count = len(result["schemes"])
    letters = "/".join(s["id"] for s in result["schemes"])
    extra = REMASTER_CSS.format(width=count * 452 - 16) if remaster else ""
    source = _source_block(result["source_palette"]) if remaster else ""
    warn_block = "".join(f'<p>{html.escape(w)}</p>' for w in result.get("palette_warnings") or ())
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Prism 色系 {letters}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#E7E8EA;color:#15171C;
font:15px/1.6 -apple-system,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC",sans-serif}}
header{{max-width:{count * 452 + 16}px;margin:0 auto;padding:28px 24px 8px}}header h1{{margin:0;font-size:22px}}
header p{{margin:4px 0 0;color:#4A4F59}}
.row{{display:grid;grid-template-columns:repeat({count},436px);gap:16px;justify-content:center;padding:16px 24px 40px;overflow-x:auto}}
.plan{{background:var(--p-ground);color:var(--p-ink);border-top:1px solid var(--p-line);border-radius:12px;padding:24px}}
.plan h2{{margin:0;font-size:19px}}.pick{{margin:4px 0 0;font-size:13px;font-weight:600}}
.sum{{margin:8px 0 14px;color:var(--p-muted)}}.note{{margin:6px 0 12px;font-size:13px;color:var(--p-muted)}}
.ratio{{display:flex;height:14px;border-radius:7px;overflow:hidden}}
.chips{{list-style:none;margin:0 0 10px;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:6px 12px}}
.huechips{{grid-template-columns:1fr}}
.chips li{{display:flex;align-items:center;gap:6px;font-size:13px;white-space:nowrap}}.chips i{{width:22px;height:22px;border-radius:5px;flex:none}}
.chips i.sub{{width:14px;height:14px;border-radius:3px;border:1px solid var(--p-line)}}
.chips code{{font:12px ui-monospace,Menlo,Consolas,monospace}}.chips small{{color:var(--p-muted)}}
.sample{{background:var(--p-surface);border:1px solid var(--p-line);border-radius:8px;box-shadow:var(--p-shadow-md);
margin-top:14px;padding:16px 16px 4px}}
.sample h3{{margin:0 0 6px;font-size:17px}}.sample p{{margin:0 0 10px}}.sample svg{{display:block;max-width:100%;height:auto}}
.ui-actions{{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}}
.mini-ui button{{border:0;border-radius:6px;padding:6px 12px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;
background:var(--p-action);color:var(--p-action-ink)}}
.mini-ui button:hover,.mini-ui .hover-preview{{background:var(--p-action-hover)}}
.mini-ui button:active{{background:var(--p-action-active)}}
.mini-ui button:focus-visible{{outline:3px solid var(--p-focus-ring);outline-offset:2px}}
.mini-ui button:disabled{{background:var(--p-disabled-bg);color:var(--p-disabled-ink);cursor:default}}
.sample .ui-hint{{max-width:32ch;margin:auto;padding:12px 16px;color:var(--p-ink);background:var(--p-surface);
border:1px solid var(--p-line);border-radius:8px;box-shadow:var(--p-shadow-sm)}}
.tags{{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}}
.tag{{font-size:12px;padding:2px 8px;border-radius:99px;color:var(--p-ink);border:1px solid var(--p-ink)}}
.tag.pending{{border-style:dashed;color:var(--p-muted);border-color:var(--p-muted)}}.tag.focal{{border-color:transparent}}
.muted{{color:var(--p-muted);font-size:13px}}
{extra}</style></head><body><header><h1>选一套色系：回复 {letters}</h1>
<p>{html.escape(intent) or "未提供主题"} · 每套都已过 WCAG 对比度、灰度阶与红绿色盲检查；页面只需替换 --p-* 变量即可切换。</p>{warn_block}</header>
{source}<div class="row">{"".join(panels)}</div></body></html>
"""


# ---------------------------------------------------------------- CLI
def add_parsers(subs):
    p = subs.add_parser("palette", help="Generate A/B/C multi-hue palettes solved for contrast and colour vision")
    p.add_argument("--brief", type=Path, help="JSON brief; reader.action, axes and comparison lists inform the palette")
    p.add_argument("--axes", help="comma list of axis=value, e.g. audience=exec,task=decide,medium=print")
    p.add_argument("--intent", default="", help="topic text used to seed the hue and infer k")
    p.add_argument("--k", default="auto", choices=("auto", "2", "3", "4"))
    p.add_argument("--count", type=int, default=3, help="schemes to return: 1-3 (A, B, C)")
    p.add_argument("--anchor", metavar="#HEX", help="brand colour whose OKLCH hue seeds every scheme")
    p.add_argument("--from", dest="from_path", type=str, metavar="SOURCE",
                   help="existing .pptx, .html, image (.png/.jpg/.jpeg/.webp) or http(s) URL whose hues are remastered into A/B/C schemes")
    p.add_argument("--swatch", type=Path, metavar="FILE.html", help="write an offline side-by-side preview")
    p.add_argument("--out", type=Path)


def command(args, brief, axes, recent, launch_fn=None):
    if args.from_path is not None:
        if args.anchor is not None:
            raise ValueError("--from and --anchor are exclusive: --from keeps the source deck's own hues")
        result = generate_remaster(args.from_path, axes=axes, brief=brief, k=args.k, count=args.count,
                                   intent=args.intent, launch_fn=launch_fn, brand=getattr(args, "brand", None))
        title = args.intent or result["source_palette"]["file"]
    else:
        result = generate(args.intent, axes, brief, args.k, args.count, args.anchor, recent)
        title = args.intent
    if args.swatch is not None:
        args.swatch.write_text(swatch_html(result, title), encoding="utf-8")
        result["swatch"] = str(args.swatch.resolve())
    return result
