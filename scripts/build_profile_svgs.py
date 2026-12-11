#!/usr/bin/env python3
"""Profile figure generator + fact refresher for both READMEs.

Caliber rule (structural, do not weaken): every number a visitor could check is
collected at the anonymous / public caliber — the contributions page as a
logged-out visitor sees it, `is:public` search, public REST endpoints. The
GITHUB_TOKEN is used only for API quota, never to widen the caliber. Draft
releases are excluded: they are invisible to an anonymous visitor but visible
to a push-capable token, so counting them would make a local run and a CI run
disagree.

Private-limited figures (public/private splits) are hand-written in the READMEs
with as-of dates and are never touched here.

Motion rule (see docs/motion-constraints.md): animations are one-shot entrances
only. Default state == final state (`animation … both` with explicit 0%/100%
opacity:0 keyframes; base rules carry opacity:0), wrapped in
`@media (prefers-reduced-motion:no-preference)` — static is the default, motion
is the progressive enhancement. No loops, ever.

Substitution rule: the READMEs are the pipeline's only state store, so every
marker must SURVIVE its own substitution. Regions are delimited comment pairs
(`<!-- DATA:k -->…<!-- /DATA:k -->`, `<!-- FIG:k -->…<!-- /FIG:k -->`) whose
delimiters are rewritten back verbatim, and `substitute()` is asserted to be a
fixed point. A bare consumable token is what silently killed the v4 refresh.

Marker direction: markers found in the READMEs must be derivable (FACT_KEYS /
FIG_SPEC), and the two files must carry the identical marker set in the
identical order. Deliberately NOT the reverse — a derivable fact nobody
references is fine, so deleting a content block from both READMEs needs no
change here.

Stdlib only. On any inconsistency: exit 1 WITHOUT writing anything —
stale-but-true beats fresh-but-wrong.

Usage:
  build_profile_svgs.py           collect, validate, write
  build_profile_svgs.py --check   collect, validate, diff against disk, write nothing
  build_profile_svgs.py --lint    marker/parity audit only, zero network calls
"""

import difflib
import json
import html
import math
import pathlib
import re
import ssl
import statistics
import subprocess
import sys
import urllib.request
import xml.dom.minidom
from collections import Counter
from datetime import datetime, timedelta, timezone

try:  # prefer certifi when present (GitHub runners ship it); else system store
    import certifi

    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()

USER = "ThreeFish-AI"
TZ = timezone(timedelta(hours=8))
EN, ZH = "README.md", "docs/i18n/zh-CN/README.md"
README_FILES = [EN, ZH]
ACC_REPO = "analysis_claude_code"
TRUNK = "negentropy"  # the repo the archived ones graduated into; accented throughout
MIN_SOURCE_COMMITS = 10  # "source repository" = non-fork repo with >= N commits authored by USER
FIRST_YEAR = 2016
RHYTHM_ORIGIN = 4  # hour axis starts at 04:00 so the night block stays contiguous
HOUR_ORDER = [(RHYTHM_ORIGIN + k) % 24 for k in range(24)]
DIFY_OWNER = "langgenius"  # the one upstream ecosystem the READMEs name by hand
CONVENTIONAL = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([^)]*\))?(!)?:\s*\S"
)

# Every fact the READMEs may reference. Lint audits markers against this with
# zero network calls; the collector must produce exactly this set (see the
# FACT_KEYS closure guard) so contract and derivation can never drift.
# Declaring a fact nobody references is deliberately fine — that is what makes
# deleting a content block from both READMEs a markdown-only edit.
FACT_KEYS = frozenset({
    "asof", "cur_year", "cur_total",
    "commits_total", "src_repos", "streak", "conv_pct",
    "peak_h", "peak_x", "peak_n", "peak_pct",
    "pub_prs", "neg_pr", "neg_median", "pct_hour",
    "own_stars", "acc_stars", "total_stars",
    "rel_total", "rel_repos",
    "ext_prs", "ext_merged", "ext_dify", "ext_first", "ext_last",
    "archived_n", "archived_names",
    # v5 figures
    "pc_cell", "pc_val", "pc_empty", "wknd_pct",
    "win_from", "win_to", "win_days", "win_months",
    "p90", "lat_max", "pr_closed", "pr_unmerged",
    "top_type", "top_type_pct", "nonconf_pct", "nonconf_n",
    "lang_top", "lang_top_pct", "lang_naive", "lang_naive_pct",
    "rel_last_name", "rel_last_tag",
    "streak_from", "streak_to", "active_days", "active_pct",
    # The rug is a rolling 400-day window, so its bracket is a WINDOWED record
    # and needs its own facts: the all-time streak above will eventually age out
    # of the window and stop being the run the figure marks.
    "rug_streak", "rug_streak_from", "rug_streak_to",
    "wd_days", "we_days", "we_peak_h",
    # v5 content modules (per-project sub-lines)
    "neg_commits", "rel_cp", "rel_hg", "rel_gmab",
})

# Figure key -> (filename, rendered width). Also the assets-closure contract:
# an SVG in assets/ that this script did not render aborts the run, so the
# workflow can safely `git add -A assets`.
FIG_SPEC = {
    "growth": ("growth.svg", 420),
    "punchcard": ("punchcard.svg", 420),
    "ground": ("ground.svg", 420),
    "tongues": ("tongues.svg", 420),
}

# The zh README is read outside its own repo (it renders on the profile via the
# EN file's siblings), so it must reference figures absolutely.
SRC_PREFIX = {
    EN: "assets/",
    ZH: f"https://raw.githubusercontent.com/{USER}/threefish-ai/master/assets/",
}

MARKER = re.compile(r"<!-- (/?)(DATA|FIG):([a-z0-9_]+) -->")


def die(msg):
    print(f"ABORT: {msg}", file=sys.stderr)
    sys.exit(1)


# -------------------------------------------------------------- markers ----
def scan_markers(text, f):
    """Ordered [(kind, key)] of the regions in one file, with well-formedness
    guards. Runs on the text as it came off disk, BEFORE any substitution, so a
    generated region can never satisfy the audit on markers it introduced."""
    order, opened = [], None
    for slash, kind, key in MARKER.findall(text):
        known = FACT_KEYS if kind == "DATA" else set(FIG_SPEC)
        if key not in known:
            die(f"{f}: <!-- {kind}:{key} --> is not derivable — "
                "value would rot unrefreshed, refusing")
        if slash:
            if opened != (kind, key):
                die(f"{f}: <!-- /{kind}:{key} --> does not close {opened} — "
                    "malformed region, refusing")
            opened = None
        else:
            if opened is not None:
                die(f"{f}: <!-- {kind}:{key} --> opened inside {opened} — "
                    "nested region, refusing")
            opened = (kind, key)
            order.append((kind, key))
    if opened is not None:
        die(f"{f}: unclosed region {opened} — malformed region, refusing")
    return order


def audit_parity(orders):
    """The two READMEs must carry the identical marker sequence. Asserts a
    NON-ZERO count first: two empty streams compare equal, which is exactly how
    the consumed-alt-token bug stayed invisible to a naive diff."""
    a, b = orders[EN], orders[ZH]
    if not a:
        die(f"{EN}: no refreshable regions found — the contract is empty, refusing")
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            die(f"region {i} differs: {EN} has {x[0]}:{x[1]}, {ZH} has {y[0]}:{y[1]}"
                " — bilingual drift, refusing")
    if len(a) != len(b):
        long_f, extra = (EN, a[len(b):]) if len(a) > len(b) else (ZH, b[len(a):])
        die(f"{long_f} has {len(extra)} extra region(s) "
            f"{[f'{k}:{v}' for k, v in extra]} — bilingual drift, refusing")


def audit_assets():
    """Keeps the script the single source of truth for assets/, so the workflow
    can safely `git add -A assets`. Any extension: the guard's surface must be
    at least as wide as `git add -A`'s."""
    rendered = {fname for fname, _ in FIG_SPEC.values()}
    stray = sorted(p.name for p in pathlib.Path("assets").iterdir()
                   if p.is_file() and p.name not in rendered)
    if stray:
        die(f"assets/ contains ungenerated file(s) {stray} — "
            "'git add -A assets' would commit them, refusing")


def read_readmes():
    texts = {}
    for f in README_FILES:
        p = pathlib.Path(f)
        if not p.is_file():
            die(f"{f} not found — run this script from the repository root")
        texts[f] = p.read_text(encoding="utf-8")
    return texts


