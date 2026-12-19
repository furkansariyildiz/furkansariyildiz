"""Draws a self-driving car exploring your GitHub contributions as a city (animated SVG).

Every day is a building. The car picks the busier streets, and its lidar lights up
each building it passes. Then it reverses into its parking bay and starts again.

Usage: GITHUB_TOKEN=... python patrol.py <github-user> <output.svg>
       python patrol.py --demo <output.svg>      (random sample data)
Standard library only.
"""
import json
import math
import os
import random
import sys
import urllib.request

# ---- Change these to taste -------------------------------------------------
ROAD, BLOCK = "#0d1117", "#161d27"
UNSEEN = "#222c39"                                        # days not scanned yet
CELLS = ["#1c2430", "#0f5a43", "#15895f", "#25bd80", "#74f2b4"]  # none -> most
BODY, GLASS, LIDAR, ROUTE = "#f2f5f8", "#1d2733", "#7ee7ff", "#ff8a3d"
TOP_SPEED, TURN_SPEED, ACCEL = 125, 58, 110               # pixels per second
REACH = 50                                                # lidar radius
# ----------------------------------------------------------------------------

CELL, PITCH, STREET, WEEKS_PER_BLOCK = 11, 13, 20, 5
LEFT, TOP = 44, 8
STEP = 0.1                                                # seconds per keyframe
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


# ---- City layout: streets run above day 0, below day 1, below day 4, below day 6

