#!/usr/bin/env python3
"""
generate_dust2.py  --  de_dust2 for Los Angeles Crimes (Team Deathmatch)
=======================================================================

Output: de_dust2_tdm.txt  (Map Type:5, Team_Red_Editor / Team_Blue_Editor)

Authoring model
---------------
Everything below is authored in METRES on a top-down plan (x = east/west,
-z = north) and converted to LAC world units at emission time with
``S = 2.2 units per metre``.  The reference maps on lacrimesonline.com show
that one LAC unit is about 0.31 m (a 5.8-unit fence panel is a normal 1.8 m
panel; Nuketown, a ~70 m map, is ~210 units across), so 1 authored metre
here is ~0.7 in-game metres: the finished map is ~96 m across, i.e. a
slightly roomier Dust 2 -- which is what a TDM layout wants.

Layout (top-down, CT side = north):

        B SITE          CT SPAWN           A SITE
      back plat          /  |  \\            goose
          |        B doors  |  A doors         |
     B doors            mid doors          A ramp
          |              MID              catwalk/short
    lower tunnel           |                 |
          |            T mid             long A (blue, pit)
   upper tunnel            |                 |
     T tunnels -------- T SPAWN -------- long doors

Geometry is rasterised on a 1 m grid (walls, doorways, corridor joints are
all derived from the same grid), so nothing can end up sealed off.  The
validator flood-fills the walkable grid minus solid props and fails if any
area or spawn marker is unreachable.

Run:  python3 generate_dust2.py
"""

import math
import os
import struct
import zlib
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------- scale ----
S = 2.2              # LAC units per authored metre (1 unit ~ 0.31 m)
FLOOR_Y = 0.0        # top of the ground
WALL_H = 5.0         # authored metres
TALL_H = 8.5         # tall Dust 2 facades
CELL = 1.0           # authored metres per grid cell
MAPNAME = "Dust2_TDM"

X0m, X1m = -70.0, 70.0
Z0m, Z1m = -70.0, 70.0
X0, X1 = X0m * S, X1m * S
Z0, Z1 = Z0m * S, Z1m * S
NX = int(round((X1 - X0) / (CELL * S)))
NZ = int(round((Z1 - Z0) / (CELL * S)))
CELLW = CELL * S     # cell size in world units

# ------------------------------------------------------------------ palette ---
SAND_FLOOR = (0.80, 0.70, 0.51)
SAND_WALL = (0.74, 0.63, 0.45)
SAND_TALL = (0.66, 0.55, 0.38)
WOOD = (0.40, 0.27, 0.15)
WOOD_LIGHT = (0.52, 0.37, 0.20)
METAL_BLUE = (0.18, 0.31, 0.52)
METAL_RUST = (0.55, 0.28, 0.20)
CAR_BODY = (0.78, 0.76, 0.71)
CAR_DARK = (0.16, 0.18, 0.20)
PAINT = (0.62, 0.20, 0.14)
DOOR_FRAME = (0.30, 0.21, 0.13)

# --------------------------------------------------------------- walkable map -
# name, x1, x2, z1, z2   (authored metres; -z = north = CT side)
ROOMS = [
    ("T Spawn",       -14.0,  16.0,   42.0,   62.0),
    ("T Mid",          -4.0,   4.0,   18.0,   43.0),
    ("Mid",            -4.0,   4.0,  -46.0,   19.0),
    ("CT Spawn",       -8.0,  14.0,  -64.0,  -46.0),
    ("Short Stairs",    2.0,  26.0,  -10.0,   -2.0),
    ("A Short",        18.0,  30.0,  -34.0,   -2.0),
    ("A Site",         26.0,  54.0,  -58.0,  -28.0),
    ("A Doors",        14.0,  28.0,  -62.0,  -54.0),
    ("Long A",         46.0,  56.0,  -28.0,   36.0),
    ("Long Doors",     46.0,  56.0,   36.0,   46.0),
    ("T Long Link",    14.0,  52.0,   42.0,   52.0),
    ("Pit",            54.0,  64.0,  -34.0,  -18.0),
    ("B Doors",       -30.0,  -8.0,  -62.0,  -54.0),
    ("B Site",        -56.0, -28.0,  -58.0,  -28.0),
    ("Lower Tunnel",  -44.0, -37.0,  -28.0,   26.0),
    ("Upper Tunnel",  -54.0, -34.0,   26.0,   44.0),
    ("T Tunnel Link", -38.0, -14.0,   42.0,   52.0),
]

# accent (tall) wall bands -- only applied to non-walkable cells
HEIGHT_BANDS = [
    ((-8.0,  -4.0, -44.0,  16.0), TALL_H),   # mid west wall
    (( 4.0,   8.0, -44.0,  16.0), TALL_H),   # mid east wall
    ((42.0,  46.0, -26.0,  34.0), TALL_H),   # the long-A wall
    ((56.0,  60.0, -14.0,  34.0), TALL_H),   # long east wall
    ((26.0,  54.0, -64.0, -58.0), TALL_H),   # A site back wall
    ((-62.0, -56.0, -58.0, -28.0), TALL_H),  # B site west wall
    ((-56.0, -28.0, -64.0, -58.0), TALL_H),  # B site back wall
    (( 4.0,  26.0, -14.0, -10.0), TALL_H),   # wall between mid and short
    ((-16.0,  16.0,  62.0,  68.0), TALL_H),  # behind T spawn
    ((-10.0,  16.0, -70.0, -64.0), TALL_H),  # behind CT spawn
]

