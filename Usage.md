# Himawari Wallpaper

Download Himawari satellite imagery and set it as desktop wallpaper.

## Quick start

```powershell
# Asia-Oceania (default), level 2, auto-named file
uv run python main.py

# Higher resolution
uv run python main.py --area japan --level 4 --set

# Full Earth disk
uv run python main.py --area full --level 8 -o disk.png
```

## Zoom levels

The `--level` controls grid resolution via the URL's `{level}d` parameter:

| Level | Grid | Tiles | URL | Use case |
|---|---|---|---|---|
| `1` | 1×1 | 1 | `1d` | Full disk, low res |
| `2` | 2×2 | 4 | `2d` | Size of 1100px x 1100px |
| `4` | 4×4 | 16 | `4d` | Regional |
| `8` | 8×8 | 64 | `8d` | Country-level detail |
| `16` | 16×16 | 256 | `16d` | High detail |
| `20` | 20×20 | 400 | `20d` | Remember to keep server happy! |

Tiles outside the Earth disk (black areas) return 404 and are skipped.

## Area selection

### Predefined areas

| Area | Lat/Lng bounds |
|---|---|
| `asia-oceania` | -10°S–50°N, 90°E–170°E |
| `japan` | 25°N–48°N, 125°E–150°E |
| `australia` | 45°S–10°S, 110°E–160°E |
| `indonesia` | 15°S–10°N, 90°E–150°E |
| `full` | Full visible Earth disk |

### Custom bounding box

```powershell
uv run python main.py --bbox -10 90 50 170
# --bbox: MIN_LAT MIN_LNG MAX_LAT MAX_LNG
```

## Image output

Without `--set`, the image is saved to an auto-named file using Japan standard time (UTC+9):

```
himawari_20260716_080000_asia-oceania_L2.png
 ^prefix  ^JST datetime  ^area    ^level
```

If the file already exists, download is skipped.

Custom filename:

```powershell
uv run python main.py -o my_image.png
```

## Wallpaper

```powershell
# Save only
uv run python main.py

# Save and set as wallpaper
uv run python main.py --set
```

Only Windows is supported (uses `SystemParametersInfoW`). Wallpaper is a complex topic for Linux desktop.

## Options

| Flag | Default | Description |
|---|---|---|
| `--area` | `asia-oceania` | Predefined area name |
| `--bbox` | — | Custom lat/lng bounding box (4 floats) |
| `--level` | `2` | Zoom level (grid = level×level; URL uses `{level}d`) |
| `--output`, `-o` | auto | Custom output filename |
| `--interval` | `3.0` | Seconds between tile downloads |
| `--set`, `-s` | off | Set as Windows wallpaper |

On failure, the tool retries with double interval (up to 120s).

## Tile server

Default: `jh190005-4.kudpc.kyoto-u.ac.jp`

URL pattern: `/himawari/img/D531106/{level}d/550/{datetime}_{x}_{y}.png`

The tool probes backward in time up to 2 hours, if the latest image isn't ready yet.
