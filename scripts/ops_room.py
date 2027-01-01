#!/usr/bin/env python3
"""Draw the live "ops room" banner and a stats strip for the profile README.

Writes <out>/ops-room.svg, ops-stats.svg, ops-graph.svg and ops-status.svg.
Standard library only.
Data: Open-Meteo (weather, no key), GitHub search (public commits),
GitHub GraphQL (contribution calendar, languages, stats) with GITHUB_TOKEN.
Run with --sample to draw with made-up data and no network.
"""
import datetime as dt
import json
import math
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


# ---------------- drawing ----------------

def t(s, n):
    s = s if len(s) <= n else s[: n - 1] + "…"
    return escape(s)


def sky(w):
    if w is None:
        w = {"kind": "clear", "label": "weather offline", "temp": None, "day": True}
    day = w["day"]
    top, bot = ("#6fb7ff", "#bfe3ff") if day else ("#0d1a33", "#24385e")
    if w["kind"] in ("rain", "storm", "fog", "cloudy"):
        top, bot = ("#7f93ad", "#aebbd0") if day else ("#1b2638", "#2e3c55")
    g = [f'<rect x="44" y="78" width="174" height="102" fill="{top}"/>',
         f'<rect x="44" y="140" width="174" height="40" fill="{bot}" opacity=".6"/>',
         '<rect x="44" y="180" width="174" height="32" fill="#1f4a6b"/>',
         '<g fill="#2d6a8f"><rect x="52" y="190" width="30" height="2"/><rect x="100" y="198" width="40" height="2"/><rect x="150" y="192" width="26" height="2"/></g>']
    if w["kind"] == "clear":
        if day:
            g.append('<g class="pulse"><rect x="66" y="92" width="24" height="24" fill="#ffd84d"/><rect x="62" y="98" width="32" height="12" fill="#ffd84d"/></g>')
        else:
            g.append('<rect x="70" y="92" width="20" height="20" fill="#f3f0d8"/><rect x="78" y="92" width="12" height="12" fill="' + top + '"/>')
            for i, (x, y) in enumerate([(110, 96), (150, 110), (170, 90), (128, 124), (60, 130), (196, 118)]):
                g.append(f'<rect x="{x}" y="{y}" width="3" height="3" fill="#fff" class="tw{i % 3}"/>')
    if w["kind"] in ("cloudy", "rain", "storm"):
        g.append('<g class="drift" fill="#d7dee8" opacity=".9"><rect x="56" y="96" width="50" height="12"/><rect x="66" y="88" width="28" height="8"/><rect x="132" y="108" width="58" height="12"/><rect x="144" y="100" width="30" height="8"/></g>')
    if w["kind"] in ("rain", "storm"):
        drops = "".join(f'<rect x="{x}" y="{y}" width="2" height="8"/>' for x, y in
                        [(58, 118), (76, 140), (94, 112), (112, 150), (130, 126), (148, 144), (166, 120), (184, 152), (70, 164), (122, 170), (200, 134)])
        g.append(f'<g fill="#9fd3ff" class="rain">{drops}</g>')
    if w["kind"] == "storm":
        g.append('<rect x="44" y="78" width="174" height="134" fill="#fff" class="flash"/>')
    if w["kind"] == "fog":
        g.append('<g fill="#e3e8ef" opacity=".55" class="drift"><rect x="44" y="120" width="174" height="10"/><rect x="44" y="146" width="174" height="12"/><rect x="44" y="168" width="174" height="8"/></g>')
    # lighthouse
    g.append('<rect x="186" y="132" width="12" height="48" fill="#d9d2c2"/><rect x="186" y="146" width="12" height="6" fill="#b5423a"/>'
             '<rect x="186" y="162" width="12" height="6" fill="#b5423a"/><rect x="183" y="126" width="18" height="8" fill="#3b3b3b"/>'
             '<rect x="172" y="128" width="10" height="4" fill="#ffe27a" class="beam"/>')
    temp = f'{w["temp"]}°C · ' if w.get("temp") is not None else ""
    label = f"{CITY.upper()} · {temp}{w['label']}"
    return "".join(g), escape(label)


