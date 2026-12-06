"""Dynamic OKLCH multi-hue palettes, solved for WCAG, grayscale and colour-vision separation.

`prism.py palette` seeds a hue from the material, repels recent ledger hues and returns
three schemes (A light counterpoint, B tinted paper, C stage contrast) with paste-ready CSS variables.
Standard library only; `--from` on a .pptx lazily imports python-pptx.
"""
import colorsys
import hashlib
import html
import importlib.util
import math
import re
from pathlib import Path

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
def _roles(hues, chromas, grounds, light, k, avoid_slop, paper_guard, violet_guard, role_min=ROLE_MIN, fill_nudge=False):
    """Solve each role's lightness for contrast and grayscale order; rotate a hue until the roles are CVD-separable,
    clear of the warm-paper/terracotta default on every light ground, and (unbranded) not default violet as final hex."""
    hues = [unslop(h) if avoid_slop else h % 360 for h in hues]
    ledger = _sibling("prism_ledger") if paper_guard else None
    for _ in range(80):
        step = GRAY_STEP + .006 if k <= 3 else .045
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
            rotate = next((i for i, value in enumerate(hexes) if default_violet(value)), None)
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


def build_scheme(sid, harmony, h0, k, medium, avoid_slop, digest, theme_name):
    stage_dark = sid == "C" and medium not in ("print", "projector")
    light = not stage_dark
    if sid == "A":
        white_first = digest[4] % 2 == 0
        ground, surface = ("#FFFFFF", "#F8F9FA") if white_first else ("#F8F9FA", "#FFFFFF")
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
    hues = []
    for i, (L, C, h, value) in enumerate(roles):
        tint = _tint(h, ink, ground, light)
        lab_L, lab_C, lab_h = hex_oklch(value)
        hues.append({"role": f"c{i + 1}", "share": SHARES[k][i], "hex": value, "tint": tint, "on_fill": _on_fill(value),
                     "contrast_on_ground": round(contrast(value, ground), 2),
                     "contrast_on_surface": round(contrast(value, surface), 2),
                     "oklch": [round(lab_L, 3), round(lab_C, 3), round(lab_h, 1)]})
    css = {"--p-ground": ground, "--p-surface": surface, "--p-ink": ink, "--p-muted": muted, "--p-line": hairline}
    css.update({f"--p-{x['role']}": x["hex"] for x in hues})
    css.update({f"--p-{x['role']}-tint": x["tint"] for x in hues})
    css.update({f"--p-{x['role']}-fill-ink": x["on_fill"] for x in hues})
    css["--p-focal"] = hues[focal_index]["hex"]
    if avoid_slop:
        stray = [v for v in css.values() if default_violet(v)]
        if stray:
            raise ValueError(f"Generated colour {stray[0]} reads as default violet; pass a different --anchor or --intent.")
    scheme = {"id": sid, "recommended": sid == "A", "k": k, "harmony": harmony,
              "name_zh": f"{name} · {theme_name}", "summary_zh": summary, "ratio": RATIOS[k],
              "polarity": "light" if light else "dark", "ground": ground, "surface": surface, "ink": ink,
              "ink_muted": muted, "hairline": hairline, "focal": hues[focal_index]["hex"], "hues": hues, "css_vars": css}
    if k == 4:
        scheme["markers"] = MARKERS
    return scheme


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
    schemes = [build_scheme(sid, harmony, h0, k, medium, not branded, digest, theme_name) for sid, harmony in plan]
    return {"mode": "fresh", "k": k, "k_basis": basis, "h0": round(h0, 1), "seed": seed, "medium": medium, "ledger": ledger_info,
            "brief_hint": {"palette_k": k}, "schemes": schemes}


# ---------------------------------------------------------------- remaster (--from)
SOURCE_SUFFIXES = (".pptx", ".html", ".htm")
NEUTRAL_C = .035
CLUSTER_GAP = 28.0
CSS_COLOR = re.compile(r"#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})(?![0-9A-Fa-f])|"
                       r"\brgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", re.I)
CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
GROUND_SELECTOR = re.compile(r"(?:^|[\s,>+~])(?:html|body|:root)(?![\w-])", re.I)


def _source_path(path):
    path = Path(path)
    if not path.exists():
        raise ValueError(f"--from file not found: {path}")
    if path.suffix.lower() not in SOURCE_SUFFIXES:
        raise ValueError(f"--from expects .pptx, .html or .htm, got {path.suffix or 'no suffix'!r}")
    return path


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


def extract_source_palette(path):
    """Semantic hues of an existing deck or page: chromatic colours (OKLCH C >= .035) clustered by hue within 28°,
    ranked by area-weighted use, top 1-4, plus the neutral ground they sit on."""
    path = _source_path(path)
    if path.suffix.lower() == ".pptx":
        samples, grounds = _pptx_samples(path)
    else:
        found = _html_samples(path.read_text(encoding="utf-8", errors="replace"))
        samples = [(value, weight) for value, weight, _, _ in found]
        grounds = {}
        for value, weight, is_bg, root in found:
            if is_bg and _neutral(value):
                grounds[value] = grounds.get(value, 0) + weight + (100 if root else 0)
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
    return {"file": path.name, "ground": ground, "extracted": extracted}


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


def build_remaster_scheme(sid, base_hues, k, medium, h_primary):
    key = "C-print" if sid == "C" and medium == "print" else sid
    spec = REMASTER[key]
    light = key != "C"
    if key == "B":
        recessed = oklch_hex(.942, .010, h_primary)
        layers = {"ground": oklch_hex(.968, .008, h_primary), "surface": "#FFFFFF",
                  "anchor_dark": oklch_hex(.22, .024, h_primary), "anchor_ink": "#FFFFFF", "recessed": recessed,
                  "recessed_line": oklch_hex(.70, .018, h_primary),
                  "recessed_ink": oklch_hex(solve_lightness(h_primary, .02, [recessed], 4.8, True, .45), .02, h_primary)}
    else:
        layers = dict(spec["fixed"])
    ground, surface = layers["ground"], layers["surface"]
    grounds = [ground, surface]
    role_min = 5.5 if key == "C-print" else ROLE_MIN
    roles = _roles(list(base_hues), [spec["chroma"]] * k, grounds, light, k, False, False, False,
                   role_min=role_min, fill_nudge=True)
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
        lab_L, lab_C, lab_h = hex_oklch(value)
        hues.append({"role": f"c{i + 1}", "share": SHARES[k][i], "hex": value, "tint": _tint(h, ink, ground, light),
                     "on_fill": _on_fill(value), "contrast_on_ground": round(contrast(value, ground), 2),
                     "contrast_on_surface": round(contrast(value, surface), 2),
                     "oklch": [round(lab_L, 3), round(lab_C, 3), round(lab_h, 1)]})
    css = {"--p-ground": ground, "--p-surface": surface, "--p-ink": ink, "--p-muted": muted, "--p-line": hairline}
    css.update({f"--p-{x['role']}": x["hex"] for x in hues})
    css.update({f"--p-{x['role']}-tint": x["tint"] for x in hues})
    css.update({f"--p-{x['role']}-fill-ink": x["on_fill"] for x in hues})
    css["--p-focal"] = hues[0]["hex"]
    css.update({f"--p-{name.replace('_', '-')}": layers[name] for name in
                ("anchor_dark", "anchor_ink", "recessed", "recessed_line", "recessed_ink")})
    scheme = {"id": sid, "recommended": sid == "A", "k": k, "harmony": spec["harmony"], "name_zh": spec["name_zh"],
              "summary_zh": spec["summary_zh"], "ratio": RATIOS[k], "polarity": "light" if light else "dark",
              "ground": ground, "surface": surface, "ink": ink, "ink_muted": muted, "hairline": hairline,
              "focal": hues[0]["hex"], "hues": hues, **{name: layers[name] for name in
              ("anchor_dark", "anchor_ink", "recessed", "recessed_line", "recessed_ink")}, "css_vars": css}
    if k == 4:
        scheme["markers"] = MARKERS
    return scheme