def substitute(text, f, facts, alts):
    """Rewrite every region body while rewriting its delimiters back verbatim.

    Idempotent by construction: each pass rebuilds the body from `facts`/`alts`,
    never from the previous output, so escaping cannot compound. The `\\2`
    backreference forces the closing marker to name the same key as the open.
    """
    text = re.sub(
        r"(<!-- DATA:([a-z0-9_]+) -->).*?(<!-- /DATA:\2 -->)",
        lambda m: f"{m.group(1)}{facts[m.group(2)]}{m.group(3)}",
        text, flags=re.S)

    def fig(m):
        fname, width = FIG_SPEC[m.group(2)]
        alt = html.escape(alts[m.group(2)], quote=True)
        img = f'<img src="{SRC_PREFIX[f]}{fname}" width="{width}" alt="{alt}" />'
        return f"{m.group(1)}{img}{m.group(3)}"

    return re.sub(
        r"(<!-- FIG:([a-z0-9_]+) -->).*?(<!-- /FIG:\2 -->)",
        fig, text, flags=re.S)


def gh(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        die(f"gh api {path[:70]} -> {r.stderr.strip()[:160]}")
    return json.loads(r.stdout)


def gh_paginate(path):
    r = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", path], capture_output=True, text=True
    )
    if r.returncode != 0:
        die(f"gh api --paginate {path[:70]} -> {r.stderr.strip()[:160]}")
    out = []
    for page in json.loads(r.stdout):
        out.extend(page)
    return out


def anon_contribution_counts(url, expect_year=None):
    """Parse the anonymous profile contributions page (visitor caliber).

    GitHub retired data-count attributes; exact per-day counts now live in
    <tool-tip> elements ("17 contributions on January 4th.") and the page h2
    carries the year total. We parse both and cross-check them.
    """
    req = urllib.request.Request(
        url, headers={"User-Agent": "threefish-profile-refresh"}
    )
    with urllib.request.urlopen(req, timeout=60, context=SSL_CTX) as r:
        page = r.read().decode("utf-8", "replace")
    days = [
        int(x.replace(",", ""))
        for x in re.findall(r">([\d,]+) contributions? on ", page)
    ]
    m = re.search(r"<h2[^>]*>([\d,]+) contributions in (\d{4})", page)
    if m and expect_year and int(m.group(2)) == expect_year:
        h2_total = int(m.group(1).replace(",", ""))
        if sum(days) != h2_total:
            die(
                f"{url[:70]}: tooltip sum {sum(days)} != h2 total {h2_total} — "
                "page structure changed, refusing"
            )
    return days


def human_duration(minutes):
    if minutes < 60:
        return f"{minutes:.0f} min"
    if minutes < 60 * 24:
        return f"{minutes / 60:.1f} h"
    return f"{minutes / 60 / 24:.1f} d"

GEN_SITE = "threefish-ai.github.io"
# ----------------------------------------------------------- rendering ----
# Design tokens (Primer palette, WCAG-verified: text >= 4.5:1, graphics >= 3:1
# on both GitHub canvases). No opacity layering — solid inks only.
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
LIGHT = dict(bg="#ffffff", ink="#1f2328", lbl="#6e7781", val="#57606a",
             bar="#8c959f", acc="#0969da", rule="#d1d9e0")
DARK = dict(bg="#0d1117", ink="#f0f6fc", lbl="#9198a1", val="#8b949e",
            bar="#6e7681", acc="#58a6ff", rule="#30363d")

# Helvetica advance widths, 1/1000 em, grouped by width. Used only to REJECT
# layouts at the write gate, never to position anything — a wrong guess costs a
# false abort, not a silently clipped figure.
_GLYPHS = {
    191: "'", 222: "ijl", 260: "|", 278: " !,./:;I[\\]ft·", 333: "()-`r",
    334: "{}", 355: '"', 389: "*", 469: "^", 500: "Jcksvxyz", 549: "÷√≈",
    556: "#$0123456789?L_abdeghnopqu", 584: "+<=>~×", 611: "FTZ", 634: "→∝■",
    667: "&ABEKPSVXY", 722: "CDHNRUw", 778: "GOQ", 833: "Mm", 889: "%",
    944: "W", 1000: "—", 1015: "@",
}
GLYPH_W = {c: w for w, cs in _GLYPHS.items() for c in cs}


# The figures ask for a system-font stack, so the actual renderer is whatever
# the reader's OS resolves first — measured in Chrome/macOS, SF Pro runs ~7-12%
# wider than these Helvetica metrics at the sizes used here. Widths are scaled
# by this factor so the gate over-estimates: a label that fits under the gate
# fits on the widest font in the stack, and the cost of the margin is a false
# abort rather than a figure that ships clipped.
FONT_SLACK = 1.14


def parse_iso(s):
    """GitHub API timestamp (UTC, second precision) as a naive UTC datetime."""
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def parse_iso_local(s):
    """The same timestamp re-based into the profile's timezone."""
    return parse_iso(s).replace(tzinfo=timezone.utc).astimezone(TZ)


def text_w(s, size):
    """Advance width of `s` in px, over-estimated (see FONT_SLACK). Unknown
    Latin falls back to digit width; CJK and other wide scripts to one full em
    — both err wide, so the gate refuses layouts it cannot vouch for."""
    return sum(GLYPH_W.get(c, 1000 if ord(c) > 0x2E80 else 600)
               for c in s) * size / 1000.0 * FONT_SLACK


def clamp_start(x, s, size, right=700.0, pad=8.0):
    """x for a start-anchored label, pulled left so it ends inside the canvas.
    Data-derived labels (tags, date ranges) sit at data x positions, and the
    rightmost datum is always near the edge."""
    return min(x, right - pad - text_w(s, size))


def clamp_mid(cx, s, size, left=0.0, right=700.0, pad=2.0):
    """cx for a middle-anchored label, nudged so both ends stay on the canvas."""
    half = text_w(s, size) / 2
    return min(max(cx, left + pad + half), right - pad - half)


def spread_labels(items, cap, gap=11.0):
    """De-overlap end-of-line labels bottom-up: walk downward-sorted, let each
    claim its y, and push the one above it further up. Lines that converge at
    one end (cumulative totals, slope-chart tails) crowd there by construction,
    so the label column cannot inherit the data's y positions verbatim.

    `items` is [(y, *rest)]; returns the same tuples with y replaced."""
    out = []
    for y, *rest in sorted(items, key=lambda t: -t[0]):
        y = min(y, cap)
        out.append((y, *rest))
        cap = y - gap
    return out


def style_sheet(extra=""):
    """Base tokens + dark override (always AFTER base rules) + extras.

    .bar/.acc fill; .bars/.accs are their STROKE twins. A class rule beats a
    presentation attribute in the cascade, so `<path class="bar" fill="none"
    stroke-width="2">` is not a grey line — it is a grey blob with no stroke,
    and `<line class="acc">` is invisible. Stroked marks must use the -s
    variants; assert_stroked_marks enforces it at the write gate."""
    base = "  .bg{fill:%(bg)s}.card{fill:%(bg)s;stroke:%(rule)s;stroke-width:1}" \
           ".ink{fill:%(ink)s}.lbl{fill:%(lbl)s}.val{fill:%(val)s}" \
           ".bar{fill:%(bar)s}.acc{fill:%(acc)s}.accv{fill:%(acc)s;font-weight:600}" \
           ".bars{fill:none;stroke:%(bar)s}.accs{fill:none;stroke:%(acc)s}" \
           ".inks{fill:none;stroke:%(ink)s}.vals{fill:none;stroke:%(val)s}" \
           ".zero{fill:none;stroke:%(bar)s;stroke-width:1.2}.rule{stroke:%(rule)s}" % LIGHT
    dark = "    .bg{fill:%(bg)s}.card{fill:%(bg)s;stroke:%(rule)s}" \
           ".ink{fill:%(ink)s}.lbl{fill:%(lbl)s}.val{fill:%(val)s}" \
           ".bar{fill:%(bar)s}.acc{fill:%(acc)s}.accv{fill:%(acc)s;font-weight:600}" \
           ".bars{stroke:%(bar)s}.accs{stroke:%(acc)s}.inks{stroke:%(ink)s}" \
           ".vals{stroke:%(val)s}" \
           ".zero{stroke:%(bar)s}.rule{stroke:%(rule)s}" % DARK
    return ("<style>\n"
            "  text{font-family:%s;font-variant-numeric:tabular-nums}\n"
            "  .tm{text-anchor:middle}.te{text-anchor:end}.ts{text-anchor:start}\n"
            "%s\n"
            "  @media (prefers-color-scheme:dark){\n%s\n  }\n%s"
            "</style>") % (FONT, base, dark, extra)


def svg_open(w, h, aria):
    # Escaped here: an aria carrying a bucket label like "<1m" would emit a
    # bare "<" inside an XML attribute and the whole figure fails to parse.
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
            'viewBox="0 0 %d %d" role="img" aria-label="%s">'
            % (w, h, w, h, html.escape(aria, quote=True)))