# --------------------------------------------------------------------- grid ---
def make_grid():
    walk = [[False] * NX for _ in range(NZ)]
    for _, x1, x2, z1, z2 in ROOMS:
        i0 = int(math.floor((x1 * S - X0) / CELLW))
        i1 = int(math.ceil((x2 * S - X0) / CELLW))
        k0 = int(math.floor((z1 * S - Z0) / CELLW))
        k1 = int(math.ceil((z2 * S - Z0) / CELLW))
        for k in range(max(0, k0), min(NZ, k1)):
            row = walk[k]
            for i in range(max(0, i0), min(NX, i1)):
                row[i] = True
    return walk


def dist_to_walkable(walk, maxd=2):
    d = [[10 ** 6] * NX for _ in range(NZ)]
    q = deque()
    for k in range(NZ):
        for i in range(NX):
            if walk[k][i]:
                d[k][i] = 0
                q.append((i, k))
    while q:
        i, k = q.popleft()
        cd = d[k][i]
        if cd >= maxd:
            continue
        for di in (-1, 0, 1):
            for dk in (-1, 0, 1):
                ni, nk = i + di, k + dk
                if 0 <= ni < NX and 0 <= nk < NZ and d[nk][ni] > cd + 1:
                    d[nk][ni] = cd + 1
                    q.append((ni, nk))
    return d


def cell_height(walk, dist):
    """Height (world units) of the wall block emitted per cell; 0 = none."""
    h = [[0.0] * NX for _ in range(NZ)]
    for k in range(NZ):
        for i in range(NX):
            if not walk[k][i] and 0 < dist[k][i] <= 2:
                h[k][i] = WALL_H * S
    for (x1, x2, z1, z2), hh in HEIGHT_BANDS:
        i0 = max(0, int(math.floor((x1 * S - X0) / CELLW)))
        i1 = min(NX, int(math.ceil((x2 * S - X0) / CELLW)))
        k0 = max(0, int(math.floor((z1 * S - Z0) / CELLW)))
        k1 = min(NZ, int(math.ceil((z2 * S - Z0) / CELLW)))
        for k in range(k0, k1):
            for i in range(i0, i1):
                if not walk[k][i] and h[k][i] > 0.0:
                    h[k][i] = max(h[k][i], hh * S)
    return h


def merge_cells(cells):
    used = set()
    rects = []
    for k in range(NZ):
        for i in range(NX):
            if (i, k) in cells and (i, k) not in used:
                j = i
                while (j + 1, k) in cells and (j + 1, k) not in used:
                    j += 1
                kk = k
                while True:
                    nk = kk + 1
                    if not all((ii, nk) in cells and (ii, nk) not in used
                               for ii in range(i, j + 1)):
                        break
                    kk = nk
                for kx in range(k, kk + 1):
                    for ii in range(i, j + 1):
                        used.add((ii, kx))
                rects.append((i, j + 1, k, kk + 1))
    return rects


# ------------------------------------------------------------------ emit fmt ---
def n(v):
    if abs(v) < 0.05:
        v = 0.0
    return "%.1f" % v


def col(c, jitter=0.0):
    return "color{%.2f,%.2f,%.2f}" % (
        min(1.0, max(0.0, c[0] + jitter)),
        min(1.0, max(0.0, c[1] + jitter)),
        min(1.0, max(0.0, c[2] + jitter)))


def noise(x, z):
    v = (math.sin(x * 12.9898 + z * 78.233) * 43758.5453) % 1.0
    return (v - 0.5) * 0.05


OBJ = []      # emitted map lines
PROPS = []    # world-unit footprints for validation + previews


def obj(line):
    OBJ.append(line)


def world_block(x1, x2, z1, z2, h, y_base=FLOOR_Y, color=SAND_WALL, jit=0.0):
    """Block from world-unit bounds (used by the grid walls)."""
    cx, cz = (x1 + x2) / 2.0, (z1 + z2) / 2.0
    obj("Block_Scalable_Editor:%s,%s,%s:0.0,0.0,0.0:%s,%s,%s:%s"
        % (n(cx), n(y_base + h / 2.0), n(cz), n((x2 - x1) / 2.0), n(h / 2.0),
           n((z2 - z1) / 2.0), col(color, jit + noise(cx, cz))))


def block(x1, x2, z1, z2, h, y_base=FLOOR_Y, color=SAND_WALL, jit=0.0,
          record=None):
    """Block authored in metres."""
    world_block(x1 * S, x2 * S, z1 * S, z2 * S, h * S, y_base * S, color, jit)
    if record:
        PROPS.append((x1 * S, x2 * S, z1 * S, z2 * S, record))