def cell_x(week):
    return LEFT + STREET * (week // WEEKS_PER_BLOCK + 1) + week * PITCH


def cell_y(day):
    return TOP + STREET * (1 + (day > 1) + (day > 4)) + day * PITCH


def street_y(i):
    return TOP + STREET * (i + .5) + PITCH * (0, 2, 5, 7)[i]


def avenue_x(block, weeks):
    return LEFT + STREET * (block + .5) + min(block * WEEKS_PER_BLOCK, weeks) * PITCH


# ---- Route planning

def plan(weeks):
    """Pick a street per block: out along the top half, back along the bottom half."""
    blocks = math.ceil(len(weeks) / WEEKS_PER_BLOCK)

    def busy(block, days):
        part = weeks[block * WEEKS_PER_BLOCK:(block + 1) * WEEKS_PER_BLOCK]
        return sum(level for week in part for day, level in week if day in days)

    def weave(options, locked=()):
        picks = []
        for b in range(blocks):
            first, second = options
            choice = first[0] if busy(b, first[1]) > busy(b, second[1]) else second[0]
            if picks[-2:] == [choice] * 2:                # avoid long straight runs
                choice = first[0] if choice == second[0] else second[0]
            picks.append(2 if b in locked else choice)
        return picks

    out = weave([(0, (0, 1)), (1, (2, 3))])
    # Where the car took the top street, it must return close enough to see the middle.
    back = weave([(2, (3, 4)), (3, (5, 6))], {b for b, s in enumerate(out) if s == 0})

    n = len(weeks)
    points = []
    for b in range(blocks):
        points += [(avenue_x(b, n), street_y(out[b])), (avenue_x(b + 1, n), street_y(out[b]))]
    for b in reversed(range(blocks)):
        points += [(avenue_x(b + 1, n), street_y(back[b])), (avenue_x(b, n), street_y(back[b]))]
    return points


def trace(points, radius=10):
    """Turn corner points into a dense line with rounded corners: [(x, y, is_turn)]."""
    corners = [points[0]]
    for i in range(1, len(points) - 1):
        (ax, ay), (bx, by), (cx, cy) = corners[-1], points[i], points[i + 1]
        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-6:
            corners.append(points[i])
    corners.append(points[-1])

    line = [(*corners[0], False)]

    def straight(x, y):
        px, py, _ = line[-1]
        count = max(1, round(math.hypot(x - px, y - py)))
        line.extend((px + (x - px) * k / count, py + (y - py) * k / count, False)
                    for k in range(1, count + 1))

    for a, b, c in zip(corners, corners[1:], corners[2:]):
        r = min(radius, math.dist(a, b) / 2, math.dist(b, c) / 2)
        ux, uy = (b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)
        vx, vy = (c[0] - b[0]) / math.dist(b, c), (c[1] - b[1]) / math.dist(b, c)
        straight(b[0] - ux * r, b[1] - uy * r)
        for k in range(1, 17):
            t = math.pi / 2 * k / 16
            line.append((b[0] - ux * r * (1 - math.sin(t)) + vx * r * (1 - math.cos(t)),
                         b[1] - uy * r * (1 - math.sin(t)) + vy * r * (1 - math.cos(t)), True))
    straight(*corners[-1])
    return line


def drive(line, reverse=False):
    """Follow a line within speed and acceleration limits: [(x, y, angle, distance)]."""
    gaps = [math.dist(a[:2], b[:2]) for a, b in zip(line, line[1:])]
    top = 34 if reverse else TOP_SPEED
    speed = [min(top, TURN_SPEED) if p[2] else top for p in line]
    speed[0] = speed[-1] = 4
    for i in range(1, len(line)):
        speed[i] = min(speed[i], math.sqrt(speed[i - 1] ** 2 + 2 * ACCEL * gaps[i - 1]))
    for i in reversed(range(len(line) - 1)):
        speed[i] = min(speed[i], math.sqrt(speed[i + 1] ** 2 + 2 * ACCEL * gaps[i]))

    poses, clock, travelled, due = [], 0, 0, 0
    for i, gap in enumerate(gaps):
        (ax, ay, _), (bx, by, _) = line[i], line[i + 1]
        took = gap / ((speed[i] + speed[i + 1]) / 2)
        angle = math.degrees(math.atan2(by - ay, bx - ax)) + (180 if reverse else 0)
        while due <= clock + took:
            f = (due - clock) / took
            poses.append((ax + (bx - ax) * f, ay + (by - ay) * f, angle, travelled + gap * f))
            due += STEP
        clock += took
        travelled += gap
    return poses


# ---- Drawing

def render(weeks, total):
    n = len(weeks)
    width = round(avenue_x(math.ceil(n / WEEKS_PER_BLOCK), n) + STREET / 2 + 12)
    height = round(street_y(3) + STREET / 2 + TOP)

    bay = (LEFT - 18, (street_y(1) + street_y(2)) / 2)
    avenue = avenue_x(0, n)
    route = plan(weeks)
    meet = (avenue, bay[1] - 22)                          # stop here, then reverse in
    way = trace([bay, (avenue, bay[1])] + route + [meet])
    parking = trace([meet, (avenue, bay[1]), bay])

    still = lambda pose, seconds: [pose] * round(seconds / STEP)
    poses = still((*bay, 0, 0), .8) + drive(way)
    arrived = len(poses)
    length = poses[-1][3]
    poses += still(poses[-1], .4)
    poses += [(x, y, a, length) for x, y, a, _ in drive(parking, reverse=True)]
    poses += still((*bay, 0, length), 2.2)

    angles = [poses[0][2]]                                # unwrap so turns never spin back
    for pose in poses[1:]:
        angles.append(angles[-1] + (pose[2] - angles[-1] + 180) % 360 - 180)
    loop = (len(poses) - 1) * STEP
    timing = f'dur="{loop:.1f}s" repeatCount="indefinite"'

    def track(values):
        return ";".join(values)

    num = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
    blocks, cells = [], []
    for b in range(math.ceil(n / WEEKS_PER_BLOCK)):
        count = min(WEEKS_PER_BLOCK, n - b * WEEKS_PER_BLOCK)
        for first, days in ((0, 2), (2, 3), (5, 2)):
            blocks.append(f'<rect x="{cell_x(b * WEEKS_PER_BLOCK) - 2}" y="{cell_y(first) - 2}" '
                          f'width="{count * PITCH + 2}" height="{days * PITCH + 2}" rx="4"/>')
    for w, week in enumerate(weeks):
        for day, level in week:
            x, y = cell_x(w), cell_y(day)
            rect = f'x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5"'
            if not level:
                cells.append(f'<rect {rect} fill="{CELLS[0]}"/>')
                continue
            away = [math.hypot(p[0] - x - CELL / 2, p[1] - y - CELL / 2) for p in poses[:arrived]]
            seen = next((i for i, d in enumerate(away) if d < REACH), away.index(min(away)))
            at = max(seen * STEP / loop, .001)
            cells.append(
                f'<rect {rect} class="c{level}" fill="{UNSEEN}"><animate attributeName="fill" {timing} '
                f'keyTimes="0;{at:.4f};{at + .004:.4f};{at + .02:.4f};{1 - 1.2 / loop:.4f};1" '
                f'values="{UNSEEN};{UNSEEN};#d8fbff;{CELLS[level]};{CELLS[level]};{UNSEEN}"/></rect>')

    path = "M" + "L".join(f"{num(x)} {num(y)}" for x, y, _ in way[::3] + way[-1:])
    move = track(f"{num(p[0])} {num(p[1])}" for p in poses)
    turn = track(num(a) for a in angles)
    ahead = track(num(-p[3]) for p in poses)
    by = bay[1]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Self-driving car exploring a city built from {total} GitHub contributions">
<style>@media(prefers-reduced-motion:reduce){{.moving{{display:none}}{"".join(f".c{i}{{fill:{CELLS[i]}!important}}" for i in range(1, 5))}}}</style>
<defs><radialGradient id="scan"><stop offset=".2" stop-color="{LIDAR}" stop-opacity=".14"/><stop offset="1" stop-color="{LIDAR}" stop-opacity=".02"/></radialGradient>
<linearGradient id="lamp"><stop stop-color="#fff3c4" stop-opacity=".6"/><stop offset="1" stop-color="#fff3c4" stop-opacity="0"/></linearGradient></defs>
<rect width="{width}" height="{height}" rx="12" fill="{ROAD}"/>
<g fill="{BLOCK}">{"".join(blocks)}</g>
<path d="M{LEFT - 2} {by - 10}H{LEFT - 33}V{by + 10}H{LEFT - 2}" fill="none" stroke="#4a586a" stroke-width="1.5" stroke-linejoin="round"/>
{"".join(cells)}
<g class="moving">
<path d="{path}" fill="none" stroke="{ROUTE}" stroke-width="2.5" stroke-linejoin="round" stroke-dasharray="95 {num(length + 200)}"><animate attributeName="stroke-dashoffset" {timing} values="{ahead}"/></path>
<g><animateTransform attributeName="transform" type="translate" {timing} values="{move}"/>
<circle r="{REACH}" fill="url(#scan)" stroke="{LIDAR}" stroke-opacity=".45"/>
<path d="M0 0L{REACH} 0A{REACH} {REACH} 0 0 0 {num(REACH * .77)} {num(-REACH * .64)}Z" fill="{LIDAR}" fill-opacity=".2"><animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="1.1s" repeatCount="indefinite"/></path>
<g><animateTransform attributeName="transform" type="rotate" {timing} values="{turn}"/><g transform="scale(1.15)">
<path d="M10 -4L34 -10V10L10 4Z" fill="url(#lamp)"/>
<rect x="-11" y="-6" width="22" height="12" rx="4" fill="{BODY}"/>
<path d="M3 -4.5Q6.5 0 3 4.5L0 3.5V-3.5Z" fill="{GLASS}"/><path d="M-8 -4Q-9 0 -8 4L-6 3.5V-3.5Z" fill="{GLASS}"/>
<path d="M-10.5 -4.5V-2M-10.5 2V4.5" stroke="#ff5a4f" stroke-width="1.6"/>
<circle cx="-3" r="2.4" fill="{LIDAR}" stroke="{GLASS}"/></g></g></g></g>
</svg>
'''


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    data = demo() if sys.argv[1] == "--demo" else fetch(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(render(*data))