def render_growth(values, years, asof, aria, streak=None):
    """`aria` is passed in, not computed here: under <img> the SVG's internal
    aria-label is ignored and the README's alt attribute is the only
    screen-reader channel, so both languages' alt text is derived once by the
    *_alt builders / ALTS table and this function is merely one of its consumers."""
    W, H = 430, 200
    L, R, BASE = 16.0, 414.0, 148.0
    SPAN, MIN_BAR, ZSLOT = 90.0, 2.5, 3.5       # plot height / bar floor / zero-slot h
    # Anti-inversion invariant: zero slots live strictly BELOW the axis (zero
    # pixels of height above baseline) while every non-zero bar is >= MIN_BAR
    # above it — "nothing" can never render taller than "something".
    ZERO_Y = BASE + 2
    n = len(values)
    pitch = (R - L) / n
    bw = round(pitch * 0.52, 1)
    vmax = max(values) or 1
    bars, labels = [], []
    for i, v in enumerate(values):
        cx = L + pitch * (i + 0.5)
        x = cx - bw / 2
        if v == 0:                               # true zero -> hollow slot BELOW axis
            bars.append('<rect class="zero" x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>'
                        % (x, ZERO_Y, bw, ZSLOT))
            labels.append('<text x="%.1f" y="%.1f" font-size="9" class="val tm">0</text>'
                          % (cx, BASE - 6))
            continue
        h = max(math.sqrt(v) / math.sqrt(vmax) * SPAN, MIN_BAR)
        last = i == n - 1
        cls = "acc" if last else "bar"
        bars.append('<rect class="%s" x="%.1f" y="%.2f" width="%.1f" height="%.2f" rx="2"/>'
                    % (cls, x, BASE - h, bw, h))
        dip = " ↓" if (0 < i and v < values[i - 1]) else ""
        labels.append('<text x="%.1f" y="%.1f" font-size="%s" class="%s tm">%s%s</text>'
                      % (cx, BASE - h - (6 if last else 4.5),
                         "11" if last else "9", "accv" if last else "val",
                         format(v, ","), dip))
    ticks = "".join('<text x="%.1f" y="166" font-size="9" class="lbl tm">%d</text>'
                    % (L + pitch * (i + 0.5), y) for i, y in enumerate(years))
    motion = sweep_x_motion(round(R - L), "swg", "1.9s", ".15s", ".7", 10, 80)
    sub = "%d: %s" % (years[-1], format(values[-1], ","))
    if streak:
        sub += " · %dd streak" % streak
    s = "\n".join([
        svg_open(W, H, aria),
        style_sheet(motion),
        '<rect class="card" x="0.5" y="0.5" width="%d" height="%d" rx="6"/>' % (W - 1, H - 1),
        '<line class="rule" x1="%.0f" y1="%.0f" x2="%.0f" y2="%.0f" stroke-width="1"/>' % (L, BASE, R, BASE),
        "\n".join(bars),
        '<text x="%.0f" y="22" font-size="10.5" class="ink ts">contributions / year · √ scale</text>' % L,
        '<text x="%.0f" y="22" font-size="9" class="lbl te">%d–%d</text>' % (R, years[0], years[-1]),
        "\n".join(labels),
        ticks,
        '<text x="%.0f" y="186" font-size="9.5" class="lbl ts">%s</text>' % (L, sub),
        '<text x="%.0f" y="186" font-size="9" class="lbl te">as of %s</text>' % (R, asof),
        '<rect class="sweep" x="%.0f" y="34" width="2.2" height="%.0f" rx="1.1"/>' % (L, BASE - 34),
        "</svg>", ""])
    return s


def render_ground(repo_commits, rel_counts, asof, aria, archived_names=()):
    W, H = 430, 200
    X_NAME, X_BAR, X_REL, MAXW = 136.0, 144.0, 414.0, 190.0
    all_rows = sorted(repo_commits.items(), key=lambda kv: -kv[1])
    total = sum(repo_commits.values()) or 1
    archived_set = set(archived_names)
    if len(all_rows) > 7:
        shown = [(n, v, rel_counts.get(n, 0), n in archived_set) for n, v in all_rows[:6]]
        rest = all_rows[6:]
        shown.append((
            f"+ {len(rest)} other repos",
            sum(v for _, v in rest),
            sum(rel_counts.get(n, 0) for n, _ in rest),
            False,
        ))
    else:
        shown = [(n, v, rel_counts.get(n, 0), n in archived_set) for n, v in all_rows]
    vmax = max(v for _, v, _, _ in shown) or 1
    step = min(18.0, 122.0 / max(1, len(shown)))
    body = []
    has_shown_arc = any(arc for _, _, _, arc in shown)
    for i, (name, v, rel_n, is_arc) in enumerate(shown):
        y = 38.0 + i * step
        w = v / vmax * MAXW
        focus = i == 0
        tag = f"{name} *" if is_arc else name
        body.append('<text x="%.0f" y="%.1f" font-size="9.5" class="lbl te">%s</text>' % (X_NAME, y + 8, tag))
        body.append('<rect class="%s" x="%.0f" y="%.1f" width="%.1f" height="9" rx="2"/>' % ("acc" if focus else "bar", X_BAR, y, w))
        body.append('<text x="%.1f" y="%.1f" font-size="9.5" class="%s ts">%s</text>' % (X_BAR + w + 5, y + 8, "accv" if focus else "val", format(v, ",")))
        body.append('<text x="%.0f" y="%.1f" font-size="9.5" class="val te">%d</text>' % (X_REL, y + 8, rel_n))
    head = "\n".join([
        '<text x="%.0f" y="22" font-size="10" class="ink te">repository</text>' % X_NAME,
        '<text x="%.0f" y="22" font-size="10" class="ink ts">commits</text>' % X_BAR,
        '<text x="%.0f" y="22" font-size="10" class="ink te">releases</text>' % X_REL,
        '<line class="rule" x1="16" y1="29" x2="414" y2="29" stroke-width="1"/>'])
    rel_total = sum(rel_counts.values())
    arc_note = " · * archived" if has_shown_arc else ""
    footer = ('<text x="16" y="186" font-size="9.5" class="lbl ts">%s commits · %d releases · %d repos%s</text>'
              % (format(total, ","), rel_total, len(repo_commits), arc_note))
    s = "\n".join([
        svg_open(W, H, aria),
        style_sheet(),                              # static figure: no motion rules
        '<rect class="card" x="0.5" y="0.5" width="%d" height="%d" rx="6"/>' % (W - 1, H - 1),
        head, "\n".join(body), footer,
        '<text x="414" y="186" font-size="9" class="lbl te">as of %s</text>' % asof,
        "</svg>", ""])
    return s


def landing_motion(cls, kf, cx, cy, dur="1.6s", delay=".4s"):
    """One-shot landing ring: the only sanctioned way to point at a finding.
    Decorative circle, ends invisible (see docs/motion-constraints.md)."""
    extra = ("\n  .%s{fill:none;stroke:%s;stroke-width:1.6;opacity:0;"
             "transform-box:fill-box;transform-origin:center}\n"
             "  @media (prefers-color-scheme:dark){.%s{stroke:%s}}\n"
             "  @media (prefers-reduced-motion:no-preference){\n"
             "    .%s{animation:%s %s cubic-bezier(.22,1,.36,1) %s 1 both}\n"
             "    @keyframes %s{0%%{opacity:0;transform:scale(1.9)}\n"
             "      30%%{opacity:.85}100%%{opacity:0;transform:scale(1)}}\n  }\n"
             ) % (cls, LIGHT["acc"], cls, DARK["acc"], cls, kf, dur, delay, kf)
    ring = '<circle class="%s" cx="%.1f" cy="%.1f" r="9"/>' % (cls, cx, cy)
    return extra, ring


def sweep_x_motion(dx, kf, dur, delay, hi, p_lo, p_hi):
    """One-shot horizontal scan sweep — the translateX twin of sweep_y_motion.
    Per-figure curve constants stay explicit at the call sites, as tuned."""
    return ("\n  .sweep{fill:%s;opacity:0}\n"
            "  @media (prefers-color-scheme:dark){.sweep{fill:%s}}\n"
            "  @media (prefers-reduced-motion:no-preference){\n"
            "    .sweep{animation:%s %s cubic-bezier(.22,1,.36,1) %s 1 both}\n"
            "    @keyframes %s{0%%{opacity:0;transform:translateX(0)}\n"
            "      %d%%{opacity:%s}%d%%{opacity:%s;transform:translateX(%spx)}\n"
            "      100%%{opacity:0;transform:translateX(%spx)}}\n  }\n"
            ) % (LIGHT["acc"], DARK["acc"], kf, dur, delay, kf,
                 p_lo, hi, p_hi, hi, dx, dx)


