#!/usr/bin/env python3
"""Draw the profile README pictures in one design system (the jxcks.dev theme).

Writes <out>/ops-room.svg, ops-stats.svg, ops-graph.svg and ops-status.svg.
Standard library only.
Data: Open-Meteo (weather, no key), GitHub search (public commits),
GitHub GraphQL (contribution calendar, languages, stats) with GITHUB_TOKEN.
Run with --sample to draw with made-up data and no network.
"""
import datetime as dt
import json
import math
import re
import os
import sys
import urllib.parse
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "Jxck007")
CITY = os.environ.get("OPS_CITY", "Chennai")
LAT, LON = os.environ.get("OPS_LAT", "13.08"), os.environ.get("OPS_LON", "80.27")
TZ = os.environ.get("OPS_TZ", "Asia/Kolkata")
# Repos whose commit messages never go on the monitor (client work etc.).
IGNORE = {r.strip().lower() for r in os.environ.get("OPS_IGNORE", "SWABHIMAAN").split(",") if r.strip()}
TOKEN = os.environ.get("GITHUB_TOKEN", "")
UA = "ops-room-readme"
# Live sites shown on the status board: "Name=URL" separated by commas.
SERVICES = os.environ.get("OPS_SERVICES", ",".join([
    "Portfolio=https://jxcks.dev/",
    "BillEase=https://bill-ease-gamma.vercel.app/",
    "Mystery Box=https://mystery-box-seven.vercel.app/",
    "Forge Resume=https://forge-resume-six.vercel.app/",
    "ZYPHORIA'26=https://zyphoria.vercel.app/",
]))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def get_json(url, data=None, auth=True):
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if auth and TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def warn(msg):
    print(f"warning: {msg}", file=sys.stderr)


# ---------------- data ----------------

def weather():
    q = urllib.parse.urlencode({"latitude": LAT, "longitude": LON, "timezone": TZ,
                                "current": "temperature_2m,weather_code,is_day"})
    try:
        cur = get_json(f"https://api.open-meteo.com/v1/forecast?{q}", auth=False)["current"]
    except Exception as e:  # noqa: BLE001
        warn(f"weather: {e}")
        return None
    code = int(cur.get("weather_code", 0))
    if code in (0, 1):
        kind, label = "clear", "clear"
    elif code in (2, 3):
        kind, label = "cloudy", "cloudy" if code == 3 else "partly cloudy"
    elif code in (45, 48):
        kind, label = "fog", "foggy"
    elif 95 <= code <= 99:
        kind, label = "storm", "thunderstorm"
    elif 51 <= code <= 67 or 80 <= code <= 82:
        kind, label = "rain", "drizzle" if code < 60 else "rain"
    else:
        kind, label = "cloudy", "overcast"
    return {"kind": kind, "label": label, "temp": round(float(cur["temperature_2m"])),
            "day": bool(cur.get("is_day", 1))}


def commits():
    q = urllib.parse.urlencode({"q": f"author:{USER}", "sort": "author-date", "order": "desc", "per_page": 60})
    try:
        items = get_json(f"https://api.github.com/search/commits?{q}")["items"]
    except Exception as e:  # noqa: BLE001
        warn(f"commits: {e}")
        return []
    out = []
    for it in items:
        repo = it["repository"]
        if repo.get("private") or repo["owner"]["login"].lower() != USER.lower():
            continue
        if repo["name"].lower() in IGNORE:
            continue
        msg = it["commit"]["message"].split("\n")[0].strip()
        if msg.lower().startswith("merge "):
            continue
        out.append((repo["name"], msg))
        if len(out) == 8:
            break
    return out


GQL = """query($u:String!){user(login:$u){
  contributionsCollection{totalPullRequestContributions contributionCalendar{totalContributions
    weeks{contributionDays{date contributionCount}}}}
  pullRequests{totalCount}
  repositories(ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,first:100){totalCount
    nodes{stargazerCount}}}}"""