def prop(name, x, y, z, ry=0.0, sx=1.0, sy=1.0, sz=1.0, extra="",
         footprint=None):
    obj("%s:%s,%s,%s:0.0,%s,0.0:%s,%s,%s:%s"
        % (name, n(x * S), n(y * S), n(z * S), n(ry), n(sx), n(sy), n(sz),
           extra if extra else " "))
    if footprint:
        PROPS.append(footprint)


def crate(x, z, w=2.2, d=2.2, h=1.3, y=FLOOR_Y, tint=0.0):
    block(x - w / 2, x + w / 2, z - d / 2, z + d / 2, h, y_base=y, color=WOOD,
          jit=tint, record="crate")
    block(x - w / 2 + 0.12, x + w / 2 - 0.12, z - d / 2 + 0.12, z + d / 2 - 0.12,
          0.12, y_base=y + h, color=WOOD_LIGHT)


def container(x, z, color=METAL_BLUE, ry=90.0):
    """Fixed-size game container (~6.1 m x 2.4 m)."""
    half_long, half_short = 3.05 * S, 1.22 * S
    if ry % 180 == 90:
        foot = (x * S - half_short, x * S + half_short,
                z * S - half_long, z * S + half_long)
    else:
        foot = (x * S - half_long, x * S + half_long,
                z * S - half_short, z * S + half_short)
    obj("Container_White_Editor:%s,%s,%s:0.0,%s,0.0:1.0,1.0,1.0:%s"
        % (n(x * S), n(FLOOR_Y), n(z * S), n(ry), col(color)))
    PROPS.append(foot + ("container",))


def car(x, z, ry=0.0, y=FLOOR_Y):
    """Block-built sedan (~4.4 m x 2.0 m)."""
    if ry % 180 == 90:
        x1, x2, z1, z2 = x - 1.0, x + 1.0, z - 2.2, z + 2.2
        c1, c2, d1, d2 = x - 0.85, x + 0.85, z - 1.1, z + 1.1
        wx, wz = 1.0, 2.2
    else:
        x1, x2, z1, z2 = x - 2.2, x + 2.2, z - 1.0, z + 1.0
        c1, c2, d1, d2 = x - 1.1, x + 1.1, z - 0.85, z + 0.85
        wx, wz = 2.2, 1.0
    block(x1, x2, z1, z2, 0.55, y_base=y + 0.15, color=CAR_BODY)
    block(c1, c2, d1, d2, 0.50, y_base=y + 0.70, color=CAR_DARK)
    block(x1 + 0.15, x2 - 0.15, z1 + 0.15, z2 - 0.15, 0.14,
          y_base=y + 0.55, color=CAR_BODY)
    for sx_, sz_ in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        cx = x + sx_ * (wx / 2 - 0.25)
        cz = z + sz_ * (wz / 2 - 0.25)
        block(cx - 0.35, cx + 0.35, cz - 0.35, cz + 0.35, 0.55,
              y_base=y, color=CAR_DARK)
    PROPS.append((x1 * S, x2 * S, z1 * S, z2 * S, "car"))


def light(x, z, y=4.5, color=(1.0, 0.93, 0.80), size=110.0):
    obj("Point_Light_Editor:%s,%s,%s:0.0,0.0,0.0:%s,%s,%s:%s"
        % (n(x * S), n((FLOOR_Y + y) * S), n(z * S), n(size), n(1.0),
           n(size), col(color)))


def streetlight(x, z):
    obj("StreetLight_Editor:%s,%s,%s:0.0,0.0,0.0:1.0,1.0,1.0: "
        % (n(x * S), n(FLOOR_Y), n(z * S)))
    PROPS.append((x * S - 1, x * S + 1, z * S - 1, z * S + 1, "light"))


def sign(x, z, ry, text, y=5.0):
    obj("UI_Scalable_Editor:%s,%s,%s:0.0,%s,0.0:%s,%s,%s:<font=pricedown> "
        "<color=white>%s</color>"
        % (n(x * S), n((FLOOR_Y + y) * S), n(z * S), n(ry), n(9.0 * S),
           n(3.0 * S), n(1.0), text))


def spawn_marker(team, x, z, ry):
    obj("%s:%s,%s,%s:0.0,%s,0.0:1.0,1.0,1.0: "
        % (team, n(x * S), n(FLOOR_Y), n(z * S), n(ry)))
    PROPS.append((x * S - 1.5, x * S + 1.5, z * S - 1.5, z * S + 1.5,
                  "spawn_red" if team == "Team_Red_Editor" else "spawn_blue"))