def render_punchcard(weekhours, domain, asof, aria):
    """Weekday x hour matrix. Size (not opacity, not a new colour ramp) is the
    value channel: the two WCAG-verified inks stay the only inks."""
    W, H = 430, 200
    L, R = 42.0, 414.0
    TOP, PITCH = 38.0, 16.0
    vmax = max(weekhours.values()) or 1
    tot = sum(weekhours.values()) or 1
    wknd = sum(n for (wd, _), n in weekhours.items() if wd >= 5)
    peak = max(weekhours, key=lambda k: weekhours[k])
    order = HOUR_ORDER
    pitch = (R - L) / 24
    wk = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
    filled, zeros = [], []
    for wd in range(7):
        cy = TOP + wd * PITCH + PITCH / 2
        for i, h in enumerate(order):
            v = weekhours.get((wd, h), 0)
            cx = L + pitch * (i + 0.5)
            if v == 0:
                zeros.append("M%.1f %.1fh2.4v2.4h-2.4z" % (cx - 1.2, cy - 1.2))
            elif (wd, h) != peak:  # the peak cell draws as the accented square
                s = max(round(math.sqrt(v / vmax) * 11.5, 1), 2.2)
                filled.append("M%.1f %.1fh%.1fv%.1fh-%.1fz" % (cx - s / 2, cy - s / 2, s, s, s))
    mo, ring = landing_motion("ring", "pcr",
                            L + pitch * (order.index(peak[1]) + 0.5),
                            TOP + peak[0] * PITCH + PITCH / 2, "1.7s", ".5s")
    s = max(round(math.sqrt(weekhours[peak] / vmax) * 11.5, 1), 2.2)
    cx = L + pitch * (order.index(peak[1]) + 0.5)
    cy = TOP + peak[0] * PITCH + PITCH / 2
    ticks = "".join('<text x="%.0f" y="%d" font-size="9" class="lbl tm">%02d</text>'
                    % (L + pitch * (i + 0.5), 165, h) for i, h in enumerate(order) if i % 4 == 0)
    rows = "".join('<text x="%.0f" y="%.1f" font-size="9.5" class="lbl te">%s</text>'
                   % (L - 6, TOP + wd * PITCH + PITCH / 2 + 3, wk[wd]) for wd in range(7))
    return "\n".join([
        svg_open(W, H, aria),
        style_sheet(mo),
        '<rect class="card" x="0.5" y="0.5" width="%d" height="%d" rx="6"/>' % (W - 1, H - 1),
        '<path class="bar" d="%s"/>' % " ".join(filled),
        '<path class="zero" d="%s"/>' % " ".join(zeros),
        '<rect class="acc" x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1"/>' % (cx - s / 2, cy - s / 2, s, s),
        ring,
        rows, ticks,
        '<text x="16" y="22" font-size="10.5" class="ink ts">weekday × hour · 04→03</text>',
        '<text x="414" y="22" font-size="9" class="lbl te">%s → %s</text>' % (domain[0], domain[1]),
        '<text x="16" y="186" font-size="9.5" class="lbl ts">peak %s %02d:00 (%d) · weekends %.1f%%</text>'
        % (wk[peak[0]], peak[1], weekhours[peak], wknd / tot * 100),
        '<text x="414" y="186" font-size="9" class="lbl te">as of %s</text>' % asof,
        "</svg>", ""])


def render_tongues(lang_all, lang_src, gen_site, zero_repos, asof, aria):
    """Slope chart between two rankings. The honesty problem IS the content:
    GitHub's language endpoint says HTML (a generated static site); drop that
    one named repo and it says Python. Both conditions, not a silent pick."""
    W, H = 430, 200
    XL, XR = 138.0, 292.0
    total_all = sum(lang_all.values()) or 1
    total_src = sum(lang_src.values()) or 1
    names = sorted(set(lang_all) | set(lang_src),
                   key=lambda n: -lang_src.get(n, 0))[:7]
    if "HTML" not in names and lang_all.get("HTML"):
        names.append("HTML")
    TOP, SPAN = 52.0, 102.0
    share_all = {n: lang_all.get(n, 0) / total_all for n in names}
    share_src = {n: lang_src.get(n, 0) / total_src for n in names}
    ymax = max(list(share_all.values()) + list(share_src.values())) or 1

    def y_of(p):
        return TOP + SPAN - p / ymax * SPAN

    body = []
    left, right = [], []
    for n in names:
        y1, y2 = y_of(share_all[n]), y_of(share_src[n])
        acc = n == max(share_src, key=share_src.get)
        body.append('<line class="%s" x1="%.0f" y1="%.1f" x2="%.0f" y2="%.1f" stroke-width="1.6"/>'
                    % ("accs" if acc else "bars", XL, y1, XR, y2))
        dot = "acc" if acc else "bar"
        body.append('<circle class="%s" cx="%.0f" cy="%.1f" r="2.2"/><circle class="%s" cx="%.0f" cy="%.1f" r="2.2"/>'
                    % (dot, XL, y1, dot, XR, y2))
        left.append((y1 + 3, "%s %.1f%%" % (n, share_all[n] * 100), "lbl"))
        right.append((y2 + 3, "%s %.1f%%" % (n, share_src[n] * 100),
                      "accv" if acc else "val"))
    # Both rankings have a long tail that converges on ~0%, so several labels
    # land within a couple of pixels of each other and print as one blob. The
    # dots stay on the true value; only the label column is de-overlapped.
    for ly, txt, cls in spread_labels(left, TOP + SPAN + 5, gap=10.5):
        body.append('<text x="%.0f" y="%.1f" font-size="9.5" class="%s te">%s</text>'
                    % (XL - 8, ly, cls, txt))
    for ly, txt, cls in spread_labels(right, TOP + SPAN + 5, gap=10.5):
        body.append('<text x="%.0f" y="%.1f" font-size="9.5" class="%s ts">%s</text>'
                    % (XR + 8, ly, cls, txt))
    return "\n".join([
        svg_open(W, H, aria),
        style_sheet(),
        '<rect class="card" x="0.5" y="0.5" width="%d" height="%d" rx="6"/>' % (W - 1, H - 1),
        "\n".join(body),
        '<text x="%.0f" y="37" font-size="9.5" class="lbl tm">all source repos</text>' % XL,
        '<text x="%.0f" y="37" font-size="9.5" class="lbl tm">excl. static site</text>' % XR,
        '<text x="16" y="22" font-size="10.5" class="ink ts">language share · source bytes</text>',
        '<text x="414" y="22" font-size="9" class="lbl te">excl. %s</text>' % gen_site,
        '<text x="16" y="186" font-size="9.5" class="lbl ts">bytes measure source size, not effort</text>',
        '<text x="414" y="186" font-size="9" class="lbl te">as of %s</text>' % asof,
        "</svg>", ""])
# ------------------------------------------------------------ sanitizer ----
BANNED = re.compile(r'infinite|repeatCount\s*=\s*["\']indefinite')
KEYFRAME = re.compile(r'@keyframes\s+(\w+)\s*\{', re.S)
TEXT_EL = re.compile(
    r'<text x="([-\d.]+)" y="([-\d.]+)" font-size="([\d.]+)" class="([^"]*)"([^>]*)>([^<]*)</text>')


def text_boxes(src):
    """[(x0, x1, y, size, txt)] for every unrotated <text>, resolving the anchor
    class. Rotated labels are skipped: their box is not axis-aligned and the two
    in this codebase are vertical event labels with a lane to themselves."""
    out = []
    for m in TEXT_EL.finditer(src):
        x, y, size, cls, extra, txt = (float(m.group(1)), float(m.group(2)),
                                       float(m.group(3)), m.group(4),
                                       m.group(5), html.unescape(m.group(6)))
        if "transform" in extra or not txt:
            continue
        toks = cls.split()
        w = text_w(txt, size)
        x0 = x - w if "te" in toks else (x - w / 2 if "tm" in toks else x)
        out.append((x0, x0 + w, y, size, txt))
    return out


FILL_ONLY = ("bar", "acc", "ink", "val", "accv", "lbl")
STROKED = re.compile(r'<(line|polyline)\b[^>]*class="([^"]*)"|'
                     r'<(path)\b[^>]*class="([^"]*)"[^>]*fill="none"')


def assert_stroked_marks(src, name):
    """Write-gate: a stroked mark may not carry a fill-only class.

    CSS beats presentation attributes, so `.bar{fill:#8c959f}` on a
    `<path fill="none" stroke-width="2">` silently repaints the line as a filled
    area with no stroke, and a `<line>` with a fill-only class draws nothing at
    all. Both are invisible to the XML and geometry gates — the file parses, the
    labels fit, and the data just isn't drawn. Use the .bars/.accs stroke twins."""
    for m in STROKED.finditer(src):
        cls = (m.group(2) or m.group(4) or "").split()
        bad = [c for c in cls if c in FILL_ONLY]
        if bad:
            raise AssertionError(
                f"{name}: <{m.group(1) or m.group(3)}> carries fill-only class "
                f"{bad[0]!r} — a stroked mark needs .{bad[0]}s (fill:none;stroke)")