def generate_remaster(from_path, axes=None, brief=None, k="auto", count=3, intent=""):
    """Remaster an existing deck or page: keep its semantic hues (jewel-calibrated), rebuild the ground, surface,
    anchor and recessed layers as three architectural schemes. No violet or ledger repulsion: the hues are the user's."""
    axes = dict(axes or {})
    if not 1 <= count <= 3:
        raise ValueError("--count must be 1, 2 or 3 (schemes A, B, C)")
    if k not in ("auto", 2, 3, 4, "2", "3", "4"):
        raise ValueError("--k must be auto, 2, 3 or 4")
    source = extract_source_palette(from_path)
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
    return {"mode": "remaster", "source_palette": source, "k": k, "k_basis": basis, "h0": round(h_primary, 1),
            "medium": medium, "brief_hint": {"palette_k": k}, "schemes": schemes}


# ---------------------------------------------------------------- offline swatch
def _chart(s):
    """Bars, line and focal dot all paint through --p-* variables, so swapping the variables recolours the chart.
    With four series every bar carries its own series marker (● ▲ ■ ◆) directly above it."""
    hues, k = s["hues"], s["k"]
    bars, w, base = [], 22, 132
    values = [(58, 74, 41, 66), (82, 47, 69, 35), (39, 90, 55, 77)]
    for g in range(3):
        for i, x in enumerate(hues):
            height, left, role = values[g][i], 18 + g * 118 + i * (w + 4), x["role"]
            bars.append(f'<rect data-series="{role}" x="{left}" y="{base - height}" width="{w}" height="{height}" '
                        f'rx="2" style="fill:var(--p-{role})"/>')
            if k == 4:
                bars.append(f'<text data-series="{role}" x="{left + w / 2:g}" y="{base - height - 4}" font-size="11" '
                            f'text-anchor="middle" style="fill:var(--p-{role})">{s["markers"][i]}</text>')
    pts = " ".join(f"{30 + i * 74},{base - v}" for i, v in enumerate((96, 72, 104, 88, 118)))
    return (f'<svg viewBox="0 0 380 150" width="380" height="150" role="img" aria-label="多系列柱线预览">'
            f'<line x1="10" y1="{base}" x2="370" y2="{base}" style="stroke:var(--p-line)"/>{"".join(bars)}'
            f'<polyline points="{pts}" fill="none" stroke-width="2" style="stroke:var(--p-ink)"/>'
            f'<circle class="focal" cx="326" cy="{base - 118}" r="5" stroke-width="2" '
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
            f'{x["role"]}</b><code>{x["hex"]}</code><small>对底 {x["contrast_on_ground"]}:1</small></li>'
            for i, x in enumerate(s["hues"]))
        base = "".join(f'<li><i style="background:var({var});border:1px solid var(--p-line)"></i><b>{label}</b>'
                       f'<code>{s[key]}</code></li>' for key, var, label in
                       (("ground", "--p-ground", "底"), ("surface", "--p-surface", "卡片"), ("ink", "--p-ink", "正文"),
                        ("ink_muted", "--p-muted", "注释")))
        focal = next(x for x in s["hues"] if x["hex"] == s["focal"])
        pick = '<p class="pick">推荐先试这一套。</p>' if s["recommended"] else ""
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
<ul class="chips">{chips}</ul><ul class="chips base">{base}</ul>{arch}
<div class="sample"><h3>季度结论：两条路径的差距在收窄</h3>
<p>正文用 ink 色排在卡片表面上，检查长段落是否舒适；颜色只负责区分对象，结论仍由文字和位置说清楚。</p>
{_chart(s)}<div class="tags"><span class="tag">已核实</span><span class="tag pending">待补证</span>
<span class="tag focal" style="background:var(--p-focal);color:var(--p-{focal['role']}-fill-ink)">焦点</span></div>
<p class="muted">注释色示例：数据截至最近一期，未核实项单独列出。</p></div></section>""")
    count = len(result["schemes"])
    letters = "/".join(s["id"] for s in result["schemes"])
    extra = REMASTER_CSS.format(width=count * 452 - 16) if remaster else ""
    source = _source_block(result["source_palette"]) if remaster else ""
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Prism 色系 {letters}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#E7E8EA;color:#15171C;
font:15px/1.6 -apple-system,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC",sans-serif}}
header{{max-width:{count * 452 + 16}px;margin:0 auto;padding:28px 24px 8px}}header h1{{margin:0;font-size:22px}}
header p{{margin:4px 0 0;color:#4A4F59}}
.row{{display:grid;grid-template-columns:repeat({count},436px);gap:16px;justify-content:center;padding:16px 24px 40px;overflow-x:auto}}
.plan{{background:var(--p-ground);color:var(--p-ink);border:1px solid var(--p-line);border-radius:12px;padding:24px}}
.plan h2{{margin:0;font-size:19px}}.pick{{margin:4px 0 0;font-size:13px;font-weight:600}}
.sum{{margin:8px 0 14px;color:var(--p-muted)}}.note{{margin:6px 0 12px;font-size:13px;color:var(--p-muted)}}
.ratio{{display:flex;height:14px;border-radius:7px;overflow:hidden}}
.chips{{list-style:none;margin:0 0 10px;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:6px 12px}}
.chips li{{display:flex;align-items:center;gap:6px;font-size:13px;white-space:nowrap}}.chips i{{width:22px;height:22px;border-radius:5px;flex:none}}
.chips code{{font:12px ui-monospace,Menlo,Consolas,monospace}}.chips small{{color:var(--p-muted)}}
.sample{{background:var(--p-surface);border-top:1px solid var(--p-line);margin-top:14px;padding:16px 16px 4px}}
.sample h3{{margin:0 0 6px;font-size:17px}}.sample p{{margin:0 0 10px}}.sample svg{{display:block;max-width:100%;height:auto}}
.tags{{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}}
.tag{{font-size:12px;padding:2px 8px;border-radius:99px;color:var(--p-ink);border:1px solid var(--p-ink)}}
.tag.pending{{border-style:dashed;color:var(--p-muted);border-color:var(--p-muted)}}.tag.focal{{border-color:transparent}}
.muted{{color:var(--p-muted);font-size:13px}}
{extra}</style></head><body><header><h1>选一套色系：回复 {letters}</h1>
<p>{html.escape(intent) or "未提供主题"} · 每套都已过 WCAG 对比度、灰度阶与红绿色盲检查；页面只需替换 --p-* 变量即可切换。</p></header>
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
    p.add_argument("--from", dest="from_path", type=Path, metavar="FILE",
                   help="existing .pptx or .html whose semantic hues are extracted and remastered into A/B/C architectural schemes")
    p.add_argument("--swatch", type=Path, metavar="FILE.html", help="write an offline side-by-side preview")
    p.add_argument("--out", type=Path)


def command(args, brief, axes, recent):
    if args.from_path is not None:
        if args.anchor is not None:
            raise ValueError("--from and --anchor are exclusive: --from keeps the source deck's own hues")
        result = generate_remaster(args.from_path, axes=axes, brief=brief, k=args.k, count=args.count, intent=args.intent)
        title = args.intent or result["source_palette"]["file"]
    else:
        result = generate(args.intent, axes, brief, args.k, args.count, args.anchor, recent)
        title = args.intent
    if args.swatch is not None:
        args.swatch.write_text(swatch_html(result, title), encoding="utf-8")
        result["swatch"] = str(args.swatch.resolve())
    return result