def doorway(axis, pos, cross1, cross2, gap, thickness=1.0, wall_h=WALL_H):
    """Door frame with a walkable opening (axis = passage direction)."""
    mid = (cross1 + cross2) / 2.0
    half = gap / 2.0
    for a, b in ((cross1, mid - half), (mid + half, cross2)):
        if b - a > 0.05:
            if axis == "ns":
                block(a, b, pos - thickness / 2, pos + thickness / 2, wall_h,
                      color=DOOR_FRAME, record="door")
            else:
                block(pos - thickness / 2, pos + thickness / 2, a, b, wall_h,
                      color=DOOR_FRAME, record="door")
    if axis == "ns":
        block(mid - half, mid + half, pos - thickness / 2, pos + thickness / 2,
              0.9, y_base=FLOOR_Y + wall_h - 0.9, color=DOOR_FRAME)
    else:
        block(pos - thickness / 2, pos + thickness / 2, mid - half, mid + half,
              0.9, y_base=FLOOR_Y + wall_h - 0.9, color=DOOR_FRAME)


# --------------------------------------------------------------------- build --
def header():
    return [
        "Map Type:5",
        "Spawn Point:%s,%s,%s" % (n(1.0 * S), n(FLOOR_Y + 0.3), n(52.0 * S)),
        "Holo Sign:0.0, 0.0, 0.0*",
        "Camera Pos:%s,%s,%s:22.0, 225.0, 0.0"
        % (n(-58.0 * S), n((FLOOR_Y + 42.0) * S), n(96.0 * S)),
    ]