def profile():
    try:
        res = get_json("https://api.github.com/graphql", {"query": GQL, "variables": {"u": USER}})
        u = res["data"]["user"]
    except Exception as e:  # noqa: BLE001
        warn(f"graphql: {e}")
        return None
    days = [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    today = dt.datetime.now(IST).date().isoformat()
    days = [d for d in days if d["date"] <= today]
    counts = [d["contributionCount"] for d in days]
    best = run = 0
    for c in counts:
        run = run + 1 if c else 0
        best = max(best, run)
    cur = 0
    for i, c in enumerate(reversed(counts)):
        if c:
            cur += 1
        elif i > 0:  # today may still be empty
            break
    stars = sum(n["stargazerCount"] for n in u["repositories"]["nodes"])
    return {
        "week": [(d["date"], d["contributionCount"]) for d in days[-7:]],
        "year": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "prs": u["pullRequests"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": stars,
        "streak": cur,
        "best": best,
        "days": [(d["date"], d["contributionCount"]) for d in days],
    }


def services():
    out = []
    for item in [x for x in SERVICES.split(",") if "=" in x]:
        name, url = item.split("=", 1)
        t0 = dt.datetime.now()
        try:
            req = urllib.request.Request(url.strip(), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                code = r.status
        except urllib.error.HTTPError as e:
            code = e.code
        except Exception:  # noqa: BLE001
            code = 0
        ms = int((dt.datetime.now() - t0).total_seconds() * 1000)
        state = "up" if 200 <= code < 400 else ("slow" if 400 <= code < 500 else "down")
        if state == "up" and ms > 3000:
            state = "slow"
        host = urllib.parse.urlparse(url.strip()).netloc
        out.append({"name": name.strip(), "host": host, "state": state, "code": code, "ms": ms})
    return out


def sample():
    today = dt.date(2027, 1, 1)
    return (
        {"kind": "rain", "label": "light rain", "temp": 27, "day": False},
        [("JLPT-Seat-Watcher", "ci: cache state between runs"), ("BillEase", "feat: tamil invoice pdf"),
         ("release-desk", "fix: date picker scroll"), ("portfolio-v2", "docs: new case study"),
         ("Forge-Resume", "fix: export margins"), ("ai-studio-devsecops-assignment", "ci: add trivy scan")],
        {"week": [((today - dt.timedelta(days=6 - i)).isoformat(), c) for i, c in enumerate([3, 0, 5, 8, 2, 11, 4])],
         "year": 815, "prs": 137, "repos": 32, "stars": 5, "streak": 11, "best": 11,
         "days": [((today - dt.timedelta(days=363 - i)).isoformat(), (i * 7919 % 13) % 6 if i % 5 else 0) for i in range(364)]},
        [{"name": n, "host": h, "state": st, "code": c, "ms": m} for n, h, st, c, m in [
            ("Portfolio", "jxcks.dev", "up", 200, 212), ("BillEase", "bill-ease-gamma.vercel.app", "up", 200, 340),
            ("Mystery Box", "mystery-box-seven.vercel.app", "up", 200, 298), ("Forge Resume", "forge-resume-six.vercel.app", "slow", 200, 3400),
            ("ZYPHORIA'26", "zyphoria.vercel.app", "up", 200, 265)]],
    )


# ---------------- design system ----------------
# Tokens from jxcks.dev (dark theme): one palette, one type, one motion.
PAPER, RAISED, LINE, INK, MUTED = "#151517", "#222125", "#423C40", "#F4F0EA", "#BDB4B2"
ACCENT, ACCENT_SOFT = "#FF9B77", "#FFB091"
DEEP, MID = "#1c1b1e", "#2b2a2e"
SANS = "Geist,Inter,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONO = "'Geist Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
EASE = "cubic-bezier(.22,1,.36,1)"


def mix(a, b, f):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(pa, pb))


# One coral ramp for every "how much" in the system (rack, city, legend, plant).
LEVELS = [RAISED] + [mix(RAISED, ACCENT, f) for f in (.3, .5, .7, .86, 1.0)]

# Motion: everything enters once with the same ease; only live things keep moving
# (weather, the commit log, the cursor, status dots), slowly.
MOTION = (f".in{{animation:in .9s {EASE} both}}@keyframes in{{from{{opacity:0;transform:translateY(6px)}}}}"
          "@keyframes blink{50%{opacity:.2}}.cur{animation:blink 1.1s steps(1) infinite}"
          "@keyframes breathe{50%{opacity:.45}}.live{animation:breathe 2.8s ease-in-out infinite}"
          "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
CURSOR = "\u2588"


def dots(w, h, pid="g"):
    return (f'<defs><pattern id="{pid}" width="16" height="16" patternUnits="userSpaceOnUse">'
            f'<circle cx="8" cy="8" r=".9" fill="#B7A7AA" opacity=".16"/></pattern></defs>'
            f'<rect width="{w}" height="{h}" fill="url(#{pid})"/>')


def card(w, h, body, label, extra_css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{SANS}" role="img" aria-label="{escape(label, {'"': '&quot;'})}">'
            f'<style>{MOTION}{extra_css}</style>'
            f'<rect width="{w}" height="{h}" rx="12" fill="{PAPER}"/>{dots(w, h)}'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="none" stroke="{LINE}"/>{body}</svg>\n')


def t(s, n):
    s = s if len(s) <= n else s[: n - 1] + "…"
    return escape(s)


def level(c, top):
    if c <= 0:
        return 0
    return min(5, 1 + int(4 * c / max(top, 1)))


def shade(hexcol, f):
    return mix("#000000", hexcol, f)


# ---------------- ops room ----------------

def sky(w):
    if w is None:
        w = {"kind": "clear", "label": "weather offline", "temp": None, "day": True}
    day, kind = w["day"], w["kind"]
    if day:
        top, bot = ("#8f8587", "#BDB4B2") if kind == "clear" else ("#5f5759", "#7d7476")
    else:
        top, bot = ("#121114", "#24222a") if kind == "clear" else ("#19181c", "#2a282e")
    g = [f'<rect x="44" y="78" width="174" height="102" fill="{top}"/>',
         f'<rect x="44" y="140" width="174" height="40" fill="{bot}" opacity=".7"/>',
         f'<rect x="44" y="180" width="174" height="32" fill="{MID}"/>',
         f'<g fill="{LINE}"><rect x="52" y="190" width="30" height="2"/><rect x="100" y="198" width="40" height="2"/><rect x="150" y="192" width="26" height="2"/></g>']
    if kind == "clear":
        if day:
            g.append(f'<rect x="66" y="92" width="24" height="24" fill="{ACCENT}"/><rect x="62" y="98" width="32" height="12" fill="{ACCENT}"/>')
        else:
            g.append(f'<rect x="70" y="92" width="20" height="20" fill="{INK}"/><rect x="78" y="92" width="12" height="12" fill="{top}"/>')
            for x, y in [(110, 96), (150, 110), (170, 90), (128, 124), (60, 130), (196, 118)]:
                g.append(f'<rect x="{x}" y="{y}" width="2" height="2" fill="{INK}" opacity=".7"/>')
    cloud = INK if day else LINE
    if kind in ("cloudy", "rain", "storm"):
        g.append(f'<g class="drift" fill="{cloud}" opacity=".85"><rect x="56" y="96" width="50" height="12"/><rect x="66" y="88" width="28" height="8"/>'
                 '<rect x="132" y="108" width="58" height="12"/><rect x="144" y="100" width="30" height="8"/></g>')
    if kind in ("rain", "storm"):
        drops = "".join(f'<rect x="{x}" y="{y}" width="2" height="8"/>' for x, y in
                        [(58, 118), (76, 140), (94, 112), (112, 150), (130, 126), (148, 144), (166, 120), (184, 152), (70, 164), (122, 170), (200, 134)])
        g.append(f'<g fill="{INK}" opacity=".55" class="rain">{drops}</g>')
    if kind == "storm":
        g.append(f'<rect x="44" y="78" width="174" height="134" fill="{INK}" class="flash"/>')
    if kind == "fog":
        g.append(f'<g fill="{INK}" opacity=".35" class="drift"><rect x="44" y="120" width="174" height="10"/><rect x="44" y="146" width="174" height="12"/><rect x="44" y="168" width="174" height="8"/></g>')
    g.append(f'<rect x="186" y="132" width="12" height="48" fill="{INK}"/><rect x="186" y="146" width="12" height="6" fill="{ACCENT}"/>'
             f'<rect x="186" y="162" width="12" height="6" fill="{ACCENT}"/><rect x="183" y="126" width="18" height="8" fill="{LINE}"/>'
             f'<rect x="174" y="128" width="8" height="4" fill="{ACCENT_SOFT}" opacity="{".5" if day else ".9"}"/>')
    temp = f'{w["temp"]}°C · ' if w.get("temp") is not None else ""
    return "".join(g), escape(f"{CITY} · {temp}{w['label']}")


def room(w, lines, prof, svcs=None):
    sky_svg, sky_label = sky(w)
    prof = prof or {}
    if not lines:
        lines = [("profile", "no public commits yet")]
    log = "".join(f'<text x="320" y="{128 + 18 * i}"><tspan fill="{ACCENT}">{t(r, 16)}</tspan> {t(m, 38 - min(len(r), 16))}</text>'
                  for i, (r, m) in enumerate(lines + lines))
    dur, shift = max(8, 4 * len(lines)), 18 * len(lines)
    week = prof.get("week") or []
    top = max([c for _, c in week] + [1])
    rack = []
    for i in range(7):
        y = 108 + i * 26
        rack.append(f'<rect x="672" y="{y}" width="96" height="20" fill="{PAPER}"/><rect x="744" y="{y + 8}" width="18" height="4" fill="{LINE}"/>')
        if i < len(week):
            date, c = week[i]
            rack.append(f'<text x="662" y="{y + 14}" fill="{MUTED}" font-size="10" text-anchor="end">{dt.date.fromisoformat(date).strftime("%a")[0]}</text>')
            for j in range(min(c, 8)):
                rack.append(f'<rect x="{678 + j * 8}" y="{y + 7}" width="5" height="6" fill="{LEVELS[max(2, level(c, top))]}"/>')
    now = dt.datetime.now(IST)
    night = bool(w) and not w["day"]
    ha = math.radians((now.hour % 12 + now.minute / 60) * 30 - 90)
    ma = math.radians(now.minute * 6 - 90)
    week_total = sum(c for _, c in week)
    svcs = svcs or []
    sites = f'{sum(1 for s in svcs if s["state"] == "up")}/{len(svcs)} up' if svcs else "-"
    board = [("commits", week_total), ("streak", f'{prof.get("streak", "-")}d'), ("live sites", sites)]
    now_repo = lines[0][0] if lines[0][0] != "profile" else "-"
    year = prof.get("year") or 0
    stage = 0 if year < 100 else 1 if year < 400 else 2 if year < 900 else 3
    stem = [16, 30, 46, 62][stage]
    leaves = "".join(f'<rect x="{74 - k}" y="{278 - stem + 4 + k * 14}" width="14" height="8" fill="{LEVELS[5 - (k % 2)]}"/>'
                     f'<rect x="92" y="{278 - stem + 10 + k * 14}" width="{14 + k}" height="8" fill="{LEVELS[4 + (k % 2)]}"/>' for k in range(stage + 1))
    board_rows = "".join(f'<text x="672" y="{50 + i * 14}" fill="{MUTED}" font-size="11">{k}</text>'
                         f'<text x="796" y="{50 + i * 14}" fill="{INK}" font-size="11" font-weight="600" text-anchor="end">{escape(str(v))}</text>'
                         for i, (k, v) in enumerate(board))
    lamp_glow = f'<polygon points="274,178 246,246 316,246 290,178" fill="{ACCENT}" opacity=".09"/>' if night else ""
    updated = now.strftime("%d %b %H:%M IST")
    css = (f"{MOTION}.scroll{{animation:scroll {dur}s linear infinite}}@keyframes scroll{{to{{transform:translateY(-{shift}px)}}}}"
           ".rain{animation:rain 1.4s linear infinite}@keyframes rain{from{transform:translateY(-20px)}to{transform:translateY(28px)}}"
           ".drift{animation:drift 18s ease-in-out infinite alternate}@keyframes drift{to{transform:translateX(12px)}}"
           ".flash{opacity:0;animation:flash 6s infinite}@keyframes flash{0%,90%,100%{opacity:0}92%{opacity:.4}}")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="380" viewBox="0 0 840 380" shape-rendering="crispEdges" font-family="{SANS}" role="img" aria-label="Jack's ops room: {sky_label}, latest public commits, this week on the board">
<style>{css}</style>
<rect width="840" height="380" fill="{PAPER}"/>{dots(840, 300)}
<rect y="300" width="840" height="80" fill="{DEEP}"/><rect y="300" width="840" height="2" fill="{LINE}"/>
<g class="in"><text x="420" y="42" fill="{INK}" font-size="30" font-weight="600" letter-spacing="-1" text-anchor="middle" shape-rendering="auto">Jegadeesh Nandakumar</text>
<text x="420" y="64" fill="{ACCENT}" font-size="15" text-anchor="middle" letter-spacing=".4">DevOps &amp; Cloud Infrastructure</text></g>
<g class="in" style="animation-delay:.1s"><text x="131" y="62" fill="{MUTED}" font-size="12" text-anchor="middle">{sky_label}</text>
<rect x="36" y="70" width="190" height="150" fill="{LINE}"/><clipPath id="win"><rect x="44" y="78" width="174" height="134"/></clipPath>
<g clip-path="url(#win)">{sky_svg}</g><rect x="129" y="78" width="4" height="134" fill="{LINE}"/><rect x="28" y="220" width="206" height="8" fill="{MID}"/></g>
<g class="in" style="animation-delay:.2s" transform="rotate(-4 266 121)"><rect x="240" y="98" width="52" height="46" fill="{ACCENT}"/>
<text x="246" y="114" fill="{PAPER}" font-size="9" font-weight="700">now</text>
<text x="246" y="127" fill="{PAPER}" font-size="8">{t(now_repo[:10], 11)}</text>
<text x="246" y="137" fill="{PAPER}" font-size="8">{t(now_repo[10:20], 11)}</text></g>
<g class="in" style="animation-delay:.25s">{lamp_glow}
<rect x="279" y="236" width="14" height="10" fill="{LINE}"/><rect x="284" y="188" width="4" height="48" fill="{LINE}"/><rect x="272" y="172" width="28" height="10" fill="{ACCENT if night else MUTED}"/>
<rect x="250" y="246" width="390" height="10" fill="{MID}"/><rect x="266" y="256" width="10" height="44" fill="{RAISED}"/><rect x="614" y="256" width="10" height="44" fill="{RAISED}"/>
<rect x="300" y="86" width="290" height="150" fill="{MID}"/><rect x="438" y="236" width="14" height="10" fill="{MID}"/><rect x="312" y="98" width="266" height="126" fill="#0e0e10"/>
<text x="320" y="110" fill="{MUTED}" font-size="10" font-family="{MONO}">jxck@ops:~$ git log --oneline</text>
<clipPath id="scr"><rect x="312" y="114" width="266" height="92"/></clipPath>
<g clip-path="url(#scr)" font-size="10.5" font-family="{MONO}" fill="{INK}"><g class="scroll">{log}</g></g>
<text x="320" y="219" fill="{INK}" font-size="11" font-family="{MONO}">$ <tspan class="cur" fill="{ACCENT}">{CURSOR}</tspan></text>
<rect x="560" y="228" width="18" height="18" fill="{MUTED}"/><rect x="554" y="242" width="30" height="4" fill="{LINE}"/></g>
<g class="in" style="animation-delay:.3s"><circle cx="620" cy="70" r="16" fill="{RAISED}" stroke="{LINE}" stroke-width="2" shape-rendering="auto"/>
<line x1="620" y1="70" x2="{620 + 8 * math.cos(ha):.1f}" y2="{70 + 8 * math.sin(ha):.1f}" stroke="{INK}" stroke-width="2.5" stroke-linecap="round" shape-rendering="auto"/>
<line x1="620" y1="70" x2="{620 + 12 * math.cos(ma):.1f}" y2="{70 + 12 * math.sin(ma):.1f}" stroke="{ACCENT}" stroke-width="1.6" stroke-linecap="round" shape-rendering="auto"/>
<rect x="660" y="18" width="148" height="68" rx="6" fill="{RAISED}" stroke="{LINE}" shape-rendering="auto"/>
<text x="672" y="34" fill="{MUTED}" font-size="10" letter-spacing=".5">this week</text>{board_rows}</g>
<g class="in" style="animation-delay:.35s"><rect x="660" y="94" width="120" height="206" fill="{RAISED}" stroke="{LINE}" stroke-width="2"/>{"".join(rack)}
<text x="720" y="318" fill="{MUTED}" font-size="10" text-anchor="middle">commits, last 7 days</text></g>
<g class="in" style="animation-delay:.4s"><rect x="70" y="282" width="40" height="18" fill="{LINE}"/><rect x="66" y="278" width="48" height="6" fill="{MID}"/>
<rect x="88" y="{278 - stem}" width="4" height="{stem}" fill="{MUTED}"/>{leaves}
<text x="90" y="318" fill="{MUTED}" font-size="10" text-anchor="middle">grows with {year} contributions</text></g>
<text x="828" y="370" fill="{LINE}" font-size="9" text-anchor="end">updated {updated}</text>
</svg>
'''


# ---------------- cards ----------------

def stats(prof):
    cells = [("contributions", prof["year"]), ("pull requests", prof["prs"]), ("streak", f'{prof["streak"]}d'),
             ("best streak", f'{prof["best"]}d'), ("public repos", prof["repos"]), ("stars", prof["stars"])]
    body = "".join(f'<g class="in" style="animation-delay:{i * .06:.2f}s"><text x="{70 + i * 140}" y="42" fill="{INK}" font-size="22" font-weight="600" text-anchor="middle" letter-spacing="-.5">{escape(str(v))}</text>'
                   f'<text x="{70 + i * 140}" y="62" fill="{MUTED}" font-size="11" text-anchor="middle">{k}</text></g>'
                   for i, (k, v) in enumerate(cells))
    return card(840, 84, body, "GitHub stats")


def graph(prof):
    days = prof.get("days") or []
    weeks = []
    for i in range(len(days), 0, -7):
        chunk = days[max(0, i - 7):i]
        weeks.append((chunk[0][0], sum(c for _, c in chunk)))
    weeks = list(reversed(weeks))[-52:]
    if not weeks:
        return None
    top = max(c for _, c in weeks) or 1
    x0, y0, h, bw = 48, 180, 120, 14
    bars = []
    for i, (_, c) in enumerate(weeks):
        bh = max(2, round(h * c / top)) if c else 2
        bars.append(f'<rect x="{x0 + i * bw}" y="{y0 - bh}" width="{bw - 3}" height="{bh}" fill="{LEVELS[level(c, top)]}"/>')
    total = sum(c for _, c in weeks)
    body = (f'<text x="24" y="32" fill="{INK}" font-size="14" font-weight="600">contributions per week</text>'
            f'<text x="816" y="32" fill="{MUTED}" font-size="11" text-anchor="end">{total} in 52 weeks</text><g class="in">{"".join(bars)}</g>')
    return card(840, 210, body, f"Contributions per week: {total} in the last year")


def skyline(prof):
    """The last 52 weeks as an isometric city: one tower per day."""
    days = (prof.get("days") or [])[-364:]
    if not days:
        return None
    top = max(c for _, c in days) or 1
    wx, wy, dx, dy, hmax = 12.4, 2.0, -6.0, 6.0, 84
    ox, oy = 112, 212
    cells = sorted(((i // 7) * wy + (i % 7) * dy, i // 7, i % 7, d, c) for i, (d, c) in enumerate(days))
    f = 0.84

    def poly(pts):
        return " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)

    towers = []
    for _, w, k, d, c in cells:
        x0, y0 = ox + w * wx + k * dx, oy + w * wy + k * dy
        hgt = 2 if c == 0 else 4 + hmax * (c / top) ** 0.5
        col = LEVELS[level(c, top)]
        p0, pw = (x0, y0 - hgt), (x0 + wx * f, y0 + wy * f - hgt)
        pd, pwd = (x0 + dx * f, y0 + dy * f - hgt), (x0 + (wx + dx) * f, y0 + (wy + dy) * f - hgt)
        down = lambda q: (q[0], q[1] + hgt)  # noqa: E731
        towers.append(f'<g class="t" style="animation-delay:{w * .03:.2f}s"><title>{d}: {c}</title>'
                      f'<polygon points="{poly([pd, pwd, down(pwd), down(pd)])}" fill="{shade(col, .62)}"/>'
                      f'<polygon points="{poly([pw, pwd, down(pwd), down(pw)])}" fill="{shade(col, .8)}"/>'
                      f'<polygon points="{poly([p0, pw, pwd, pd])}" fill="{col}"/></g>')
    nw = (len(days) + 6) // 7
    b0, bw_ = (ox - 4, oy - 2), (ox + nw * wx + 4, oy + nw * wy - 2)
    bd = (ox + 7 * dx - 4, oy + 7 * dy + 4)
    bwd = (bw_[0] + 7 * dx, bw_[1] + 7 * dy + 6)
    base = (f'<polygon points="{poly([b0, bw_, bwd, bd])}" fill="{RAISED}"/>'
            f'<polygon points="{poly([bd, bwd, (bwd[0], bwd[1] + 8), (bd[0], bd[1] + 8)])}" fill="{DEEP}"/>')
    total = sum(c for _, c in days)
    best_d, best_c = max(days, key=lambda x: x[1])
    active = sum(1 for _, c in days if c)
    best_label = dt.date.fromisoformat(best_d).strftime("%d %b %Y")
    legend = "".join(f'<rect x="{676 + i * 22}" y="392" width="16" height="10" rx="2" fill="{c}"/>' for i, c in enumerate(LEVELS))
    body = (f'<g class="in"><text x="24" y="40" fill="{INK}" font-size="24" font-weight="600" letter-spacing="-.6">my year in 3D</text>'
            f'<text x="24" y="66" fill="{MUTED}" font-size="15">{total} contributions · {active} active days · busiest {best_label} ({best_c})</text></g>'
            f'{base}<g>{"".join(towers)}</g>'
            f'<text x="664" y="401" fill="{MUTED}" font-size="10" text-anchor="end">less</text>{legend}<text x="812" y="401" fill="{MUTED}" font-size="10">more</text>'
            f'<text x="24" y="401" fill="{MUTED}" font-size="10">open to spin it in 3D <tspan fill="{ACCENT}">→</tspan></text>')
    css = f".t{{transform-box:fill-box;transform-origin:50% 100%;animation:rise .9s {EASE} both}}@keyframes rise{{from{{transform:scaleY(0);opacity:0}}}}"
    return card(840, 420, body, f"The last year as a 3D city: {total} contributions, busiest day {best_label}", css)


def status(svcs):
    if not svcs:
        return None
    rows = []
    for i, s in enumerate(svcs):
        y = 62 + i * 28
        if s["state"] == "up":
            dot, word, wc = f'<circle cx="29" cy="{y - 4}" r="4.5" fill="{ACCENT}" class="live"/>', "up", ACCENT
        elif s["state"] == "slow":
            dot, word, wc = f'<circle cx="29" cy="{y - 4}" r="4" fill="none" stroke="{ACCENT}" stroke-width="1.6"/>', "slow", ACCENT_SOFT
        else:
            dot, word, wc = f'<circle cx="29" cy="{y - 4}" r="4" fill="none" stroke="{MUTED}" stroke-width="1.6"/>', "down", MUTED
        ms = f'{s["ms"]} ms' if s["code"] else "no reply"
        rows.append(f'<g class="in" style="animation-delay:{i * .06:.2f}s">{dot}'
                    f'<text x="46" y="{y}" fill="{INK}" font-size="13" font-weight="500">{t(s["name"], 18)}</text>'
                    f'<text x="230" y="{y}" fill="{MUTED}" font-size="11">{t(s["host"], 34)}</text>'
                    f'<text x="700" y="{y}" fill="{wc}" font-size="12" text-anchor="end">{word}</text>'
                    f'<text x="816" y="{y}" fill="{MUTED}" font-size="11" text-anchor="end">{ms}</text></g>')
    up = sum(1 for s in svcs if s["state"] == "up")
    hgt = 48 + 28 * len(svcs)
    when = dt.datetime.now(IST).strftime("%d %b %H:%M IST")
    body = (f'<text x="24" y="30" fill="{INK}" font-size="14" font-weight="600">live services <tspan fill="{MUTED}" font-weight="400">· {up} of {len(svcs)} up</tspan></text>'
            f'<text x="816" y="30" fill="{MUTED}" font-size="11" text-anchor="end">checked {when}</text>{"".join(rows)}')
    return card(840, hgt, body, f"Live services: {up} of {len(svcs)} up")


# ---------------- portfolio sections (v3) ----------------
# Cards are drawn 560 wide so their text stays readable on phones.
# Content follows the DevOps resume; edit here and the Action redraws hourly.
CW = 560
PROJECTS = [
    ("devsecops", "ai-studio-devsecops-assignment", "DevSecOps & Reliability Lab", "−67%", "API p95 in paired k6 tests",
     "AI-assisted 13-service Docker Compose testbed with Nginx, Prometheus/Grafana and Alertmanager, behind six CI security and quality gates.",
     ["Docker Compose", "GitHub Actions", "k6", "Trivy"]),
    ("igris", None, "IGRIS Cinema", "1.83 s", "SSH median recovery",
     "Private ARM64 Android server with Termux, runit and Tailscale; monitors 11 services and exposes nine web interfaces without SSH tunnels.",
     ["ARM64", "Termux", "runit", "Tailscale"]),
    ("portfolio", "portfolio-v2", "Portfolio Cloud Delivery", "17/17", "sitemap URLs return 200",
     "GitHub Actions for build, lint, tests and security scans; Cloudflare Pages production deploys, HTTPS, headers and caching for jxcks.dev.",
     ["Cloudflare Pages", "GitHub Actions"]),
]
ALSO_BUILT = ["BillEase", "Forge Resume", "Mystery Box", "JLPT Seat Watcher"]
SOCIALS = [("portfolio", "portfolio", "jxcks.dev"), ("linkedin", "linkedin", "jegadeesh-nandakumar"),
           ("github", "github", "Jxck007"), ("email", "email", "jdnk007@gmail.com")]
IMPACT = [("3 mo", "DevOps internship"), ("62–67%", "lower API p95 (k6)"), ("11", "services monitored"), ("17/17", "URLs return HTTP 200")]
EXPERIENCE = ("DevOps Intern", "ISMO Bio-Photonics (Embryo One)", "Sep 2026 – Dec 2026", [
    "Supported production cloud infrastructure and GitHub Actions CI/CD, including PR preview deployments with isolated databases.",
    "Monitored metrics and logs with Grafana, Prometheus, Loki and Grafana Alloy.",
    "Ran k6 load tests and Snyk vulnerability scans in CI/CD.",
])
ACHIEVEMENTS = [
    "Second Prize, Unlock AI – VIT Chennai Vibrance 2026",
    "UiPath Student Automation Developer Associate (Nov 2025)",
    "Anthropic Claude Academy: Claude Code in action, Build an MCP server (Dec 2026)",
    "Activity Coordinator, Centre for Inclusive Innovation, RIT",
]
TOOLBOX = [("cloud & delivery", ["AWS", "Linux", "Git", "GitHub Actions", "CI/CD", "Cloudflare", "VPS"]),
           ("observe & secure", ["Grafana", "Prometheus", "Loki", "Alloy", "k6", "Snyk", "Trivy"]),
           ("script & data", ["Bash", "Python", "TypeScript", "SSH", "DNS", "PostgreSQL", "Supabase", "Firebase"]),
           ("familiar · learning", ["Docker", "Docker Compose", "OpenTofu (IaC)", "Kubernetes (learning)", "Helm (learning)"])]
ARTICLES_REPO, ARTICLES_PATH = "Jxck007/portfolio-v2", "portfolio-v2/src/content/articles"


def repo_info():
    out = {}
    for key, repo, *_ in PROJECTS:
        if not repo:
            continue
        try:
            r = get_json(f"https://api.github.com/repos/{USER}/{repo}")
            out[key] = {"stars": r["stargazers_count"], "pushed": r["pushed_at"][:10]}
        except Exception as e:  # noqa: BLE001
            warn(f"repo {repo}: {e}")
    return out


def articles():
    try:
        items = get_json(f"https://api.github.com/repos/{ARTICLES_REPO}/contents/{ARTICLES_PATH}")
    except Exception as e:  # noqa: BLE001
        warn(f"articles: {e}")
        return []
    out = []
    for it in items:
        if not it["name"].endswith(".md"):
            continue
        try:
            req = urllib.request.Request(it["download_url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                text = r.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        meta = {}
        for line in text.split("---")[1].splitlines() if text.startswith("---") else []:
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        if meta.get("title") and meta.get("publishedOn"):
            out.append({"title": meta["title"], "theme": meta.get("theme", "").title(), "date": meta["publishedOn"]})
    return sorted(out, key=lambda a: a["date"], reverse=True)[:2]


def ago(date):
    d = (dt.datetime.now(IST).date() - dt.date.fromisoformat(date)).days
    return "today" if d <= 0 else "yesterday" if d == 1 else f"{d} days ago" if d < 45 else f"{d // 30} months ago"


def wrap(text, n):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


def chips(items, x, y, size=13, right=CW - 24):
    """Pills that wrap onto a new row; returns (svg, bottom y)."""
    out, x0, h = [], x, size + 13
    for it in items:
        w = 18 + len(it) * size * 0.56
        if x + w > right and x > x0:
            x, y = x0, y + h + 8
        out.append(f'<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="{h}" rx="{h / 2:.0f}" fill="{RAISED}" stroke="{LINE}"/>'
                   f'<text x="{x + w / 2:.0f}" y="{y + h / 2 + size * .36:.0f}" fill="{INK}" font-size="{size}" text-anchor="middle">{escape(it)}</text>')
        x += w + 8
    return "".join(out), y + h


def title(text, y=40, size=15):
    return f'<text x="24" y="{y}" fill="{MUTED}" font-size="{size}" letter-spacing=".2">{escape(text)}</text>'


def impact_card():
    cells = []
    for i, (big, small) in enumerate(IMPACT):
        x, y = 24 + (i % 2) * 268, 58 + (i // 2) * 86
        cells.append(f'<g class="in" style="animation-delay:{i * .06:.2f}s"><text x="{x}" y="{y}" fill="{ACCENT if i == 1 else INK}" font-size="34" font-weight="600" letter-spacing="-1">{escape(big)}</text>'
                     f'<text x="{x}" y="{y + 26}" fill="{MUTED}" font-size="15">{escape(small)}</text></g>')
    return card(CW, 208, f'<rect x="280" y="24" width="1" height="160" fill="{LINE}"/><rect x="24" y="103" width="512" height="1" fill="{LINE}"/>{"".join(cells)}',
                "Resume highlights: " + "; ".join(f"{a} {b}" for a, b in IMPACT))


def project_card(p, info):
    key, repo, name, metric, metric_label, line, stack = p
    i = info.get(key)
    lines = wrap(line, 62)
    desc = "".join(f'<text x="24" y="{150 + k * 22}" fill="{MUTED}" font-size="15">{escape(ln)}</text>' for k, ln in enumerate(lines))
    cy = 150 + 22 * len(lines) + 6
    pills, bottom = chips(stack, 24, cy)
    meta = f'★ {i["stars"]} · updated {ago(i["pushed"])}' if i else "case study on jxcks.dev"
    h = bottom + 42
    body = (f'<g class="in"><text x="24" y="42" fill="{INK}" font-size="22" font-weight="600" letter-spacing="-.5">{escape(name)}</text>'
            f'<text x="536" y="42" fill="{ACCENT}" font-size="20" text-anchor="end">↗</text>'
            f'<text x="24" y="90" fill="{ACCENT}" font-size="34" font-weight="600" letter-spacing="-1">{escape(metric)}</text>'
            f'<text x="24" y="114" fill="{INK}" font-size="15">{escape(metric_label)}</text>'
            f'{desc}{pills}<text x="24" y="{h - 18}" fill="{MUTED}" font-size="13">{escape(meta)}</text></g>')
    return card(CW, h, body, f"{name}: {metric} {metric_label}. {line}")


def more_card():
    pills, bottom = chips(ALSO_BUILT, 24, 58)
    return card(CW, bottom + 24, f'<g class="in">{title("also built")}<text x="536" y="40" fill="{ACCENT}" font-size="18" text-anchor="end">↗</text>{pills}</g>',
                "Also built: " + ", ".join(ALSO_BUILT))


def social_card(label, handle):
    body = (f'<g class="in"><text x="20" y="30" fill="{MUTED}" font-size="14">{escape(label)}</text>'
            f'<text x="20" y="56" fill="{INK}" font-size="17" font-weight="500">{t(handle, 24)}</text>'
            f'<text x="256" y="46" fill="{ACCENT}" font-size="20" text-anchor="end">↗</text></g>')
    return card(276, 76, body, f"{label}: {handle}")


def experience_card():
    role, org, when, bullets = EXPERIENCE
    parts = [title("experience"),
             f'<circle cx="30" cy="74" r="6" fill="{ACCENT}" class="live"/>',
             f'<text x="46" y="81" fill="{INK}" font-size="20" font-weight="600" letter-spacing="-.4">{escape(role)}</text>',
             f'<text x="46" y="104" fill="{MUTED}" font-size="15">{escape(org)}</text>',
             f'<text x="46" y="124" fill="{MUTED}" font-size="15">{escape(when)}</text>']
    y = 158
    for b in bullets:
        lines = wrap(b, 58)
        parts.append(f'<rect x="46" y="{y - 9}" width="6" height="6" fill="{ACCENT}"/>')
        parts += [f'<text x="62" y="{y + k * 21}" fill="{INK}" font-size="15">{escape(ln)}</text>' for k, ln in enumerate(lines)]
        y += 21 * len(lines) + 10
    y += 14
    parts.append(f'<rect x="24" y="{y - 20}" width="512" height="1" fill="{LINE}"/>{title("certifications & achievements", y + 10)}')
    y += 44
    for a in ACHIEVEMENTS:
        lines = wrap(a, 60)
        parts.append(f'<rect x="24" y="{y - 9}" width="6" height="6" fill="{ACCENT}"/>')
        parts += [f'<text x="40" y="{y + k * 21}" fill="{INK}" font-size="15">{escape(ln)}</text>' for k, ln in enumerate(lines)]
        y += 21 * len(lines) + 10
    return card(CW, y + 6, f'<g class="in">{"".join(parts)}</g>', f"Experience: {role}, {org}, {when}. " + " ".join(ACHIEVEMENTS))


def toolbox_card():
    parts, y = [title("toolbox")], 66
    for k, (label, items) in enumerate(TOOLBOX):
        parts.append(f'<text x="24" y="{y + 4}" fill="{MUTED}" font-size="13">{escape(label)}</text>')
        pills, bottom = chips(items, 24, y + 14)
        parts.append(pills)
        y = bottom + 30
    return card(CW, y - 8, f'<g class="in">{"".join(parts)}</g>',
                "Toolbox. " + " ".join(f"{label}: {', '.join(items)}." for label, items in TOOLBOX))


def writing_card(posts):
    if not posts:
        return None
    parts, y = [title("latest writing · jxcks.dev")], 76
    for p in posts:
        lines = wrap(p["title"], 50)
        parts += [f'<text x="24" y="{y + k * 24}" fill="{INK}" font-size="18" font-weight="500" letter-spacing="-.2">{escape(ln)}</text>' for k, ln in enumerate(lines)]
        y += 24 * (len(lines) - 1)
        parts.append(f'<text x="24" y="{y + 22}" fill="{MUTED}" font-size="13">{escape(p["theme"].lower())} · {dt.date.fromisoformat(p["date"]).strftime("%d %b %Y")}</text>'
                     f'<text x="536" y="{y}" fill="{ACCENT}" font-size="18" text-anchor="end">↗</text>')
        y += 64
    return card(CW, y - 20, f'<g class="in">{"".join(parts)}</g>', "Latest writing: " + "; ".join(p["title"] for p in posts))


# ---------------- font ----------------
# The hourly run passes OPS_FONT (Geist, SIL Open Font License). Each picture gets
# a tiny subset of it, so every phone shows the same type instead of its own font.
def font_css(svg):
    path = os.environ.get("OPS_FONT")
    if not path or not os.path.exists(path):
        return None
    try:
        import base64
        import html
        import io
        from fontTools import subset
        from fontTools.ttLib import TTFont
        from fontTools.varLib import instancer
    except Exception:  # noqa: BLE001
        return None
    chars = set(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", svg, flags=re.S)))) | set("0123456789")
    faces = []
    for wght in (400, 600):
        try:
            font = TTFont(path)
            if "fvar" in font:
                font = instancer.instantiateVariableFont(font, {"wght": wght})
            opts = subset.Options()
            opts.flavor = "woff2"
            opts.layout_features = ["kern", "liga"]
            sub = subset.Subsetter(opts)
            sub.populate(text="".join(chars))
            sub.subset(font)
            buf = io.BytesIO()
            font.flavor = "woff2"
            font.save(buf)
            faces.append(f"@font-face{{font-family:GE;font-weight:{wght - 100} {wght + 299 if wght == 600 else wght + 99};"
                         f"src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff2')}}")
        except Exception as e:  # noqa: BLE001
            warn(f"font: {e}")
            return None
    return "".join(faces)


def with_font(svg):
    css = font_css(svg)
    if not css:
        return svg
    svg = svg.replace('font-family="Geist,', 'font-family="GE,Geist,')
    return re.sub(r"<style>", f"<style>{css}", svg, count=1)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else "dist"
    os.makedirs(out, exist_ok=True)
    if "--sample" in sys.argv:
        w, lines, prof, svcs = sample()
        info = {k: {"stars": 1, "pushed": "2026-12-20"} for k, repo, *_ in PROJECTS if repo}
        posts = [{"title": "Measuring local LLM inference on an 8 GB CPU laptop", "theme": "Local Systems", "date": "2026-12-24"},
                 {"title": "Why an interrupted submission needs reconciliation before retry", "theme": "Workflow Engineering", "date": "2026-12-24"}]
    else:
        w, lines, prof, svcs = weather(), commits(), profile(), services()
        info, posts = repo_info(), articles()
    embedded = []

    def save(name, svg, font=True):
        if not svg:
            return
        if font and name.endswith(".svg"):
            new = with_font(svg)
            if new is not svg:
                embedded.append(name)
            svg = new
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(svg)

    save("ops-room.svg", room(w, lines, prof, svcs))
    save("ops-impact.svg", impact_card())
    for key, label, handle in SOCIALS:
        save(f"social-{key}.svg", social_card(label, handle))
    for p in PROJECTS:
        save(f"project-{p[0]}.svg", project_card(p, info))
    save("ops-more.svg", more_card())
    save("ops-experience.svg", experience_card())
    save("ops-toolbox.svg", toolbox_card())
    save("ops-writing.svg", writing_card(posts))
    save("ops-status.svg", status(svcs))
    if prof:
        save("ops-stats.svg", stats(prof))
        save("ops-3d.svg", skyline(prof))
        save("data.json", json.dumps({"user": USER, "updated": dt.datetime.now(IST).isoformat(timespec="minutes"),
                                      "days": prof.get("days", [])[-364:], "levels": LEVELS}), font=False)
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "city.html"), encoding="utf-8") as f:
            save("index.html", f.read(), font=False)
        save(".nojekyll", "\n", font=False)
    up = sum(1 for s in svcs if s["state"] == "up")
    print(f"weather={w and (w['kind'] + (' day' if w['day'] else ' night'))} commits={len(lines)} "
          f"profile={'ok' if prof else 'missing'} repos={len(info)} articles={len(posts)} sites={up}/{len(svcs)} font={len(embedded)} files")


if __name__ == "__main__":
    main()