def assert_text_fits(src, name, pad=1.0):
    """Write-gate: no label may leave the canvas or print on top of another.

    Every figure here derives label positions from data (repo names, tag names,
    a bracket that tracks a record run), so a layout that fits today can be
    broken by tomorrow's collection with no code change. Only a mechanical check
    catches that — a clipped or overprinted label is invisible to the XML,
    byte-budget and motion gates, and the alt text keeps describing the figure
    as if it rendered."""
    W = int(re.search(r'viewBox="0 0 (\d+) (\d+)"', src).group(1))
    boxes = text_boxes(src)
    for x0, x1, y, _, txt in boxes:
        assert x0 >= -pad, f"{name}: label {txt!r} starts at x={x0:.0f}, off the left edge"
        assert x1 <= W + pad, f"{name}: label {txt!r} ends at x={x1:.0f}, past the {W}px canvas"
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            # Same visual line: baselines within the larger cap height. Two
            # labels on one baseline overlap iff their x ranges do.
            if abs(a[2] - b[2]) >= max(a[3], b[3]) * 0.85:
                continue
            if min(a[1], b[1]) - max(a[0], b[0]) > pad:
                raise AssertionError(
                    f"{name}: labels {a[4]!r} and {b[4]!r} overlap on baseline "
                    f"y≈{a[2]:.0f}")


def assert_svg_sane(src: str, name: str, max_bytes=8192):
    """Write-gate: no loops, a11y metadata, size budget, no external resources,
    additive-only motion (base opacity:0 + explicit 0%/100% opacity:0), one
    @keyframes per file, animated classes never carry text, dark override
    strictly after base rules, and every label inside the canvas and clear of
    its neighbours. The prose counterpart of these rules is
    docs/motion-constraints.md."""
    assert not BANNED.search(src), f"{name}: infinite/indefinite loop found"
    assert_stroked_marks(src, name)
    assert_text_fits(src, name)
    assert 'role="img"' in src and "aria-label" in src, f"{name}: a11y metadata missing"
    try:  # a bare "<" in an attribute or text node kills the whole <img> load
        xml.dom.minidom.parseString(src)
    except Exception as e:
        raise AssertionError(f"{name}: not well-formed XML — {e}")
    n = len(src.encode("utf-8"))
    assert n <= max_bytes, f"{name}: {n}B over budget"
    assert "@import" not in src and 'href="http' not in src, f"{name}: external resource"
    if "animation:" in src:
        assert "prefers-reduced-motion:no-preference" in src, f"{name}: motion not opt-in"
        knames = KEYFRAME.findall(src)
        # The body extraction below is a non-greedy regex; with more than one
        # @keyframes a block's assertions can be validated against a blob
        # containing its neighbours (a reachable false-pass). One keyframes per
        # file + animation-delay:var(--d) staggering is the pattern instead.
        assert len(set(knames)) == len(knames), f"{name}: duplicate @keyframes name"
        assert len(knames) <= 1, f"{name}: >1 @keyframes — stagger with animation-delay:var(--d)"
        for kname in knames:
            body = re.search(r'@keyframes\s+' + kname + r'\s*\{(.*?)\n\s*\}', src, re.S).group(1)
            assert re.search(r'0%\{[^}]*opacity:\s*0', body), f"{name}: {kname} missing 0%{{opacity:0}}"
            assert re.search(r'100%\{[^}]*opacity:\s*0', body), f"{name}: {kname} missing 100%{{opacity:0}}"
        for cls in set(re.findall(r'\.([\w-]+)\{[^}]*animation:', src)):
            base = re.search(r'\.' + cls + r'\{([^}]*)\}', src)
            assert base and "opacity:0" in base.group(1).replace(" ", ""), \
                f"{name}: .{cls} animates but base state is not opacity:0 (additive rule)"
            # Reduced-motion users keep the static canvas, so anything animated
            # must be discardable decoration — a <text> (or any data-bearing
            # mark) that fades in and out would erase its datum at rest.
            assert not re.search(r'<text[^>]*class="[^"]*\b%s\b' % cls, src), \
                f"{name}: animated class .{cls} carries text — data must survive reduced-motion"
    # Dark-override ordering: a class's FIRST definition must sit outside every
    # @media(prefers-color-scheme:dark) span. (Comparing against the position of
    # the first dark block anywhere is wrong for classes whose whole rule set —
    # base included — lives in the motion extras appended after the palette.)
    dark_spans = []
    for m in re.finditer(r"@media \(prefers-color-scheme:dark\)\{", src):
        depth, j = 1, m.end()
        while depth and j < len(src):  # brace-balanced: tolerates the inline
            depth += (src[j] == "{") - (src[j] == "}")  # one-line dark format
            j += 1
        dark_spans.append((m.start(), j))
    # Dynamic class collection: a hardcoded list silently stops covering
    # whatever class the next figure invents (.trc, .ring, ...).
    for cls in sorted(set(re.findall(r"\.([\w-]+)\{", src))):
        i = src.find(".%s{" % cls)
        if i != -1:
            assert not any(a <= i <= b for a, b in dark_spans), \
                f"{name}: .{cls} first definition is inside a dark override"
    return n


# ----------------------------------------------------------------- alt ----
# The README <img> alt is the ONLY channel a screen reader gets: an SVG loaded
# via <img> has its internal aria-label ignored. So the alt carries the full
# data series and must refresh with it, in both languages.
#
# Shape claims are derived ONCE here and merely *phrased* per language below.
# The previous design re-derived them inside each language's function, which had
# already drifted: the zero-hour range was hardcoded, and the dip sentence used
# a fixed negative index, so in 2027 the chart would draw a dip arrow its own
# alt text no longer mentioned.
def growth_shape(values, years):
    return {
        "zeros": [years[i] for i, v in enumerate(values) if v == 0],
        "dips": [(years[i], values[i], years[i - 1], values[i - 1])
                 for i in range(1, len(values))
                 if values[i] and values[i] < values[i - 1]],
    }


def oxford_join(parts, sep, last):
    if len(parts) < 2:
        return "".join(parts)
    return sep.join(parts[:-1]) + last + parts[-1]


def growth_alt(f, values, years):
    sh = growth_shape(values, years)
    series = ", ".join(format(v, ",") for v in values)
    z = [str(y) for y in sh["zeros"]]
    if f == EN:
        zc = ("" if not z else
              " %s %s exactly zero, drawn as %s below the axis." % (
                  oxford_join(z, ", ", " and "), "is" if len(z) == 1 else "are",
                  "an open slot" if len(z) == 1 else "open slots"))
        dc = "".join(" %d (%s) is lower than %d (%s)." % (y, format(v, ","), py, format(pv, ","))
                     for y, v, py, pv in sh["dips"])
        return ("Column chart, contributions per year %d to %d on a square-root scale: "
                "%s.%s%s Data: GitHub." % (years[0], years[-1], series, zc, dc))
    zc = "" if not z else "%s 为真实零值，画作基线下方的空槽。" % "、".join(z)
    dc = "".join("%d（%s）低于 %d（%s）。" % (y, format(v, ","), py, format(pv, ","))
                 for y, v, py, pv in sh["dips"])
    return ("%d–%d 逐年贡献柱状图，平方根标度：%s。%s%s数据：GitHub。"
            % (years[0], years[-1], series, zc, dc))


def ground_alt(f, counts, rel, archived):
    rows = sorted(counts.items(), key=lambda kv: -kv[1])
    total = sum(counts.values())
    rtot = sum(rel.values())
    share = rows[0][1] / total * 100
    rel_rows = [(n, c) for n, c in sorted(rel.items(), key=lambda kv: -kv[1]) if c]
    if f == EN:
        arc = ("" if not archived else " %s %s archived."
               % (oxford_join(archived, ", ", " and "), "is" if len(archived) == 1 else "are"))
        return ("Horizontal bar chart, commits per source repository, sorted: %s. Total %s "
                "commits and %d releases across %d source repositories; %s is %.1f percent of "
                "commits. Releases: %s.%s"
                % ("; ".join("%s %s" % (n, format(v, ",")) for n, v in rows),
                   format(total, ","), rtot, len(counts), rows[0][0], share,
                   ", ".join("%s %d" % r for r in rel_rows), arc))
    arc = ("" if not archived else "%s 已归档。"
           % "、".join(archived))
    return ("各源仓库提交量水平条形图（降序）：%s。共 %s 条提交、%d 个 release、%d 个源仓库；"
            "%s 占 %.1f%%。Release 分布：%s。%s"
            % ("；".join("%s %s" % (n, format(v, ",")) for n, v in rows),
               format(total, ","), rtot, len(counts), rows[0][0], share,
               "、".join("%s %d" % r for r in rel_rows), arc))