def build():
    walk = make_grid()
    dist = dist_to_walkable(walk)
    hts = cell_height(walk, dist)

    # ground slab
    world_block(X0, X1, Z0, Z1, 2.0 * S, FLOOR_Y - 2.0 * S, SAND_FLOOR, 0.0)

    # walls, merged per height class
    by_height = {}
    for k in range(NZ):
        for i in range(NX):
            if hts[k][i] > 0:
                by_height.setdefault(round(hts[k][i], 2), set()).add((i, k))
    wall_blocks = 0
    for h, cells in sorted(by_height.items()):
        base = SAND_TALL if h > WALL_H * S + 0.1 else SAND_WALL
        for (i0, i1, k0, k1) in merge_cells(cells):
            world_block(X0 + i0 * CELLW, X0 + i1 * CELLW,
                        Z0 + k0 * CELLW, Z0 + k1 * CELLW, h, FLOOR_Y, base)
            wall_blocks += 1

    # ------- site paint ----------------------------------------------------
    block(30, 50, -54, -32, 0.06, color=PAINT)
    block(-52, -32, -54, -32, 0.06, color=PAINT)
    for cx, cz in ((40.0, -43.0), (-42.0, -43.0)):
        block(cx - 2.6, cx + 2.6, cz - 0.35, cz + 0.35, 0.09,
              y_base=FLOOR_Y + 0.06, color=(0.90, 0.87, 0.80))
        block(cx - 0.35, cx + 0.35, cz - 2.6, cz + 2.6, 0.09,
              y_base=FLOOR_Y + 0.06, color=(0.90, 0.87, 0.80))

    # ------- doors ---------------------------------------------------------
    doorway("ns", -42.0, -4.0, 4.0, 4.8)          # mid doors
    doorway("ew", -19.0, -62.0, -54.0, 4.8)       # B doors
    doorway("ew", 21.0, -62.0, -54.0, 4.8)        # A doors
    doorway("ns", 40.0, 46.0, 56.0, 6.0)          # long doors

    # ------- T spawn -------------------------------------------------------
    crate(-11.5, 46.0, 2.0, 2.0, 1.2)
    crate(-9.0, 47.4, 1.4, 1.4, 0.7)
    crate(13.0, 58.0, 2.4, 2.4, 1.5)
    streetlight(-11.5, 57.5)
    streetlight(13.5, 51.5)
    sign(0.0, 46.0, 180.0,
         "DE_DUST2  |TEAM DEATHMATCH|MID ^  LONG A >|B TUNNELS <  A SITE ^")

    # ------- CT spawn ------------------------------------------------------
    crate(9.5, -56.0, 2.0, 2.0, 1.2)
    crate(11.8, -57.8, 1.3, 1.3, 0.7)
    crate(-4.5, -60.4, 2.2, 2.2, 1.4)
    streetlight(-6.5, -57.5)
    streetlight(13.0, -60.0)
    sign(2.0, -50.0, 0.0,
         "CT SPAWN  |DE_DUST2 TDM|A SITE >   < B SITE|MID v (mid doors)")

    # ------- mid -----------------------------------------------------------
    crate(0.0, 6.0, 3.0, 3.0, 1.5)                 # Xbox
    crate(2.2, -16.0, 1.6, 1.6, 0.9)               # small mid box

    # ------- catwalk / short ----------------------------------------------
    crate(9.0, -6.0, 1.8, 1.8, 1.0)

    # ------- A site --------------------------------------------------------
    car(31.0, -40.0)                               # A car
    crate(50.0, -33.0, 2.4, 2.4, 1.4)               # ninja corner
    crate(49.6, -35.8, 1.6, 1.6, 0.8)
    block(30.0, 31.2, -37.0, -30.0, 1.05, color=WOOD, record="prop")
    block(35.0, 45.0, -41.5, -40.5, 1.0, color=SAND_WALL, record="prop")
    car(47.0, -52.0, ry=90.0)                      # car by goose
    block(40.0, 40.8, -56.0, -48.0, 1.2, color=SAND_WALL, record="prop")
    light(40.0, -44.0)
    streetlight(28.5, -32.5)

    # ------- long A --------------------------------------------------------
    container(51.0, 10.0, METAL_BLUE, ry=90.0)     # the blue container
    container(50.5, -8.0, METAL_RUST, ry=90.0)
    crate(47.8, 27.0, 1.8, 1.8, 0.9)
    crate(54.0, 31.0, 1.6, 1.6, 1.1)
    prop("Road_Barrier_Editor", 51.0, FLOOR_Y, -24.0, ry=90.0,
         footprint=(51.0 * S - 1.2, 51.0 * S + 1.2, -24.0 * S - 4.2,
                    -24.0 * S + 4.2, "prop"))
    prop("Tire_Barrier_Editor", 61.0, FLOOR_Y, -32.0,
         footprint=(61.0 * S - 2.4, 61.0 * S + 2.4, -32.0 * S - 2.4,
                    -32.0 * S + 2.4, "prop"))
    prop("Tire_Barrier_Editor", 62.0, FLOOR_Y, -22.0,
         footprint=(62.0 * S - 2.4, 62.0 * S + 2.4, -22.0 * S - 2.4,
                    -22.0 * S + 2.4, "prop"))
    crate(59.0, -26.0, 1.8, 1.8, 1.0)
    light(51.0, 20.0)
    light(52.0, -14.0)
    light(60.0, -26.0)                              # pit

    # ------- B site --------------------------------------------------------
    block(-56, -44, -58, -48, 0.5, color=SAND_FLOOR, record="plat")
    car(-50.0, -53.0, ry=90.0, y=FLOOR_Y + 0.5)     # car on the back plat
    crate(-34.0, -40.0, 3.0, 3.0, 2.2)              # big box
    crate(-30.0, -31.0, 2.0, 2.0, 1.1)
    block(-44.0, -34.0, -34.0, -33.0, 1.0, color=SAND_WALL, record="prop")
    light(-40.0, -40.0)
    streetlight(-30.0, -54.0)

    # ------- tunnels -------------------------------------------------------
    # lower tunnel is covered, like Dust 2's
    block(-44.4, -36.6, -28.4, 26.4, 0.4, y_base=4.0, color=(0.58, 0.48, 0.34))
    crate(-50.0, 36.0, 2.2, 2.2, 1.2)
    prop("Road_Barrier_Editor", -47.0, FLOOR_Y, 30.0, ry=90.0,
         footprint=(-47.0 * S - 1.2, -47.0 * S + 1.2, 30.0 * S - 4.2,
                    30.0 * S + 4.2, "prop"))
    prop("Tire_Barrier_Editor", -42.8, FLOOR_Y, 6.0,
         footprint=(-42.8 * S - 2.4, -42.8 * S + 2.4, 6.0 * S - 2.4,
                    6.0 * S + 2.4, "prop"))
    light(-40.0, 10.0, y=3.5)
    light(-42.0, 34.0, y=3.5)

    # ------- health pickups -------------------------------------------------
    for x, z in ((40.0, -16.0), (-40.0, 0.0), (0.0, 22.0), (-40.0, -46.0)):
        obj("Trigger_Box_Editor:%s,%s,%s:0.0,0.0,0.0:%s,%s,%s:"
            "mode{stay}|draw{health}|player{heal*25}"
            % (n(x * S), n((FLOOR_Y + 1.5) * S), n(z * S), n(1.5 * S),
               n(1.5 * S), n(1.5 * S)))

    # ------- clear weather over the whole map -------------------------------
    obj("Trigger_Box_Editor:0.0,10.0,0.0:0.0,0.0,0.0:%s,12.0,%s:"
        "mode{loop}|weather{clear}" % (n(160.0), n(160.0)))

    # ------- lights ---------------------------------------------------------
    for x, z in ((0.0, 20.0), (0.0, -22.0), (-40.0, -6.0), (2.0, 52.0),
                 (2.0, -54.0), (-46.0, -46.0)):
        light(x, z)

    # ------- spawn markers ---------------------------------------------------
    for x in (-10.0, -2.0, 6.0, 14.0):
        spawn_marker("Team_Red_Editor", x, 52.0, 180.0)
    for x in (-4.0, 4.0):
        spawn_marker("Team_Red_Editor", x, 58.0, 180.0)
    for x in (-6.0, -1.0, 4.0, 9.0):
        spawn_marker("Team_Blue_Editor", x, -50.0, 0.0)
    for x in (-4.0, 3.0):
        spawn_marker("Team_Blue_Editor", x, -57.0, 0.0)

    return walk, wall_blocks


# -------------------------------------------------------------------- checks --
def cell_of_world(x, z):
    return (int(math.floor((x - X0) / CELLW)), int(math.floor((z - Z0) / CELLW)))


