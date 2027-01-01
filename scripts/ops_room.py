#!/usr/bin/env python3
"""Draw the live "ops room" banner and a stats strip for the profile README.

Writes <out>/ops-room.svg and <out>/ops-stats.svg. Standard library only.
Data: Open-Meteo (weather, no key), GitHub search (public commits),
GitHub GraphQL (contribution calendar, languages, stats) with GITHUB_TOKEN.
Run with --sample to draw with made-up data and no network.
"""
import datetime as dt
import json
import os
import sys
import urllib.parse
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
    nodes{stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}}}"""


def profile():
    try:
        res = get_json("https://api.github.com/graphql", {"query": GQL, "variables": {"u": USER}})
        u = res["data"]["user"]
    except Exception as e:  # noqa: BLE001
        warn(f"graphql: {e}")
        return None
    days = [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date().isoformat()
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
    langs = {}
    stars = 0
    for n in u["repositories"]["nodes"]:
        stars += n["stargazerCount"]
        for e in n["languages"]["edges"]:
            name = e["node"]["name"]
            langs.setdefault(name, [0, e["node"]["color"] or "#8899aa"])
            langs[name][0] += e["size"]
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:5]
    return {
        "week": [(d["date"], d["contributionCount"]) for d in days[-7:]],
        "year": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "prs": u["pullRequests"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": stars,
        "streak": cur,
        "best": best,
        "langs": [(n, c) for n, (_, c) in top],
    }


def sample():
    today = dt.date(2027, 1, 1)
    return (
        {"kind": "rain", "label": "light rain", "temp": 27, "day": False},
        [("JLPT-Seat-Watcher", "ci: cache state between runs"), ("BillEase", "feat: tamil invoice pdf"),
         ("release-desk", "fix: date picker scroll"), ("portfolio-v2", "docs: new case study"),
         ("Forge-Resume", "fix: export margins"), ("ai-studio-devsecops-assignment", "ci: add trivy scan")],
        {"week": [((today - dt.timedelta(days=6 - i)).isoformat(), c) for i, c in enumerate([3, 0, 5, 8, 2, 11, 4])],
         "year": 815, "prs": 137, "repos": 32, "stars": 5, "streak": 11, "best": 11,
         "langs": [("TypeScript", "#3178c6"), ("Python", "#3572A5"), ("Dart", "#00B4AB"),
                   ("HTML", "#e34c26"), ("Kotlin", "#A97BFF")]},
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
    langs = (prof or {}).get("langs") or []
    jars = []
    for i, (name, color) in enumerate(langs[:5]):
        h = 26 - i * 3
        x = 44 + i * 36
        jars.append(f'<rect x="{x}" y="{268 - h}" width="26" height="{h}" fill="{escape(color)}"/>'
                    f'<rect x="{x + 4}" y="{264 - h}" width="18" height="4" fill="#cfc6b4"/>'
                    f'<text x="{x + 13}" y="{265}" fill="#0b1220" font-size="9" font-weight="bold" text-anchor="middle">{t(name[:2].upper(), 3)}</text>')
    updated = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %H:%M IST")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="380" viewBox="0 0 840 380" shape-rendering="crispEdges" font-family="'Courier New',Courier,monospace" role="img" aria-label="Jack's ops room: {sky_label}, latest commits and top languages">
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
<text x="131" y="248" fill="#9fb2cc" font-size="12" text-anchor="middle">{sky_label}</text>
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
<rect x="36" y="268" width="200" height="6" fill="#6b5a44"/>
{"".join(jars)}
<text x="131" y="292" fill="#6f7f99" font-size="11" text-anchor="middle">top languages</text>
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


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else "dist"
    os.makedirs(out, exist_ok=True)
    if "--sample" in sys.argv:
        w, lines, prof = sample()
    else:
        w, lines, prof = weather(), commits(), profile()
    with open(os.path.join(out, "ops-room.svg"), "w", encoding="utf-8") as f:
        f.write(room(w, lines, prof))
    if prof:
        with open(os.path.join(out, "ops-stats.svg"), "w", encoding="utf-8") as f:
            f.write(stats(prof))
    print(f"weather={w and w['kind']} commits={len(lines)} profile={'ok' if prof else 'missing'}")


if __name__ == "__main__":
    main()