# v5 figures. Alt policy: the full series ships only when it has at most 24
# values per series (growth n=11, rhythm n=24, surplus 2×24); above that the
# alt carries extrema, marginals and the zero count instead.
def punchcard_alt(f, weekhours, domain, wknd, wd_days, we_days):
    day_names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    wd_tot = [sum(n for (wd, _), n in weekhours.items() if wd == i) for i in range(7)]
    peak = max(weekhours, key=lambda k: weekhours[k])
    empty = sum(1 for wd in range(7) for h in range(24) if not weekhours.get((wd, h)))
    tot = sum(weekhours.values())
    if f == EN:
        return ("Punchcard of %s open-source commits by weekday and hour, Asia/Shanghai, "
                "columns running 04:00 to 03:00 and rows %s to %s, window %s to %s. Cell "
                "area is proportional to count; cell side rounded to one decimal. Weekday "
                "totals Monday to Sunday: %s. Densest cell %s at %02d:00 with %d commits. "
                "%d of 168 cells are exactly zero, drawn as open squares. Weekends hold "
                "%s commits = %.1f percent, against a flat share of %.1f. Data: GitHub."
                % (format(tot, ","), day_names[0], day_names[-1],
                   domain[0], domain[1], ", ".join(str(v) for v in wd_tot),
                   day_names[peak[0]], peak[1], weekhours[peak], empty,
                   format(wknd, ","), wknd / tot * 100, 2 / 7 * 100))
    return ("开源提交按星期 × 小时的打卡图（共 %s 条，Asia/Shanghai，列自 04:00 至 03:00，"
            "行自周一至周日，窗口 %s 至 %s）。格面积与提交数成正比，边长保留一位小数。"
            "周一至周日合计：%s。最密格 %s %02d:00，%d 条。168 格中 %d 格为真实零值，画作空心方框。"
            "周末合计 %s 条，占 %.1f%%（平坦份额为 %.1f%%）。数据：GitHub。"
            % (format(tot, ","), domain[0], domain[1], "、".join(str(v) for v in wd_tot),
               day_names[peak[0]], peak[1], weekhours[peak], empty,
               format(wknd, ","), wknd / tot * 100, 2 / 7 * 100))


def tongues_alt(f, lang_all, lang_src, gen_site, zero_repos):
    ta, tsrc = sum(lang_all.values()) or 1, sum(lang_src.values()) or 1
    top_all = lang_all.most_common(6)
    top_src = lang_src.most_common(6)
    # The rank shift IS what this figure is about, so it is derived, never
    # frozen: a literal "rank three" survives the language that overtakes it.
    # "rises" is provably safe below — if the two conditions disagree on rank
    # 1, the winner on the right was necessarily lower on the left.
    naive_top = top_all[0][0]
    src_order = [n for n, _ in lang_src.most_common()]
    new_rank = src_order.index(naive_top) + 1 if naive_top in src_order else 0
    if naive_top == top_src[0][0]:
        shift_en = "%s leads under both conditions." % naive_top
        shift_zh = "%s 在两种口径下均居首。" % naive_top
    elif new_rank:
        shift_en = ("%s falls from rank 1 to rank %d; %s rises to rank 1."
                    % (naive_top, new_rank, top_src[0][0]))
        shift_zh = ("%s 从第 1 位跌至第 %d 位；%s 升至第 1 位。"
                    % (naive_top, new_rank, top_src[0][0]))
    else:
        shift_en = ("%s falls from rank 1 to no counted bytes at all; %s rises "
                    "to rank 1." % (naive_top, top_src[0][0]))
        shift_zh = ("%s 从第 1 位跌至无计入字节；%s 升至第 1 位。"
                    % (naive_top, top_src[0][0]))
    if f == EN:
        return ("Slope chart of language byte shares over the source repositories under two "
                "conditions. Left, as GitHub's language endpoint reports it: %s. Right, "
                "excluding %s, whose bytes of %s are generated static-site output rather "
                "than authored source: %s. %s Byte counts measure committed source size, "
                "not authorship or effort, and include vendored files. %s Data: GitHub."
                % (", ".join("%s %.1f percent" % (n, v / ta * 100) for n, v in top_all),
                   gen_site, top_all[0][0] if top_all[0][0] == "HTML" else "its dominant language",
                   ", ".join("%s %.1f percent" % (n, v / tsrc * 100) for n, v in top_src),
                   shift_en,
                   ("No counted bytes from: " + ", ".join(zero_repos) + ".")
                   if zero_repos else "Every source repo contributes counted bytes."))
    return ("源仓库语言字节占比的斜率图，两种口径。左：GitHub 语言端点原样——%s。右：剔除 %s"
            "（其 %s 字节是静态站构建产物而非手写源码）——%s。%s"
            "字节数度量的是提交源码体积，不是作者归属或工作量，且含 vendored 文件。%s数据：GitHub。"
            % ("，".join("%s %.1f%%" % (n, v / ta * 100) for n, v in top_all),
               gen_site, "HTML" if lang_all.most_common(1)[0][0] == "HTML" else "其主要语言",
               "，".join("%s %.1f%%" % (n, v / tsrc * 100) for n, v in top_src),
               shift_zh,
               ("无计入字节的仓库：" + "、".join(zero_repos) + "。") if zero_repos
               else "每个源仓库均有计入字节。"))


RUG_DAYS = 400