def validation_grid(walk):
    grid = [row[:] for row in walk]
    for x1, x2, z1, z2, kind in PROPS:
        if kind in ("plat", "light") or kind.startswith("spawn_"):
            continue
        i0 = max(0, int(math.floor((x1 - X0) / CELLW)))
        i1 = min(NX, int(math.ceil((x2 - X0) / CELLW)))
        k0 = max(0, int(math.floor((z1 - Z0) / CELLW)))
        k1 = min(NZ, int(math.ceil((z2 - Z0) / CELLW)))
        for k in range(k0, k1):
            for i in range(i0, i1):
                grid[k][i] = False
    return grid


def flood(walk, start):
    seen = [[False] * NX for _ in range(NZ)]
    i0, k0 = start
    if not walk[k0][i0]:
        return seen, 0
    seen[k0][i0] = True
    q = deque([start])
    total = 0
    while q:
        i, k = q.popleft()
        total += 1
        for di, dk in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nk = i + di, k + dk
            if 0 <= ni < NX and 0 <= nk < NZ and walk[nk][ni] and not seen[nk][ni]:
                seen[nk][ni] = True
                q.append((ni, nk))
    return seen, total


def validate(walk):
    problems = []
    grid = validation_grid(walk)
    seen, reach = flood(grid, cell_of_world(0.0, 50.0 * S))
    total = sum(sum(1 for v in row if v) for row in grid)
    if total != reach:
        problems.append("%d walkable cell(s) unreachable (props sealing a path?)"
                        % (total - reach))
    checks = {
        "A site": (40.0, -36.0), "B site": (-40.0, -46.0),
        "CT spawn": (2.0, -55.0), "Long A": (51.0, 0.0), "Pit": (60.0, -26.0),
        "Upper tunnel": (-44.0, 36.0), "Lower tunnel": (-40.0, 8.0),
        "Catwalk": (24.0, -20.0), "Mid": (0.0, -20.0), "T spawn": (1.0, 55.0),
        "A doors": (21.0, -58.0), "B doors": (-19.0, -58.0),
        "Mid doors": (0.0, -42.0), "Long doors": (51.0, 41.0),
    }
    for name, (x, z) in checks.items():
        i, k = cell_of_world(x * S, z * S)
        if not (0 <= i < NX and 0 <= k < NZ and seen[k][i]):
            problems.append("%s is not reachable" % name)
    for x1, x2, z1, z2, kind in PROPS:
        if not kind.startswith("spawn_"):
            continue
        cx, cz = (x1 + x2) / 2.0, (z1 + z2) / 2.0
        i, k = cell_of_world(cx, cz)
        if not (0 <= i < NX and 0 <= k < NZ and grid[k][i]):
            problems.append("spawn marker at %.1f,%.1f is blocked" % (cx, cz))
            continue
        for ni, nk in ((i + 1, k), (i - 1, k), (i, k + 1), (i, k - 1)):
            if not (0 <= ni < NX and 0 <= nk < NZ and grid[nk][ni]):
                problems.append("spawn marker at %.1f,%.1f is cramped"
                                % (cx, cz))
                break
    return problems


# ------------------------------------------------------------------ previews --
FONT = {
    "A": ".###.|#...#|#...#|#####|#...#|#...#|#...#",
    "B": "####.|#...#|#...#|####.|#...#|#...#|####.",
    "C": ".###.|#...#|#....|#....|#....|#...#|.###.",
    "D": "####.|#...#|#...#|#...#|#...#|#...#|####.",
    "E": "#####|#....|#....|####.|#....|#....|#####",
    "F": "#####|#....|#....|####.|#....|#....|#....",
    "G": ".###.|#...#|#....|#.###|#...#|#...#|.###.",
    "H": "#...#|#...#|#...#|#####|#...#|#...#|#...#",
    "I": "#####|..#..|..#..|..#..|..#..|..#..|#####",
    "J": "..###|...#.|...#.|...#.|#..#.|#..#.|.##..",
    "K": "#...#|#..#.|#.#..|##...|#.#..|#..#.|#...#",
    "L": "#....|#....|#....|#....|#....|#....|#####",
    "M": "#...#|##.##|#.#.#|#...#|#...#|#...#|#...#",
    "N": "#...#|##..#|#.#.#|#..##|#...#|#...#|#...#",
    "O": ".###.|#...#|#...#|#...#|#...#|#...#|.###.",
    "P": "####.|#...#|#...#|####.|#....|#....|#....",
    "Q": ".###.|#...#|#...#|#...#|#.#.#|#..#.|.##.#",
    "R": "####.|#...#|#...#|####.|#.#..|#..#.|#...#",
    "S": ".####|#....|#....|.###.|....#|....#|####.",
    "T": "#####|..#..|..#..|..#..|..#..|..#..|..#..",
    "U": "#...#|#...#|#...#|#...#|#...#|#...#|.###.",
    "V": "#...#|#...#|#...#|#...#|#...#|.#.#.|..#..",
    "W": "#...#|#...#|#...#|#.#.#|#.#.#|##.##|#...#",
    "X": "#...#|#...#|.#.#.|..#..|.#.#.|#...#|#...#",
    "Y": "#...#|#...#|.#.#.|..#..|..#..|..#..|..#..",
    "Z": "#####|....#|...#.|..#..|.#...|#....|#####",
    "0": ".###.|#...#|#..##|#.#.#|##..#|#...#|.###.",
    "1": "..#..|.##..|..#..|..#..|..#..|..#..|.###.",
    "2": ".###.|#...#|....#|...#.|..#..|.#...|#####",
    "3": "####.|....#|....#|.###.|....#|....#|####.",
    "4": "...#.|..##.|.#.#.|#..#.|#####|...#.|...#.",
    "5": "#####|#....|####.|....#|....#|#...#|.###.",
    "6": "..##.|.#...|#....|####.|#...#|#...#|.###.",
    "7": "#####|....#|...#.|..#..|.#...|.#...|.#...",
    "8": ".###.|#...#|#...#|.###.|#...#|#...#|.###.",
    "9": ".###.|#...#|#...#|.####|....#|...#.|.##..",
    " ": ".....|.....|.....|.....|.....|.....|.....",
    "-": ".....|.....|.....|#####|.....|.....|.....",
    "/": "....#|...#.|...#.|..#..|.#...|.#...|#....",
    ".": ".....|.....|.....|.....|.....|..##.|..##.",
    ">": ".#...|..#..|...#.|....#|...#.|..#..|.#...",
    "<": "...#.|..#..|.#...|#....|.#...|..#..|...#.",
    "^": "..#..|.#.#.|#...#|.....|.....|.....|.....",
    "'": "..#..|..#..|.....|.....|.....|.....|.....",
    "(": "...#.|..#..|.#...|.#...|.#...|..#..|...#.",
    ")": ".#...|..#..|...#.|...#.|...#.|..#..|.#...",
}


