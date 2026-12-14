# de_dust2 — Los Angeles Crimes (Team Deathmatch)

A Dust 2 layout for **Los Angeles Crimes**, written in the game's community map
format and set up as a **Team Deathmatch** map (`Map Type:5`, `Team_Red_Editor`
for T side, `Team_Blue_Editor` for CT side).

| File | What it is |
| --- | --- |
| `Dust2_TDM.txt` | **The map.** Upload / drop this into LAC the same way as the maps on lacrimesonline.com (LTDM.txt, Nuketown.txt, …). |
| `Dust2_TDM_preview.jpg` / `.png` | Top-down plan with callouts (also what the maps site uses as the preview image). |
| `Dust2_TDM_preview.svg` | Same plan, vector version. |
| `generate_dust2.py` | The generator that builds the map (see below). |

## Installing

1. Copy `Dust2_TDM.txt` to the same place your other LAC maps live (the folder
   that already contains `LTDM.txt` / `Nuketown.txt`), or use the in-game map
   import the same way you installed those maps.
2. Host a match and pick the map. The type is already `5` (Team Deathmatch), so
   Red spawns in T spawn and Blue in CT spawn — no host setup needed.
3. The map serves its own weather (`weather{clear}`) and has four health
   pickups (A site, B site, mid, B site tick) — `mode{stay}`, heal 25.

## Specs

* Footprint: 308 × 308 world units (~96 m), 6 851 m² walkable
* 199 map objects (150 blocks, 13 point lights, 6 streetlights, 12 spawn
  markers, 5 trigger boxes, 2 UI signs, 2 containers, 3 tire + 2 road barriers)
* 6 T spawn markers, 6 CT spawn markers
* 1 m building grid, walls 5 m (11 units) / facades 8.5 m (18.7 units) tall
* Scale reference: the community maps put 1 unit at ~0.31 m (a 5.8-unit
  `WoodenFance_Editor` panel is a normal 1.8 m panel; Nuketown is ~210 units
  across). This map is authored in metres and converted with `S = 2.2`.

## The layout, callout by callout

North (negative Z) is the CT side. Coordinates are authored metres
(`x, z`), i.e. what you see in the preview.

| Callout | Where | Dust 2 role |
| --- | --- | --- |
| T Spawn | `0, 52` | south courtyard, two exits + mid |
| T Tunnels → Upper Tunnel | `-38…-54, 42…52` → `-54…-34, 26…44` | B route from T side |
| Lower Tunnel | `-44…-37, -28…26` | long covered tunnel (roofed) into B |
| B Site | `-56…-28, -58…-28` | bombsite B, "big box" crate |
| Back Plat + car | `-56…-44, -58…-48` | raised platform with a car |
| B Doors | `-28…-8, -62…-54` | CT spawn ↔ B doorway |
| CT Spawn | `-8…14, -64…-46` | north courtyard, 3 exits |
| Mid Doors | `z = -42`, gap 4.8 m | double-door chokepoint |
| Mid / Xbox | `x -4…4`, crate at `0, 6` | the long mid corridor + Xbox box |
| Short Stairs → Catwalk → A Short | `z -10…-2` east from mid, then north at `x 18…30` | A short route |
| A Site | `26…54, -58…-28` | bombsite A, "ninja" crates |
| Goose | `~48, -52` | nook behind a low wall + car |
| A Ramp (long entry) | `46…54, z = -28` | long A opens up into A site |
| Long A | `46…56, -28…36` | long corridor, blue + rust containers |
| Pit | `54…64, -34…-18` | pit behind long, tire barriers |
| Long Doors | `z = 40`, gap 6 m | T spawn ↔ long doorway |
| A Doors | `14…28, -62…-54` | CT spawn ↔ A doorway |

## Regenerating / editing

```bash
python3 generate_dust2.py
```

The script rasterises the walkable rectangles from `ROOMS` on a 1 m grid and
derives every wall and doorway from that same grid, then merges wall cells into
long blocks (70 blocks for the whole map instead of ~3 000 cells). It also
writes both previews.

It self-checks before writing: it flood-fills the walkable grid **minus the
footprints of solid props** and fails loudly if any area or spawn marker is
sealed off. Current output:

```
lines 199 | wall blocks 70 | foot print 140 x 140 m | walkable 6851 m2
connectivity: OK
```

Tweaks worth trying:

* `S = 2.2` — world units per authored metre. Raise it to stretch the whole
  map (movement distances) without changing proportions.
* `WALL_H` / `TALL_H` — wall and façade heights.
* `ROOMS` — move a corridor or widen a site; walls, doorways and the preview
  follow automatically.
* `HEIGHT_BANDS` — where the tall Dust 2 façades go.