def room(w, lines, prof):
    sky_svg, sky_label = sky(w)
    if not lines:
        lines = [("profile", "no public commits yet")]
    log = "".join(f'<text x="320" y="{128 + 18 * i}"><tspan fill="#5ed1ff">{t(r, 16)}</tspan> {t(m, 38 - min(len(r), 16))}</text>'
                  for i, (r, m) in enumerate(lines + lines))
    dur = max(6, 3 * len(lines))
    shift = 18 * len(lines)
    week = (prof or {}).get("week") or []
    rack = []
    for i in range(7):
        y = 108 + i * 26
        rack.append(f'<rect x="672" y="{y}" width="96" height="20" fill="#0c111b"/><rect x="744" y="{y + 8}" width="18" height="4" fill="#2b364d"/>')
        if i < len(week):
            date, c = week[i]
            day = dt.date.fromisoformat(date).strftime("%a")[0]
            rack.append(f'<text x="662" y="{y + 14}" fill="#56627a" font-size="10" text-anchor="end">{day}</text>')
            for j in range(min(c, 8)):
                col = "#38f2c6" if c < 8 else "#f2a638"
                rack.append(f'<rect x="{678 + j * 8}" y="{y + 7}" width="5" height="6" fill="{col}" class="b{(i + j) % 3}"/>')
    prof = prof or {}
    now = dt.datetime.now(IST)
    night = bool(w) and not w["day"]
    # wall clock (IST at draw time)
    ha = math.radians((now.hour % 12 + now.minute / 60) * 30 - 90)
    ma = math.radians(now.minute * 6 - 90)
    extras = [
        '<circle cx="620" cy="66" r="17" fill="#e9e4d6" stroke="#39445c" stroke-width="3" shape-rendering="auto"/>',
        f'<line x1="620" y1="66" x2="{620 + 8 * math.cos(ha):.1f}" y2="{66 + 8 * math.sin(ha):.1f}" stroke="#1b1f2a" stroke-width="3" stroke-linecap="round" shape-rendering="auto"/>',
        f'<line x1="620" y1="66" x2="{620 + 13 * math.cos(ma):.1f}" y2="{66 + 13 * math.sin(ma):.1f}" stroke="#b5423a" stroke-width="2" stroke-linecap="round" shape-rendering="auto"/>',
    ]
    # whiteboard: this week
    week_total = sum(c for _, c in week)
    board = [("THIS WEEK", ""), ("commits", week_total), ("streak", f'{prof.get("streak", "-")}d'), ("this year", prof.get("year", "-"))]
    extras.append('<rect x="658" y="14" width="150" height="72" fill="#eef1f4" stroke="#8793a6" stroke-width="3"/>')
    for i, (k, v) in enumerate(board):
        y = 30 + i * 16
        if i == 0:
            extras.append(f'<text x="668" y="{y}" fill="#b5423a" font-size="11" font-weight="bold">{k}</text>')
        else:
            extras.append(f'<text x="668" y="{y}" fill="#2a3142" font-size="11">{k}</text><text x="798" y="{y}" fill="#1f6feb" font-size="11" font-weight="bold" text-anchor="end">{escape(str(v))}</text>')
    # sticky note: repo of the latest public commit
    now_repo = lines[0][0] if lines and lines[0][0] != "profile" else "-"
    extras.append('<rect x="240" y="98" width="52" height="46" fill="#ffe27a" transform="rotate(-4 266 121)"/>'
                  f'<text x="246" y="114" fill="#6b4e00" font-size="9" font-weight="bold" transform="rotate(-4 266 121)">NOW:</text>'
                  f'<text x="246" y="127" fill="#3b2b00" font-size="8" transform="rotate(-4 266 121)">{t(now_repo[:9], 10)}</text>'
                  f'<text x="246" y="137" fill="#3b2b00" font-size="8" transform="rotate(-4 266 121)">{t(now_repo[9:18], 10)}</text>')
    # desk lamp, lit at night
    if night:
        extras.append('<polygon points="274,178 246,246 316,246 290,178" fill="#ffe9a8" opacity=".18"/>')
    extras.append('<rect x="279" y="236" width="14" height="10" fill="#39445c"/><rect x="284" y="188" width="4" height="48" fill="#39445c"/>'
                  f'<rect x="272" y="172" width="28" height="10" fill="{"#ffd84d" if night else "#8793a6"}"/>')
    # plant that grows with this year's contributions
    year = prof.get("year") or 0
    stage = 0 if year < 100 else 1 if year < 400 else 2 if year < 900 else 3
    extras.append('<rect x="70" y="282" width="40" height="22" fill="#a0522d"/><rect x="66" y="278" width="48" height="6" fill="#8b4513"/>')
    stem = [16, 30, 46, 62][stage]
    extras.append(f'<rect x="88" y="{278 - stem}" width="4" height="{stem}" fill="#2f8f46"/>')
    for k in range(stage + 1):
        y = 278 - stem + 4 + k * 14
        extras.append(f'<rect x="{74 - k}" y="{y}" width="14" height="8" fill="#3fbf5f" class="sway"/><rect x="{92}" y="{y + 6}" width="{14 + k}" height="8" fill="#35a852" class="sway"/>')
    extras.append(f'<text x="90" y="318" fill="#6f7f99" font-size="10" text-anchor="middle">grows with {year} commits</text>')
    updated = now.strftime("%d %b %H:%M IST")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="380" viewBox="0 0 840 380" shape-rendering="crispEdges" font-family="'Courier New',Courier,monospace" role="img" aria-label="Jack's ops room: {sky_label}, latest commits, this week on the whiteboard">