class Canvas:
    def __init__(self, w, h, bg=(26, 26, 30)):
        self.w, self.h = w, h
        self.px = bytearray()
        for _ in range(w * h):
            self.px += bytes(bg)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            o = (y * self.w + x) * 3
            self.px[o:o + 3] = bytes(c)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.set(x, y, c)

    def text(self, x, y, txt, c=(20, 16, 10), scale=2):
        cx = x
        for ch in txt.upper():
            for ry, row in enumerate(FONT.get(ch, FONT[" "]).split("|")):
                for rx, bit in enumerate(row):
                    if bit == "#":
                        for sy in range(scale):
                            for sx in range(scale):
                                self.set(int(cx + rx * scale + sx),
                                         int(y + ry * scale + sy), c)
            cx += 6 * scale

    def save_png(self, path):
        raw = bytearray()
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * self.w * 3:(y + 1) * self.w * 3]

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n" +
               chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0,
                                          0, 0)) +
               chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
               chunk(b"IEND", b""))
        open(path, "wb").write(png)


LABELS = {
    "T SPAWN": (1.0, 50.0), "CT SPAWN": (2.0, -52.0), "MID": (0.0, -14.0),
    "MID DOORS": (-9.5, -42.0), "XBOX": (5.0, 6.0),
    "CATWALK": (10.0, -6.0), "A SHORT": (24.0, -20.0),
    "A SITE": (40.0, -35.0), "GOOSE": (48.0, -52.0),
    "LONG DOORS": (51.0, 43.0), "LONG A": (51.0, 14.0),
    "BLUE": (51.0, 6.0), "PIT": (60.0, -28.0), "A DOORS": (21.0, -58.0),
    "B DOORS": (-19.0, -58.0), "B SITE": (-40.0, -40.0),
    "BACK PLAT": (-50.0, -53.0), "UPPER TUNNEL": (-44.0, 35.0),
    "LOWER TUNNEL": (-40.0, 8.0), "T TUNNELS": (-26.0, 47.0),
}


