"""Draws a robot dog patrolling your GitHub contribution graph as an animated SVG.

Usage: GITHUB_TOKEN=... python patrol.py <github-user> <output.svg>
       python patrol.py --demo <output.svg>      (random sample data)
Standard library only.
"""
import json
import os
import random
import sys
import urllib.request

# ---- Change these to taste -------------------------------------------------
BACKGROUND = "#0d1117"
CELLS = ["#1b222c", "#0e4d3a", "#13805a", "#22b57a", "#6ff0b0"]  # none -> most
BODY, DARK, ACCENT, BEAM = "#e6edf3", "#8b98a8", "#ff8a3d", "#7ee7ff"
# Timeline in seconds: leave dock, reach end, start back, arrive at dock, loop
LEAVE, END, BACK, HOME, LOOP = 1.5, 14.0, 14.8, 24.5, 28.0
# ----------------------------------------------------------------------------

W, H = 884, 222
DOCK_X, GRID_X, GRID_Y, PITCH, CELL = 52, 100, 44, 14, 11
GROUND = 196
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]

QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{totalContributions weeks{contributionDays{weekday contributionLevel}}}}}}"""


def fetch(login):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": "bearer " + os.environ["GITHUB_TOKEN"],
                 "Content-Type": "application/json", "User-Agent": "patrol-svg"})
    with urllib.request.urlopen(request, timeout=30) as response:
        reply = json.load(response)
    if reply.get("errors") or not (reply.get("data") or {}).get("user"):
        sys.exit(f"GitHub API error: {reply.get('errors') or 'user not found'}")
    calendar = reply["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[(d["weekday"], LEVELS.index(d["contributionLevel"]))
              for d in w["contributionDays"]] for w in calendar["weeks"]]
    return weeks, calendar["totalContributions"]


def demo():
    rng = random.Random(7)
    weeks = [[(d, rng.choices(range(5), [5, 3, 3, 2, 1] if 0 < d < 6 else [9, 1, 1, 0, 0])[0])
              for d in range(7)] for _ in range(53)]
    return weeks, 412


def pct(seconds):
    return f"{100 * seconds / LOOP:.2f}%"


def window(name, start, stop):
    """Keyframes that show an element only between two moments."""
    if start <= 0:
        return f"@keyframes {name}{{0%,{pct(stop)}{{opacity:1}}{pct(stop + .2)},100%{{opacity:0}}}}"
    tail = ("100%{opacity:1}" if stop >= LOOP
            else f"{pct(stop)}{{opacity:1}}{pct(stop + .2)},100%{{opacity:0}}")
    return f"@keyframes {name}{{0%,{pct(start)}{{opacity:0}}{pct(start + .2)}{{opacity:1}}{tail}}}"


def leg(x, color, phase, moving):
    t, s = (f' class="thigh {phase}"', f' class="shin {phase}"') if moving else (
        ' transform="rotate(32)"', ' transform="rotate(-62)"')
    return (f'<g transform="translate({x} -22)"><g{t}>'
            f'<path d="M0 0V12" stroke="{color}" stroke-width="5"/>'
            f'<g transform="translate(0 12)"><g{s}><path d="M0 0V12" stroke="{color}" stroke-width="3"/>'
            f'<circle cy="12" r="2" fill="{ACCENT}"/></g></g></g></g>')


def legs(moving):
    return (leg(-15, DARK, "b", moving) + leg(17, DARK, "a", moving)
            + leg(-19, BODY, "a", moving) + leg(13, BODY, "b", moving))


def render(weeks, total):
    last_x = GRID_X + (len(weeks) - 1) * PITCH + CELL / 2
    css, cells = [], []
    for i, week in enumerate(weeks):
        x = GRID_X + i * PITCH
        seen = LEAVE + (END - LEAVE) * (x + CELL / 2 - DOCK_X) / (last_x - DOCK_X)
        lit = []
        for day, level in week:
            rect = f'x="{x}" y="{GRID_Y + day * PITCH}" width="{CELL}" height="{CELL}" rx="2.5"'
            cells.append(f'<rect {rect} fill="{CELLS[0]}"/>')
            if level:
                lit.append(f'<rect {rect} fill="{CELLS[level]}"/>')
        if lit:
            css.append(f"@keyframes w{i}{{0%,{pct(seen - .05)}{{opacity:.12}}"
                       f"{pct(seen + .2)},{pct(HOME + 1.5)}{{opacity:1}}{pct(LOOP - .4)},100%{{opacity:.12}}}}"
                       f".w{i}{{animation-name:w{i}}}")
            cells.append(f'<g class="t w{i}">{"".join(lit)}</g>')

    css += [
        window("patrol", LEAVE, END), window("return", BACK, HOME),
        window("walk", LEAVE, HOME), window("charge", HOME, LOOP), window("idle", 0, LEAVE),
        f"@keyframes stand{{0%,{pct(LEAVE)}{{opacity:1}}{pct(LEAVE + .01)},{pct(HOME)}{{opacity:0}}"
        f"{pct(HOME + .01)},100%{{opacity:1}}}}",
        f"@keyframes step{{0%,{pct(LEAVE)}{{opacity:0}}{pct(LEAVE + .01)},{pct(HOME)}{{opacity:1}}"
        f"{pct(HOME + .01)},100%{{opacity:0}}}}",
        f"@keyframes move{{0%,{pct(LEAVE)}{{transform:translateX({DOCK_X}px)}}"
        f"{pct(END)},{pct(BACK)}{{transform:translateX({last_x}px)}}"
        f"{pct(HOME)},100%{{transform:translateX({DOCK_X}px)}}}}",
        f"@keyframes turn{{0%,{pct(END + .1)}{{transform:scaleX(1)}}{pct(BACK - .1)},{pct(HOME + .2)}"
        f"{{transform:scaleX(-1)}}{pct(HOME + .9)},100%{{transform:scaleX(1)}}}}",
        f"@keyframes battery{{0%,{pct(LEAVE)}{{transform:scaleX(1)}}{pct(HOME)}{{transform:scaleX(.18)}}"
        f"{pct(LOOP - .3)},100%{{transform:scaleX(1)}}}}",
        "@keyframes thigh{0%,100%{transform:rotate(52deg)}50%{transform:rotate(4deg)}}",
        "@keyframes shin{0%,100%{transform:rotate(-58deg)}25%{transform:rotate(-88deg)}"
        "50%{transform:rotate(-52deg)}75%{transform:rotate(-40deg)}}",
        "@keyframes bob{50%{transform:translateY(-1.2px)}}",
        f".t{{animation-duration:{LOOP}s;animation-timing-function:linear;animation-iteration-count:infinite}}",
        ".thigh{animation:thigh .56s ease-in-out infinite}.shin{animation:shin .56s ease-in-out infinite}"
        ".b{animation-delay:-.28s}.bob{animation:bob .28s ease-in-out infinite}",
        "text{font:600 11px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;fill:#8b98a8}",
        # People who turned motion off get a still picture with everything lit.
        "@media(prefers-reduced-motion:reduce){*{animation:none!important}.off{opacity:0}}",
    ]
    for name in ("patrol", "return", "charge", "idle", "stand", "step", "move", "turn", "battery"):
        css.append(f".{name}{{animation-name:{name}}}")

    still = f' style="transform:translateX({DOCK_X}px)"'
    robot = f'''<g class="t move"{still}>
<path class="t patrol off" d="M-2 -42L-8 {GRID_Y - GROUND - 6}H8L2 -42Z" fill="url(#beam)"/>
<g class="t turn">
<g class="t step off">{legs(True)}</g><g class="t stand">{legs(False)}</g>
<g class="bob">
<rect x="-25" y="-33" width="46" height="13" rx="5" fill="{BODY}"/>
<rect x="-15" y="-29" width="20" height="3" rx="1.5" fill="{ACCENT}"/>
<path d="M19 -31L26 -37" stroke="{DARK}" stroke-width="5"/>
<rect x="22" y="-43" width="15" height="11" rx="4" fill="{BODY}"/>
<rect x="30" y="-40" width="7" height="4" rx="2" fill="{DARK}"/>
<rect x="-5" y="-38" width="10" height="5" rx="1" fill="{DARK}"/>
<rect x="-4" y="-42" width="8" height="5" rx="2" fill="{BEAM}"/>
</g></g></g>'''

    unit = "contribution" if total == 1 else "contributions"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Robot dog patrolling a year of GitHub contributions: {total} {unit}">
<style>{"".join(css)}</style>
<defs><linearGradient id="beam" x1="0" y1="1" x2="0" y2="0"><stop stop-color="{BEAM}" stop-opacity=".75"/><stop offset="1" stop-color="{BEAM}" stop-opacity=".12"/></linearGradient></defs>
<rect width="{W}" height="{H}" rx="12" fill="{BACKGROUND}"/>
<g><text class="t idle off" x="{GRID_X}" y="26">ready</text><text class="t patrol off" x="{GRID_X}" y="26">scanning commits</text><text class="t return off" x="{GRID_X}" y="26">returning to dock</text><text class="t charge" x="{GRID_X}" y="26">charging</text></g>
<text x="{GRID_X + (len(weeks) - 1) * PITCH + CELL}" y="26" text-anchor="end">{total:,} {unit} in the last year</text>
{"".join(cells)}
<path d="M20 {GROUND + 1}H{W - 20}" stroke="#2b3440" stroke-width="2" stroke-linecap="round"/>
<g><rect x="18" y="{GROUND - 5}" width="66" height="6" rx="2" fill="#3a4553"/><rect x="18" y="{GROUND - 34}" width="5" height="34" rx="2" fill="#3a4553"/>
<rect x="28" y="16" width="30" height="13" rx="3.5" fill="none" stroke="{DARK}" stroke-width="1.5"/><rect x="59.5" y="20" width="2.5" height="5" rx="1" fill="{DARK}"/>
<g transform="translate(30.5 18.5)"><rect class="t battery" width="25" height="8" rx="1.5" fill="{CELLS[3]}"/></g></g>
<g fill="none" stroke-linecap="round" transform="translate(0 {GROUND})">{robot}</g>
</svg>
'''


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    data = demo() if sys.argv[1] == "--demo" else fetch(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(render(*data))
