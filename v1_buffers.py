# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "geopandas>=1.0",
# ]
# ///
"""
cardiff-access v1: straight-line walking zones around GP surgeries.

Draws 800 m (~10 min) and 1.6 km (~20 min) buffers around every surgery
and merges overlapping ones into a single coverage zone for each distance.

Run with:
    uv run v1_buffers.py

Output:
    output/cardiff_gp_walk_zones.geojson
"""
from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd

BNG = "EPSG:27700"   # British National Grid, metres
WGS = "EPSG:4326"

ZONES = [  # (distance in metres, walk minutes at 4.8 km/h)
    (1600, 20),
    (800, 10),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--surgeries", default="data/cardiff_gp_surgeries.csv", type=Path)
    ap.add_argument("--out", default="output", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(args.surgeries)
    surgeries = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df.longitude, df.latitude), crs=WGS
    ).to_crs(BNG)
    print(f"{len(surgeries)} surgeries loaded")

    rows = []
    for dist, mins in ZONES:
        zone = surgeries.geometry.buffer(dist, quad_segs=64).union_all()
        rows.append({
            "zone": f"Within {dist:,} m (~{mins} min walk)" if dist < 1000
                    else f"Within {dist / 1000:.1f} km (~{mins} min walk)",
            "distance_m": dist,
            "walk_mins": mins,
            "geometry": zone,
        })

    zones = gpd.GeoDataFrame(rows, crs=BNG).to_crs(WGS)
    path = args.out / "cardiff_gp_walk_zones.geojson"
    zones.to_file(path, driver="GeoJSON", COORDINATE_PRECISION=6)
    print(f"Written {path}")


if __name__ == "__main__":
    main()