def render_previews(walk, hts):
    SC = 8.0 / S                      # pixels per world unit
    M = 16
    w = int((X1 - X0) * SC) + 2 * M
    h = int((Z1 - Z0) * SC) + 2 * M + 26
    cv = Canvas(w, h, (22, 22, 26))

    def px(xw):
        return M + (xw - X0) * SC

    def pz(zw):
        return M + 26 + (zw - Z0) * SC

    cells = {(i, k) for k in range(NZ) for i in range(NX) if hts[k][i] > 0}
    for (i0, i1, k0, k1) in merge_cells(cells):
        cv.rect(px(X0 + i0 * CELLW), pz(Z0 + k0 * CELLW),
                px(X0 + i1 * CELLW) - 1, pz(Z0 + k1 * CELLW) - 1, (92, 76, 52))
    cells = {(i, k) for k in range(NZ) for i in range(NX) if walk[k][i]}
    for (i0, i1, k0, k1) in merge_cells(cells):
        cv.rect(px(X0 + i0 * CELLW), pz(Z0 + k0 * CELLW),
                px(X0 + i1 * CELLW) - 1, pz(Z0 + k1 * CELLW) - 1,
                (216, 196, 154))
    kinds = {"crate": (107, 74, 40), "container": (57, 96, 143),
             "car": (185, 182, 174), "prop": (62, 62, 62),
             "plat": (201, 177, 131), "door": (74, 53, 32),
             "light": (120, 120, 96)}
    for x1, x2, z1, z2, kind in PROPS:
        c = kinds.get(kind)
        if c:
            cv.rect(px(x1), pz(z1), px(x2) - 1, pz(z2) - 1, c)
    for x1, x2, z1, z2, kind in PROPS:
        if kind.startswith("spawn_"):
            c = (214, 58, 58) if kind == "spawn_red" else (58, 118, 214)
            cv.rect(px((x1 + x2) / 2) - 3, pz((z1 + z2) / 2) - 3,
                    px((x1 + x2) / 2) + 3, pz((z1 + z2) / 2) + 3, c)
    for text, (x, z) in LABELS.items():
        cv.text(px(x * S) - len(text) * 6, pz(z * S) - 7, text,
                (24, 18, 10), scale=2)
    cv.text(M, 8, "DE DUST 2 - LAC TDM", (232, 216, 176), scale=2)
    cv.text(w - M - 168, 8, "CT NORTH / T SOUTH", (150, 140, 120), scale=1)
    cv.save_png(os.path.join(HERE, MAPNAME + "_preview.png"))

    # ---- SVG ----
    W, H = (X1 - X0) * SC + 40, (Z1 - Z0) * SC + 40

    def sx(xw):
        return 20 + (xw - X0) * SC

    def sz(zw):
        return 20 + (zw - Z0) * SC

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#1b1b1f"/>']
    out.append('<g fill="#5c4c34">')
    cells = {(i, k) for k in range(NZ) for i in range(NX) if hts[k][i] > 0}
    for (i0, i1, k0, k1) in merge_cells(cells):
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>'
                   % (sx(X0 + i0 * CELLW), sz(Z0 + k0 * CELLW),
                      (i1 - i0) * CELLW * SC, (k1 - k0) * CELLW * SC))
    out.append('</g><g fill="#d8c49a">')
    cells = {(i, k) for k in range(NZ) for i in range(NX) if walk[k][i]}
    for (i0, i1, k0, k1) in merge_cells(cells):
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>'
                   % (sx(X0 + i0 * CELLW), sz(Z0 + k0 * CELLW),
                      (i1 - i0) * CELLW * SC, (k1 - k0) * CELLW * SC))
    out.append('</g>')
    fills = {"crate": "#6b4a28", "container": "#39608f", "car": "#b9b6ae",
             "prop": "#3e3e3e", "plat": "#c9b183", "door": "#4a3520",
             "light": "#787860"}
    for x1, x2, z1, z2, kind in PROPS:
        f = fills.get(kind)
        if f:
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                       'fill="%s" stroke="#000" stroke-width=".4"/>'
                       % (sx(x1), sz(z1), (x2 - x1) * SC, (z2 - z1) * SC, f))
    for x1, x2, z1, z2, kind in PROPS:
        if kind.startswith("spawn_"):
            f = "#e33b3b" if kind == "spawn_red" else "#3b7de3"
            out.append('<circle cx="%.1f" cy="%.1f" r="4.2" fill="%s" '
                       'stroke="#000" stroke-width=".5"/>'
                       % (sx((x1 + x2) / 2), sz((z1 + z2) / 2), f))
    for text, (x, z) in LABELS.items():
        out.append('<text x="%.1f" y="%.1f" font-family="Helvetica,Arial" '
                   'font-size="11" font-weight="bold" fill="#12100c" '
                   'text-anchor="middle">%s</text>' % (sx(x * S), sz(z * S),
                                                       text))
    out.append('<text x="20" y="14" font-family="Helvetica,Arial" '
               'font-size="14" font-weight="bold" fill="#e8d9b0">de_dust2 '
               '(LAC TDM) - CT side is north</text>')
    out.append('</svg>')
    open(os.path.join(HERE, MAPNAME + "_preview.svg"), "w",
         encoding="utf-8").write("\n".join(out))


# ---------------------------------------------------------------------- main --
def main():
    OBJ[:] = []
    PROPS[:] = []
    walk, wall_blocks = build()
    problems = validate(walk)

    lines = header() + OBJ
    out_path = os.path.join(HERE, MAPNAME + ".txt")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    hts = cell_height(walk, dist_to_walkable(walk))
    render_previews(walk, hts)

    area = sum(sum(1 for v in row if v) for row in walk) * CELL ** 2
    types = {}
    for ln in lines:
        t = ln.split(":", 1)[0]
        types[t] = types.get(t, 0) + 1
    print("lines %d | wall blocks %d | foot print %.0f x %.0f m | walkable %.0f m2"
          % (len(lines), wall_blocks, (X1 - X0) / S, (Z1 - Z0) / S, area))
    for t in sorted(types, key=lambda k: -types[k]):
        print("  %-28s %d" % (t, types[t]))
    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print("  -", p)
    else:
        print("\nconnectivity: OK")
    print("wrote", out_path)


if __name__ == "__main__":
    main()