def refresh():
    # ---------------------------------------------------------------- data ----
    print("collecting: yearly contributions (anonymous view) …")
    now = datetime.now(TZ)
    years, values = [], []
    for y in range(FIRST_YEAR, now.year + 1):
        counts = anon_contribution_counts(
            f"https://github.com/users/{USER}/contributions?from={y}-01-01&to={y}-12-31",
            expect_year=y,
        )
        years.append(y)
        values.append(sum(counts))
        print(f"  {y}: {values[-1]:,}")

    if sum(values) <= 0:
        die("yearly contribution totals are all zero — page parse broken")

    print("collecting: repositories …")
    repos = [r for r in gh_paginate(f"users/{USER}/repos?per_page=100") if not r["fork"]]
    total_stars = sum(r["stargazers_count"] for r in repos)
    acc_stars = next((r["stargazers_count"] for r in repos if r["name"] == ACC_REPO), None)
    if acc_stars is None:
        die(f"{ACC_REPO} missing from repo list — star split is undefined")
    own_stars = total_stars - acc_stars

    print("collecting: authored commits per repository (first page probe) …")
    repo_commits = {}
    for r in repos:
        name = r["name"]
        page1 = gh(f"repos/{USER}/{name}/commits?author={USER}&per_page=100")
        if len(page1) < MIN_SOURCE_COMMITS:
            continue  # below "source repository" threshold
        if len(page1) < 100:
            commits = page1
        else:  # keep page1; only the pages after it are new requests
            commits = page1 + gh_paginate(
                f"repos/{USER}/{name}/commits?author={USER}&per_page=100&page=2"
            )
        repo_commits[name] = commits
        print(f"  {name}: {len(commits)} authored commits")

    src_repos = len(repo_commits)
    all_commits = [c for lst in repo_commits.values() for c in lst]
    commits_total = len(all_commits)
    if commits_total < 100:
        die(f"only {commits_total} authored commits collected — parse likely broken")

    hours = Counter()
    weekhours = Counter()   # (weekday 0=Mon, hour) -> n
    day_counts = Counter()  # date -> n
    commit_dates = []     # commit dates for the shared time-domain
    types = Counter()       # Conventional Commits type -> n
    conv = 0
    for c in all_commits:
        a = c["commit"]["author"]
        dt = parse_iso_local(a["date"])
        hours[dt.hour] += 1
        weekhours[(dt.weekday(), dt.hour)] += 1
        day_counts[dt.date()] += 1
        commit_dates.append(dt.date())
        m = CONVENTIONAL.match(c["commit"]["message"].split("\n")[0])
        if m:
            conv += 1
            types[m.group(1)] += 1

    def windowed_run(dom):
        """Longest streak + activity counts INSIDE the rug's rolling window, so the
        figure's bracket and its alt text can never disagree with its own axis.
        The first active day is itself a run of length 1."""
        wd_days = [d for d in sorted(day_counts) if dom[0] <= d <= dom[1]]
        if not wd_days:
            die("no authored commits inside the rug window — streak figure undefined")
        best, b_start, b_end, run = 1, wd_days[0], wd_days[0], 1
        for prev, cur in zip(wd_days, wd_days[1:]):
            run = run + 1 if (cur - prev).days == 1 else 1
            if run > best:
                best, b_end = run, cur
                b_start = cur - timedelta(days=run - 1)
        return len(wd_days), best, (b_start, b_end)


    # One counting implementation for both records: the all-time streak is the
    # windowed run over the full domain (windowed_run dies cleanly on an empty
    # window where the old hand-rolled loop would IndexError).
    sorted_days = sorted(day_counts)
    _, streak, (best_start, best_end) = windowed_run(
        (sorted_days[0], sorted_days[-1]))

    # The shared x-domain for every time-axis figure (accrual, lifecycles, cadence,
    # streak): three stacked figures with three silently different ranges is a
    # worse honesty failure than any single figure's caveat.
    DOMAIN = (min(commit_dates), max(commit_dates))
    WIN_DAYS = (DOMAIN[1] - DOMAIN[0]).days + 1

    # Pipeline-closure guard: every authored commit must land in exactly one hour
    # bucket. A mismatch means the hour histogram and the repository table below
    # would silently disagree with each other.
    if sum(hours.values()) != commits_total:
        die(
            f"hour histogram {sum(hours.values())} != repo total {commits_total} — "
            "caliber split, refusing"
        )
    if sum(weekhours.values()) != commits_total or sum(day_counts.values()) != commits_total:
        die(f"weekday/day histogram {sum(weekhours.values())}/{sum(day_counts.values())} "
            f"!= repo total {commits_total} — caliber split, refusing")
    if sum(types.values()) != conv:
        die(f"commit-type histogram {sum(types.values())} != conventional count {conv} "
            "— CONVENTIONAL regex drift, refusing")

    print("collecting: negentropy pull requests …")
    pulls = gh_paginate(f"repos/{USER}/negentropy/pulls?state=closed&per_page=100")
    merged = [p for p in pulls if p["merged_at"]]
    neg_pr = len(merged)
    pr_closed = len(pulls)
    pr_unmerged = pr_closed - neg_pr
    lifetimes = []
    for p in merged:
        created = parse_iso(p["created_at"])
        merged_at = parse_iso(p["merged_at"])
        lifetimes.append((merged_at - created).total_seconds() / 60)
    lifetimes_sorted = sorted(lifetimes)
    neg_median = statistics.median(lifetimes)
    pct_hour = sum(1 for m in lifetimes if m <= 60) / len(lifetimes) * 100
    p90_lat = lifetimes_sorted[min(len(lifetimes_sorted) - 1, int(round(0.9 * len(lifetimes_sorted))) - 1)]
    lat_max_min = lifetimes_sorted[-1]


    print("collecting: releases (every source repo, drafts excluded) …")
    # Roster derived from the source repos, never hand-listed: a hand-listed roster
    # silently rendered a real release as 0 for months. Drafts are excluded because
    # they are invisible anonymously but visible to a push-capable token, which
    # would make a local run and a CI run disagree.
    rel_lists = {}
    for name in repo_commits:
        rel_lists[name] = [
            x for x in gh(f"repos/{USER}/{name}/releases?per_page=100") if not x["draft"]
        ]
    rel_counts = {k: len(v) for k, v in rel_lists.items()}
    rel_total = sum(rel_counts.values())
    rel_repos = sum(1 for v in rel_counts.values() if v)

    print("collecting: language bytes per source repo (public caliber) …")
    # This is exactly the data behind the language bar a logged-out visitor sees on
    # each repo page — the one endpoint whose naive answer (HTML, 69.7%) is an
    # artifact of a generated static site. The slope figure exists to show both
    # conditions instead of silently picking one.
    repo_langs = {name: gh(f"repos/{USER}/{name}/languages") for name in repo_commits}
    lang_all = Counter()
    lang_src = Counter()  # excluding the generated-site repo
    for name, by in repo_langs.items():
        for lang, byts in by.items():
            lang_all[lang] += byts
            if name != GEN_SITE:
                lang_src[lang] += byts
    zero_byte_repos = [n for n, by in repo_langs.items() if not by]

    print("collecting: public PR totals (is:public caliber) …")
    pub_prs = gh(
        "search/issues?q=is:pr+author:ThreeFish-AI+is:public&per_page=1"
    )["total_count"]
    # per_page=30 rather than 1: the same request already carries the items, so the
    # upstream ledger below is derived rather than hand-written prose that rots.
    ext = gh(
        "search/issues?q=is:pr+author:ThreeFish-AI+is:public+-user:ThreeFish-AI&per_page=30"
    )
    ext_prs = ext["total_count"]
    ext_items = ext["items"]
    ext_merged = sum(1 for it in ext_items if it["pull_request"]["merged_at"])
    ext_dify = sum(
        1 for it in ext_items
        if it["pull_request"]["merged_at"]
        and it["repository_url"].split("/repos/")[1].startswith(f"{DIFY_OWNER}/")
    )

    archived_names = sorted(
        r["name"] for r in repos if r["archived"] and r["name"] in repo_commits
    )

    # ------------------------------------------------------------- guards ----
    if ext_prs > 10:
        die(f"external public PR count = {ext_prs} — search caliber drifted, refusing")
    # The guard above doubles as the ledger's layout contract; keep them together.
    if ext_prs != len(ext_items):
        die(f"external PR ledger truncated: total_count {ext_prs} != items "
            f"{len(ext_items)} — raise per_page, refusing")
    if ext_merged > ext_prs or ext_dify > ext_merged:
        die(f"ledger arithmetic broken: {ext_dify} dify <= {ext_merged} merged <= "
            f"{ext_prs} total violated, refusing")
    if len(years) != len(values) or any(v < 0 for v in values):
        die("year series malformed")
    if set(rel_counts) != set(repo_commits):
        die(f"release roster {sorted(rel_counts)} != source roster "
            f"{sorted(repo_commits)} — a repo's releases would render as 0, refusing")

    # ------------------------------------------------- figure derivations ----
    # Degenerate-but-reachable shapes die cleanly here instead of raising a bare
    # traceback further down; the write-nothing contract holds either way.
    if not lifetimes:
        die("no merged PRs in negentropy — latency figures undefined, refusing")
    if not any(rel_lists.values()):
        die("no releases in any source repo — release figures undefined, refusing")
    if not types:
        die("no Conventional Commits found — grammar figure undefined, refusing")
    if not lang_src:
        die("no language bytes outside the generated-site repo — tongues undefined, refusing")

    peak_cell = max(weekhours, key=lambda k: weekhours[k])
    wknd = sum(n for (wd, _), n in weekhours.items() if wd >= 5)
    types_sorted = types.most_common()
    rel_last = max(
        ((n, r["tag_name"], r["published_at"]) for n, v in rel_lists.items() for r in v),
        key=lambda t: t[2])[:2]
    wd_hour = Counter()
    we_hour = Counter()
    wd_days = we_days = 0
    _d = DOMAIN[0]
    while _d <= DOMAIN[1]:  # calendar denominators: every day counts, commit or not
        if _d.weekday() >= 5:
            we_days += 1
        else:
            wd_days += 1
        _d += timedelta(days=1)
    if wd_days == 0 or we_days == 0:
        die(f"window has {wd_days} weekdays / {we_days} weekend days — "
            "surplus normalisation undefined, refusing")
    for (wd, h), n in weekhours.items():
        (we_hour if wd >= 5 else wd_hour)[h] += n
    we_peak = max(we_hour, key=lambda h: we_hour[h])
    rug_dom = (DOMAIN[1] - timedelta(days=RUG_DAYS - 1), DOMAIN[1])
    rug_act, rug_best_n, rug_run = windowed_run(rug_dom)


    # ---------------------------------------------------------------- write ----
    asof = now.strftime("%Y-%m-%d")
    current_year = years[-1]

    # Facts are language-neutral (bare numbers, dates, proper nouns) so one
    # derivation serves both READMEs; sentence framing and links live in the
    # markdown, per language. A word in any natural language does not belong here —
    # see archived_names, where the extension is derived and the interpretation
    # ("graduated, not failed") stays hand-written.
    facts = {
        "asof": asof,
        "cur_year": current_year,
        "cur_total": f"{values[-1]:,}",
        "commits_total": f"{commits_total:,}",
        "src_repos": src_repos,
        "streak": streak,
        "conv_pct": f"{conv / commits_total * 100:.1f}%",
        "peak_h": f"{max(hours, key=lambda h: hours[h]):02d}:00",
        "peak_n": f"{max(hours.values()):,}",
        "peak_pct": f"{max(hours.values()) / commits_total * 100:.1f}%",
        "peak_x": f"{max(hours.values()) / (commits_total / 24):.2f}×",
        "pub_prs": f"{pub_prs:,}",
        "neg_pr": f"{neg_pr:,}",
        "neg_median": f"{neg_median:.0f}",
        "pct_hour": f"{pct_hour:.0f}%",
        "own_stars": own_stars,
        "acc_stars": acc_stars,
        "total_stars": total_stars,
        "rel_total": rel_total,
        "rel_repos": rel_repos,
        "ext_prs": ext_prs,
        "ext_merged": ext_merged,
        "ext_dify": ext_dify,
        "archived_n": len(archived_names),
        "archived_names": ", ".join(archived_names),
        "ext_first": min(it["created_at"] for it in ext_items)[:10],
        "ext_last": max(it["created_at"] for it in ext_items)[:10],
        "pc_cell": "%s %02d:00" % (("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[peak_cell[0]], peak_cell[1]),
        "pc_val": weekhours[peak_cell],
        "pc_empty": sum(1 for wd in range(7) for h in range(24) if not weekhours.get((wd, h))),
        "wknd_pct": f"{wknd / commits_total * 100:.1f}%",
        "win_from": str(DOMAIN[0]),
        "win_to": str(DOMAIN[1]),
        "win_days": WIN_DAYS,
        "win_months": round(WIN_DAYS / 30.44),
        "p90": human_duration(p90_lat),
        "lat_max": human_duration(lat_max_min),
        "pr_closed": pr_closed,
        "pr_unmerged": pr_unmerged,
        "top_type": types_sorted[0][0],
        "top_type_pct": f"{types_sorted[0][1] / commits_total * 100:.1f}%",
        "nonconf_pct": f"{(commits_total - conv) / commits_total * 100:.1f}%",
        "nonconf_n": commits_total - conv,
        "lang_top": lang_src.most_common(1)[0][0],
        "lang_top_pct": f"{lang_src.most_common(1)[0][1] / sum(lang_src.values()) * 100:.1f}%",
        "lang_naive": lang_all.most_common(1)[0][0],
        "lang_naive_pct": f"{lang_all.most_common(1)[0][1] / sum(lang_all.values()) * 100:.1f}%",
        "rel_last_name": rel_last[0],
        "rel_last_tag": rel_last[1],
        "streak_from": str(best_start),
        "streak_to": str(best_end),
        "rug_streak": rug_best_n,
        "rug_streak_from": str(rug_run[0]),
        "rug_streak_to": str(rug_run[1]),
        "active_days": len(day_counts),
        "active_pct": f"{len(day_counts) / WIN_DAYS * 100:.0f}%",
        "wd_days": wd_days,
        "we_days": we_days,
        "we_peak_h": f"{we_peak:02d}:00",
        "neg_commits": f"{len(repo_commits.get(TRUNK, ())):,}",
        "rel_cp": rel_counts.get("coding-proxy", 0),
        "rel_hg": rel_counts.get("hyper-git", 0),
        "rel_gmab": rel_counts.get("give-me-a-break", 0),
    }

    # Closure between the declared contract and the actual derivation: lint audits
    # markers against FACT_KEYS without a network call, so the two must agree.
    if set(facts) != set(FACT_KEYS):
        die(f"FACT_KEYS closure broken: declared-not-derived "
            f"{sorted(FACT_KEYS - set(facts))}, derived-not-declared "
            f"{sorted(set(facts) - set(FACT_KEYS))} — refusing")

    ground_counts = {k: len(v) for k, v in repo_commits.items()}
    # In-frame text is English-only: one SVG serves both READMEs (the zh file
    # references the same assets by absolute URL). Per-language phrasing lives in
    # the alt text, which is derived per README.
    ALTS = {
        "growth": {f: growth_alt(f, values, years) for f in README_FILES},
        "punchcard": {f: punchcard_alt(f, weekhours, DOMAIN, wknd, wd_days, we_days)
                      for f in README_FILES},
        "ground": {f: ground_alt(f, ground_counts, rel_counts, archived_names)
                   for f in README_FILES},
        "tongues": {f: tongues_alt(f, lang_all, lang_src, GEN_SITE, zero_byte_repos)
                    for f in README_FILES},
    }
    if set(ALTS) != set(FIG_SPEC):
        die(f"alt text missing for figure(s) {sorted(set(FIG_SPEC) - set(ALTS))} — refusing")

    figures = {
        FIG_SPEC["growth"][0]: render_growth(values, years, asof, ALTS["growth"][EN], streak=streak),
        FIG_SPEC["punchcard"][0]: render_punchcard(weekhours, DOMAIN, asof, ALTS["punchcard"][EN]),
        FIG_SPEC["ground"][0]: render_ground(ground_counts, rel_counts, asof, ALTS["ground"][EN],
                                             archived_names=archived_names),
        FIG_SPEC["tongues"][0]: render_tongues(lang_all, lang_src, GEN_SITE, zero_byte_repos,
                                               asof, ALTS["tongues"][EN]),
    }

    report = (
        f"OK  growth(latest {values[-1]:,})  rhythm({commits_total:,} commits/{src_repos} repos, "
        f"peak {facts['peak_h']})  ground({rel_total} releases/{rel_repos} repos with releases)  "
        f"pub_prs={pub_prs:,}  ext={ext_prs} merged={ext_merged} dify={ext_dify}  "
        f"own_stars={own_stars}  streak={streak}d  median={neg_median:.0f}min  "
        f"archived={archived_names}"
    )
    return {
        "facts": facts, "alts": ALTS, "figures": figures,
        "values": values, "current_year": current_year, "report": report,
    }

def main():
    MODE = "write"
    for _arg in sys.argv[1:]:
        if _arg in ("--lint", "--check"):
            MODE = _arg[2:]
        else:
            die(f"unknown argument {_arg!r} — expected --lint or --check")


    if MODE == "lint":
        _orders = {f: scan_markers(t, f) for f, t in read_readmes().items()}
        audit_parity(_orders)
        audit_assets()
        _d = sum(1 for k, _ in _orders[EN] if k == "DATA")
        _g = sum(1 for k, _ in _orders[EN] if k == "FIG")
        print(f"OK  lint: {_d} DATA + {_g} FIG regions, identical set and order in "
              f"both READMEs; assets/ clean")
        sys.exit(0)


    out = refresh()
    texts = read_readmes()
    orders = {f: scan_markers(t, f) for f, t in texts.items()}
    audit_parity(orders)
    audit_assets()

    outputs = {}
    for f, text in texts.items():
        # Monotonicity guard, year-flip aware: the annual total can only decrease
        # when the README still refers to the *current* year. In January the
        # headline legitimately resets to a small partial-year number. The README is
        # the pipeline's only state store, which is why this reads the old value
        # back out of the markdown rather than from a cache.
        mc = re.search(r"<!-- DATA:cur_year -->(\d{4})<!-- /DATA:cur_year -->", text)
        if mc and int(mc.group(1)) == out["current_year"]:
            m = re.search(r"<!-- DATA:cur_total -->(.*?)<!-- /DATA:cur_total -->", text, re.S)
            if m:
                nums = re.findall(r"\d[\d,]*", m.group(1))
                if nums and int(nums[0].replace(",", "")) > out["values"][-1]:
                    die(f"current-year total decreased ({nums[0]} -> {out['values'][-1]}) — "
                        "parse likely broken")
        alts = {k: a[f] for k, a in out["alts"].items()}
        once = substitute(text, f, out["facts"], alts)
        if substitute(once, f, out["facts"], alts) != once:
            die(f"{f}: substitution is not idempotent — anchors are being consumed, "
                "the next run would find nothing, refusing")
        if scan_markers(once, f) != orders[f]:
            die(f"{f}: substitution changed the marker sequence — refusing")
        outputs[f] = once

    # Validate every rendered figure BEFORE anything is written to disk. Every
    # figure's byte count is structurally bounded (fixed cells, fixed lanes, or a
    # rolling window), so the flat 8,192 B ceiling stays binding for all of them.
    for name, src in out["figures"].items():
        n = assert_svg_sane(src, name)
        print(f"  {name}: {n}B PASS")

    if MODE == "check":
        for f, text in outputs.items():
            on_disk = texts[f]
            if text != on_disk:
                diff = "".join(difflib.unified_diff(
                    on_disk.splitlines(keepends=True), text.splitlines(keepends=True),
                    fromfile=f"{f} (on disk)", tofile=f"{f} (would write)"))
                print(diff, end="")
        for name, src in out["figures"].items():
            p = pathlib.Path("assets") / name
            if p.is_file() and p.read_text(encoding="utf-8") != src:
                print(f"--- a/assets/{name} (on disk)\n+++ b/assets/{name} (would write)")
        print("OK  check: all guards passed, nothing written "
              f"(re-run without --check to write)")
        sys.exit(0)

    # All guards passed — write everything.
    pathlib.Path("assets").mkdir(exist_ok=True)
    for name, src in out["figures"].items():
        with open(pathlib.Path("assets") / name, "w", encoding="utf-8") as fh:
            fh.write(src)
    for f, text in outputs.items():
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(text)

    print(out["report"])

if __name__ == "__main__":
    main()