<style>
@keyframes blink{{50%{{opacity:.15}}}}
.b0{{animation:blink 1.2s steps(1) infinite}}.b1{{animation:blink .8s steps(1) infinite .3s}}.b2{{animation:blink 1.6s steps(1) infinite .7s}}
.tw0{{animation:blink 2s steps(1) infinite}}.tw1{{animation:blink 2.6s steps(1) infinite .5s}}.tw2{{animation:blink 3.2s steps(1) infinite 1s}}
.cur{{animation:blink 1s steps(1) infinite}}.beam{{animation:blink 2s steps(1) infinite}}
.scroll{{animation:scroll {dur}s linear infinite}}@keyframes scroll{{to{{transform:translateY(-{shift}px)}}}}
.rain{{animation:rain .9s linear infinite}}@keyframes rain{{from{{transform:translateY(-24px)}}to{{transform:translateY(30px)}}}}
.drift{{animation:drift 14s ease-in-out infinite alternate}}@keyframes drift{{to{{transform:translateX(14px)}}}}
.pulse{{animation:pulse 3s ease-in-out infinite}}@keyframes pulse{{50%{{opacity:.75}}}}
.flash{{opacity:0;animation:flash 5s infinite}}@keyframes flash{{0%,88%,94%,100%{{opacity:0}}90%,96%{{opacity:.55}}}}
.sway{{animation:sway 4s ease-in-out infinite alternate;transform-origin:center bottom}}@keyframes sway{{to{{transform:translateX(2px)}}}}
.steam{{animation:steam 2.4s ease-in-out infinite}}@keyframes steam{{from{{transform:translateY(0);opacity:.7}}to{{transform:translateY(-16px);opacity:0}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<rect width="840" height="380" fill="#101826"/>
<g fill="#141e30"><rect width="840" height="6"/><rect y="60" width="840" height="2"/><rect y="120" width="840" height="2"/><rect y="180" width="840" height="2"/><rect y="240" width="840" height="2"/></g>
<rect y="300" width="840" height="80" fill="#1b1f2a"/><rect y="300" width="840" height="4" fill="#2a3142"/>
<rect x="300" y="18" width="240" height="34" fill="#0b1220" stroke="#38f2c6" stroke-width="2"/>
<text x="420" y="41" fill="#38f2c6" font-size="16" font-weight="bold" text-anchor="middle" class="b2">JXCK // OPS ROOM</text>
<rect x="36" y="70" width="190" height="150" fill="#5b6b82"/>
<clipPath id="win"><rect x="44" y="78" width="174" height="134"/></clipPath>
<g clip-path="url(#win)">{sky_svg}</g>
<rect x="129" y="78" width="4" height="134" fill="#5b6b82"/><rect x="28" y="220" width="206" height="10" fill="#6b5a44"/>
<text x="131" y="62" fill="#9fb2cc" font-size="12" text-anchor="middle">{sky_label}</text>
<rect x="660" y="94" width="120" height="206" fill="#1c2333" stroke="#39445c" stroke-width="3"/>
{"".join(rack)}
<text x="720" y="318" fill="#6f7f99" font-size="11" text-anchor="middle">commits, last 7 days</text>
<rect x="250" y="246" width="390" height="12" fill="#5a4330"/><rect x="266" y="258" width="10" height="42" fill="#4a3728"/><rect x="614" y="258" width="10" height="42" fill="#4a3728"/>
<rect x="300" y="86" width="290" height="150" fill="#2a3142"/><rect x="438" y="236" width="14" height="10" fill="#2a3142"/>
<rect x="312" y="98" width="266" height="126" fill="#050a12"/>
<text x="320" y="110" fill="#5c6b85" font-size="10">jxck@ops:~$ git log --oneline</text>
<clipPath id="scr"><rect x="312" y="114" width="266" height="92"/></clipPath>
<g clip-path="url(#scr)" font-size="10.5" fill="#7CFFB2"><g class="scroll">{log}</g></g>
<text x="320" y="219" fill="#7CFFB2" font-size="11">$ <tspan class="cur">█</tspan></text>
<rect x="560" y="228" width="18" height="18" fill="#c9c9c9"/><rect x="554" y="242" width="30" height="4" fill="#a9a9a9"/>
<g fill="#cfd8e6" class="steam"><rect x="564" y="216" width="3" height="6"/><rect x="570" y="210" width="3" height="6"/></g>
{"".join(extras)}
<text x="830" y="372" fill="#3c4760" font-size="9" text-anchor="end">updated {updated}</text>
</svg>
'''


def stats(prof):
    cells = [("CONTRIBUTIONS", prof["year"]), ("PULL REQUESTS", prof["prs"]), ("STREAK", f'{prof["streak"]}d'),
             ("BEST STREAK", f'{prof["best"]}d'), ("PUBLIC REPOS", prof["repos"]), ("STARS", prof["stars"])]
    cols = "".join(f'<text x="{70 + i * 140}" y="42" fill="#e8eef7" font-size="22" font-weight="bold" text-anchor="middle">{escape(str(v))}</text>'
                   f'<text x="{70 + i * 140}" y="62" fill="#6f7f99" font-size="10" text-anchor="middle">{k}</text>'
                   for i, (k, v) in enumerate(cells))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="84" viewBox="0 0 840 84" font-family="'Courier New',Courier,monospace" role="img" aria-label="GitHub stats">
<rect width="840" height="84" rx="10" fill="#101826"/><rect x="1" y="1" width="838" height="82" rx="10" fill="none" stroke="#243047"/>
{cols}
</svg>
'''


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
    avg = sum(c for _, c in weeks) / len(weeks)
    x0, y0, h, bw = 48, 180, 120, 14
    bars, months, last_m = [], [], None
    for i, (d, c) in enumerate(weeks):
        bh = max(2, round(h * c / top)) if c else 2
        x = x0 + i * bw
        col = "#f2a638" if i == len(weeks) - 1 else ("#38f2c6" if c else "#243047")
        bars.append(f'<rect x="{x}" y="{y0 - bh}" width="{bw - 3}" height="{bh}" fill="{col}"><title>week of {d}: {c}</title></rect>')
        m = d[:7]
        if m != last_m and i % 1 == 0:
            if last_m is not None:
                months.append(f'<text x="{x}" y="{y0 + 16}" fill="#6f7f99" font-size="10">{dt.date.fromisoformat(d).strftime("%b")}</text>')
            last_m = m
    pi = max(range(len(weeks)), key=lambda i: weeks[i][1])
    px = x0 + pi * bw + 5
    ay = y0 - h * avg / top
    total = sum(c for _, c in weeks)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="210" viewBox="0 0 840 210" shape-rendering="crispEdges" font-family="'Courier New',Courier,monospace" role="img" aria-label="Contributions per week for the last year: {total} in total, busiest week {weeks[pi][1]}">
<style>.grow{{animation:grow 1.2s ease-out both;transform-origin:0 {y0}px}}@keyframes grow{{from{{transform:scaleY(0)}}}}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect width="840" height="210" rx="10" fill="#101826"/><rect x="1" y="1" width="838" height="208" rx="10" fill="none" stroke="#243047"/>
<text x="24" y="30" fill="#e8eef7" font-size="14" font-weight="bold">contributions / week</text>
<text x="816" y="30" fill="#6f7f99" font-size="11" text-anchor="end">{total} in 52 weeks · avg {avg:.1f}/wk</text>
<line x1="{x0}" y1="{ay:.1f}" x2="{x0 + len(weeks) * bw}" y2="{ay:.1f}" stroke="#5c6b85" stroke-dasharray="4 4"/>
<g class="grow">{"".join(bars)}</g>
<text x="{px}" y="{y0 - round(h * weeks[pi][1] / top) - 8}" fill="#f2a638" font-size="10" text-anchor="middle">peak {weeks[pi][1]}</text>
{"".join(months)}
</svg>
'''


LEVELS = ["#1d2a3d", "#0e7c6b", "#19b394", "#38f2c6", "#ffd166", "#f2a638"]


def level(c, top):
    if c <= 0:
        return 0
    return min(5, 1 + int(4 * c / max(top, 1)))


def shade(hexcol, f):
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return f"#{int(r * f):02x}{int(g * f):02x}{int(b * f):02x}"


def skyline(prof):
    """The last 52 weeks as an isometric city: one tower per day."""
    days = (prof.get("days") or [])[-364:]
    if not days:
        return None
    top = max(c for _, c in days) or 1
    wx, wy, dx, dy, hmax = 12.4, 2.0, -6.0, 6.0, 84
    ox, oy = 112, 212
    cells = []
    for i, (d, c) in enumerate(days):
        w, k = divmod(i, 7)
        cells.append((w * wy + k * dy, w, k, d, c))
    cells.sort()
    towers = []
    f = 0.84
    for _, w, k, d, c in cells:
        x0, y0 = ox + w * wx + k * dx, oy + w * wy + k * dy
        hgt = 2 if c == 0 else 4 + hmax * (c / top) ** 0.5
        col = LEVELS[level(c, top)]
        p0 = (x0, y0 - hgt)
        pw = (x0 + wx * f, y0 + wy * f - hgt)
        pd = (x0 + dx * f, y0 + dy * f - hgt)
        pwd = (x0 + (wx + dx) * f, y0 + (wy + dy) * f - hgt)

        def poly(pts):
            return " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)

        down = lambda q: (q[0], q[1] + hgt)  # noqa: E731
        topf = poly([p0, pw, pwd, pd])
        front = poly([pd, pwd, down(pwd), down(pd)])
        right = poly([pw, pwd, down(pwd), down(pw)])
        delay = w * 0.035
        towers.append(f'<g class="t" style="animation-delay:{delay:.2f}s"><title>{d}: {c}</title>'
                      f'<polygon points="{front}" fill="{shade(col, .66)}"/><polygon points="{right}" fill="{shade(col, .84)}"/>'
                      f'<polygon points="{topf}" fill="{col}"/></g>')
    nw = (len(days) + 6) // 7
    b0 = (ox - 4, oy - 2)
    bw_ = (ox + nw * wx + 4, oy + nw * wy - 2)
    bd = (ox + 7 * dx - 4, oy + 7 * dy + 4)
    bwd = (bw_[0] + 7 * dx, bw_[1] + 7 * dy + 6)
    base = (f'<polygon points="{b0[0]:.0f},{b0[1]:.0f} {bw_[0]:.0f},{bw_[1]:.0f} {bwd[0]:.0f},{bwd[1]:.0f} {bd[0]:.0f},{bd[1]:.0f}" fill="#141e30"/>'
            f'<polygon points="{bd[0]:.0f},{bd[1]:.0f} {bwd[0]:.0f},{bwd[1]:.0f} {bwd[0]:.0f},{bwd[1] + 8:.0f} {bd[0]:.0f},{bd[1] + 8:.0f}" fill="#0e1624"/>')
    total = sum(c for _, c in days)
    best_d, best_c = max(days, key=lambda x: x[1])
    active = sum(1 for _, c in days if c)
    legend = "".join(f'<rect x="{676 + i * 22}" y="392" width="16" height="10" fill="{c}"/>' for i, c in enumerate(LEVELS))
    best_label = dt.date.fromisoformat(best_d).strftime("%d %b %Y")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="420" viewBox="0 0 840 420" font-family="'Courier New',Courier,monospace" role="img" aria-label="The last year of contributions as a 3D city: {total} contributions on {active} days, busiest day {best_label} with {best_c}">
<style>
.t{{transform-box:fill-box;transform-origin:50% 100%;animation:rise .9s cubic-bezier(.2,.8,.2,1) both}}
@keyframes rise{{from{{transform:scaleY(0);opacity:0}}}}
.scan{{animation:scan 7s linear infinite}}@keyframes scan{{from{{transform:translateX(-200px)}}to{{transform:translateX(1040px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<defs><linearGradient id="sg" x1="0" x2="1"><stop offset="0" stop-color="#38f2c6" stop-opacity="0"/><stop offset=".5" stop-color="#38f2c6" stop-opacity=".10"/><stop offset="1" stop-color="#38f2c6" stop-opacity="0"/></linearGradient></defs>
<rect width="840" height="420" rx="10" fill="#0b111c"/><rect x="1" y="1" width="838" height="418" rx="10" fill="none" stroke="#243047"/>
<text x="24" y="32" fill="#e8eef7" font-size="15" font-weight="bold">my year in 3D</text>
<text x="24" y="52" fill="#6f7f99" font-size="11">{total} contributions · {active} active days · busiest {best_label} ({best_c})</text>
{base}<g>{"".join(towers)}</g>
<rect class="scan" x="0" y="60" width="160" height="340" fill="url(#sg)"/>
<text x="664" y="401" fill="#6f7f99" font-size="10" text-anchor="end">less</text>{legend}<text x="812" y="401" fill="#6f7f99" font-size="10">more</text>
<text x="24" y="401" fill="#5c6b85" font-size="10">click to spin it in 3D →</text>
</svg>
'''


def status(svcs):
    if not svcs:
        return None
    colors = {"up": "#38f2c6", "slow": "#f2a638", "down": "#ff6b6b"}
    rows = []
    for i, s in enumerate(svcs):
        y = 62 + i * 28
        col = colors[s["state"]]
        ms = f'{s["ms"]} ms' if s["code"] else "no reply"
        rows.append(f'<rect x="24" y="{y - 10}" width="10" height="10" fill="{col}" class="{"b0" if s["state"] == "up" else "b1"}"/>'
                    f'<text x="46" y="{y}" fill="#e8eef7" font-size="13">{t(s["name"], 18)}</text>'
                    f'<text x="230" y="{y}" fill="#6f7f99" font-size="11">{t(s["host"], 34)}</text>'
                    f'<text x="700" y="{y}" fill="{col}" font-size="12" text-anchor="end">{s["state"].upper()}</text>'
                    f'<text x="816" y="{y}" fill="#9fb2cc" font-size="11" text-anchor="end">{ms}</text>')
    up = sum(1 for s in svcs if s["state"] == "up")
    hgt = 40 + 28 * len(svcs) + 8
    when = dt.datetime.now(IST).strftime("%d %b %H:%M IST")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="{hgt}" viewBox="0 0 840 {hgt}" shape-rendering="crispEdges" font-family="'Courier New',Courier,monospace" role="img" aria-label="Live services: {up} of {len(svcs)} up">
<style>@keyframes blink{{50%{{opacity:.25}}}}.b0{{animation:blink 2s steps(1) infinite}}.b1{{animation:blink .7s steps(1) infinite}}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect width="840" height="{hgt}" rx="10" fill="#101826"/><rect x="1" y="1" width="838" height="{hgt - 2}" rx="10" fill="none" stroke="#243047"/>
<text x="24" y="28" fill="#e8eef7" font-size="14" font-weight="bold">live services · {up}/{len(svcs)} up</text>
<text x="816" y="28" fill="#6f7f99" font-size="11" text-anchor="end">checked {when}</text>
{"".join(rows)}
</svg>
'''


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else "dist"
    os.makedirs(out, exist_ok=True)
    if "--sample" in sys.argv:
        w, lines, prof, svcs = sample()
    else:
        w, lines, prof, svcs = weather(), commits(), profile(), services()

    def save(name, svg):
        if svg:
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(svg)

    save("ops-room.svg", room(w, lines, prof))
    if prof:
        save("ops-stats.svg", stats(prof))
        save("ops-graph.svg", graph(prof))
    save("ops-status.svg", status(svcs))
    if prof:
        save("ops-3d.svg", skyline(prof))
        save("data.json", json.dumps({"user": USER, "updated": dt.datetime.now(IST).isoformat(timespec="minutes"),
                                      "days": prof.get("days", [])[-364:], "levels": LEVELS}))
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "city.html"), encoding="utf-8") as f:
            save("index.html", f.read())
        save(".nojekyll", "\n")
    print(f"weather={w and (w['kind'] + (' day' if w['day'] else ' night'))} commits={len(lines)} "
          f"profile={'ok' if prof else 'missing'} services={[(x['name'], x['state'], x['code']) for x in svcs]}")


if __name__ == "__main__":
    main()
