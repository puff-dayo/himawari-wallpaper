import argparse
import asyncio
import io
import math
import os
import sys
from datetime import datetime, timezone, timedelta

JST = timezone(timedelta(hours=9), "JST")

import httpx
from PIL import Image


SERVER = "jh190005-4.kudpc.kyoto-u.ac.jp"
VERSION = "D531106"
TILE_SIZE = 550
REFERER = "https://himawari.asia/himawari8-image.htm"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": REFERER}
EARTH_R = 6371.0
SAT_H = 35786.0
SAT_LON = 140.7
EARTH_ANG = math.asin(EARTH_R / (EARTH_R + SAT_H))

AREAS = {
    "asia-oceania": (-10, 90, 50, 170),
    "japan": (25, 125, 48, 150),
    "australia": (-45, 110, -10, 160),
    "indonesia": (-15, 90, 10, 150),
    "full": None,
}


def latlng_to_scan(lat: float, lng: float) -> tuple[float, float] | None:
    lat_r = math.radians(lat)
    lng_r = math.radians(lng)
    rr = EARTH_R / (EARTH_R + SAT_H)
    d = lng_r - math.radians(SAT_LON)
    c = math.cos(lat_r) * math.cos(d)
    if c <= rr:
        return None
    x = math.atan2(math.cos(lat_r) * math.sin(d), c - rr)
    y = math.asin(math.sin(lat_r) / math.sqrt(1 - rr**2 * math.cos(lat_r)**2 * math.cos(d)**2))
    return x, y


def bbox_tile_range(lat1, lng1, lat2, lng2, level):
    ext = EARTH_ANG
    pts = []
    for la, ln in [(lat1, lng1), (lat1, lng2), (lat2, lng1), (lat2, lng2)]:
        p = latlng_to_scan(la, ln)
        if p:
            x, y = p
            c = int((x + ext) / (2 * ext) * level)
            r = int((-y + ext) / (2 * ext) * level)
            pts.append((max(0, min(level - 1, c)), max(0, min(level - 1, r))))
    if not pts:
        raise ValueError("Area outside Earth disk")
    cs = min(p[0] for p in pts)
    ce = max(p[0] for p in pts) + 1
    rs = min(p[1] for p in pts)
    re = max(p[1] for p in pts) + 1
    return cs, ce, rs, re


def tile_url(x, y, dt, level):
    return (f"https://{SERVER}/himawari/img/{VERSION}/{level}d/{TILE_SIZE}/"
            f"{dt.strftime('%Y/%m/%d/%H%M%S')}_{x}_{y}.png")


async def download_one(client, x, y, dt, level, interval):
    wait = interval
    while True:
        r = await client.get(tile_url(x, y, dt, level), headers=HEADERS, timeout=30)
        if r.status_code == 200:
            return Image.open(io.BytesIO(r.content))
        if r.status_code == 404:
            return None
        if wait > 120:
            print(f"  ({x},{y}) giving up", file=sys.stderr)
            return None
        print(f"  ({x},{y}) HTTP {r.status_code}, retry in {wait}s", file=sys.stderr)
        await asyncio.sleep(wait)
        wait = min(wait * 2, 120)


async def download_all(client, tiles, dt, level, interval):
    results = {}
    for i, (x, y) in enumerate(tiles):
        if i > 0:
            await asyncio.sleep(interval)
        img = await download_one(client, x, y, dt, level, interval)
        if img:
            results[(x, y)] = img
    return results


async def probe_time(client, tiles, dt, level):
    probe = tiles[0]
    for i in range(12):
        t = dt - timedelta(minutes=10 * i)
        r = await client.get(tile_url(*probe, t, level), headers=HEADERS, timeout=15)
        if r.status_code == 200:
            return t
    raise RuntimeError("No available image time found")


def stitch(imgs, path, total_expected):
    if not imgs:
        raise ValueError("No tiles downloaded")
    xs = [k[0] for k in imgs]
    ys = [k[1] for k in imgs]
    mx, my = min(xs), min(ys)
    w = (max(xs) - mx + 1) * TILE_SIZE
    h = (max(ys) - my + 1) * TILE_SIZE
    canvas = Image.new("RGB", (w, h), (0, 0, 0))
    for (x, y), img in imgs.items():
        canvas.paste(img, ((x - mx) * TILE_SIZE, (y - my) * TILE_SIZE))
    canvas.save(path)
    print(f"Saved {w}x{h} image to {path} ({len(imgs)}/{total_expected} tiles)")


def set_wallpaper(path):
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SystemParametersInfoW(20, 0, os.path.abspath(path), 3)
        print("Wallpaper set!")
    else:
        print("Wallpaper set only supported on Windows.")


async def run(args):
    if args.area == "full":
        cs, ce, rs, re = 0, args.level, 0, args.level
        area_name = "full"
    elif args.bbox:
        cs, ce, rs, re = bbox_tile_range(*args.bbox, args.level)
        area_name = f"bbox{args.bbox[0]}_{args.bbox[1]}_{args.bbox[2]}_{args.bbox[3]}"
    else:
        cs, ce, rs, re = bbox_tile_range(*AREAS[args.area], args.level)
        area_name = args.area

    tiles = [(c, r) for c in range(cs, ce) for r in range(rs, re)]
    print(f"Area: {args.area or 'custom'} | Level {args.level} | Grid {cs}-{ce-1} × {rs}-{re-1} | {len(tiles)} tiles")

    now = datetime.now(timezone.utc)
    dt = now.replace(minute=(now.minute // 10) * 10, second=0, microsecond=0)

    async with httpx.AsyncClient() as client:
        actual_dt = await probe_time(client, tiles, dt, args.level)

    if not args.output:
        jst_time = actual_dt.astimezone(JST)
        args.output = f"himawari_{jst_time.strftime('%Y%m%d_%H%M%S')}_{area_name}_L{args.level}.png"

    if os.path.exists(args.output):
        print(f"File already exists: {args.output}")
        if args.set:
            set_wallpaper(args.output)
        return

    total_tiles = len(tiles)
    est = total_tiles * args.interval
    print(f"Downloading {total_tiles} tiles from {actual_dt.strftime('%Y/%m/%d %H:%M')} UTC (~{est}s at {args.interval}s interval)")
    async with httpx.AsyncClient() as client:
        imgs = await download_all(client, tiles, actual_dt, args.level, args.interval)

    if not imgs:
        raise RuntimeError("No tiles downloaded")

    stitch(imgs, args.output, len(tiles))

    if args.set:
        set_wallpaper(args.output)


def main():
    p = argparse.ArgumentParser(description="Himawari Wallpaper")
    p.add_argument("--area", choices=list(AREAS.keys()), default="asia-oceania")
    p.add_argument("--bbox", type=float, nargs=4, metavar=("MIN_LAT", "MIN_LNG", "MAX_LAT", "MAX_LNG"),
                   help="Custom bounding box (overrides --area)")
    p.add_argument("--level", type=int, default=2, help="Zoom level (grid = level×level; URL uses {level}d)")
    p.add_argument("--output", "-o", default=None)
    p.add_argument("--interval", type=float, default=3.0, help="Seconds between tile downloads")
    p.add_argument("--set", "-s", action="store_true", help="Set as Windows wallpaper")
    args = p.parse_args()

    if args.bbox:
        args.area = None

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
