# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "osmnx>=2.0",
#     "geopandas>=1.0",
#     "scipy",
# ]
# ///
"""
cardiff-access v2: walking isochrones to the nearest GP surgery.

Instead of drawing circles (v1), this follows the real walkable network
from OpenStreetMap, so rivers, railways and cul-de-sacs are taken into
account.

Run with:
    uv run v2_isochrones.py
or, with a different input file:
    uv run v2_isochrones.py --surgeries path/to/your_surgeries.csv

Outputs (in ./output):
    cardiff_gp_walk_isochrones.geojson   10 and 20 minute walking zones
    overstated_by_buffers.geojson        areas a circle says are close, but aren't on foot
    isochrone_stats.json                 v1 vs v2 coverage of Cardiff
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
import shapely
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import substring

BNG = "EPSG:27700"   # British National Grid, metres
WGS = "EPSG:4326"

WALK_M_PER_MIN = 80          # 4.8 km/h, a typical walking speed
THRESHOLDS_MIN = [10, 20]    # same as v1 (800 m / 1.6 km) for a fair comparison
EDGE_BUFFER_M = 40           # how far either side of a path counts as "on" it
MIN_HOLE_M2 = 50_000         # fill gaps smaller than 5 ha (ordinary city blocks)


# ---------------------------------------------------------------- data

def load_surgeries(path: Path) -> gpd.GeoDataFrame:
    df = pd.read_csv(path)
    gdf = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df.longitude, df.latitude), crs=WGS
    )
    return gdf.to_crs(BNG)


def get_boundary(place: str) -> gpd.GeoDataFrame:
    return ox.geocode_to_gdf(place).to_crs(BNG)


def get_walk_graph(boundary_bng: gpd.GeoDataFrame, pad_m: float = 1000) -> nx.MultiDiGraph:
    # Pad the boundary so routes that briefly leave Cardiff still count.
    poly = boundary_bng.buffer(pad_m).to_crs(WGS).union_all()
    G = ox.graph_from_polygon(poly, network_type="walk")
    return ox.project_graph(G, to_crs=BNG)


# ---------------------------------------------------------------- analysis

def distance_to_nearest_gp(G, surgeries_bng, max_m: float) -> dict:
    """Walking distance (m) from every reachable node to its nearest surgery."""
    sources = ox.distance.nearest_nodes(
        G, surgeries_bng.geometry.x.values, surgeries_bng.geometry.y.values
    )
    # One Dijkstra run from all surgeries at once = distance to the *nearest* one.
    return nx.multi_source_dijkstra_path_length(
        G, set(sources), cutoff=max_m, weight="length"
    )


def reachable_lines(edges: gpd.GeoDataFrame, dist: dict, limit: float) -> list:
    """Street segments walkable within `limit` metres, including part-edges."""
    out = []
    for (u, v, _k), geom in zip(edges.index, edges.geometry):
        du, dv = dist.get(u), dist.get(v)
        du = du if du is not None and du <= limit else None
        dv = dv if dv is not None and dv <= limit else None
        L = geom.length
        if du is not None and dv is not None:
            out.append(geom)
        elif du is not None:          # walk in from u, stop part-way
            out.append(substring(geom, 0, min(limit - du, L)))
        elif dv is not None:          # walk in from v, stop part-way
            out.append(substring(geom, max(L - (limit - dv), 0), L))
    return out


def fill_small_holes(geom, min_area: float):
    def fix(poly: Polygon) -> Polygon:
        keep = [r for r in poly.interiors if Polygon(r).area >= min_area]
        return Polygon(poly.exterior, keep)

    if isinstance(geom, Polygon):
        return fix(geom)
    if isinstance(geom, MultiPolygon):
        return MultiPolygon([fix(p) for p in geom.geoms])
    return geom


def build_zone(lines: list):
    zone = gpd.GeoSeries(lines, crs=BNG).buffer(EDGE_BUFFER_M, quad_segs=4).union_all()
    zone = fill_small_holes(zone, MIN_HOLE_M2)
    return zone.simplify(5)


def circle_zone(surgeries_bng, radius_m: float):
    return shapely.union_all(surgeries_bng.geometry.buffer(radius_m, quad_segs=32).values)


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--surgeries", default="data/cardiff_gp_surgeries.csv", type=Path)
    ap.add_argument("--place", default="Cardiff, Wales, United Kingdom")
    ap.add_argument("--out", default="output", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = True   # second runs are much faster

    print("Loading surgeries...")
    surgeries = load_surgeries(args.surgeries)
    print(f"  {len(surgeries)} surgeries")

    print("Getting Cardiff boundary...")
    boundary = get_boundary(args.place)
    cardiff = boundary.union_all()

    print("Downloading walking network (first run can take a few minutes)...")
    G = get_walk_graph(boundary)
    edges = ox.graph_to_gdfs(G, nodes=False)
    print(f"  {G.number_of_nodes():,} nodes, {len(edges):,} edges")

    max_m = max(THRESHOLDS_MIN) * WALK_M_PER_MIN
    print("Routing from every surgery...")
    dist = distance_to_nearest_gp(G, surgeries, max_m)

    iso_rows, over_rows, stats = [], [], {"walk_speed_kmh": WALK_M_PER_MIN * 60 / 1000, "zones": []}
    cardiff_km2 = cardiff.area / 1e6

    for mins in THRESHOLDS_MIN:
        limit = mins * WALK_M_PER_MIN
        print(f"Building {mins}-minute zone ({limit} m)...")
        iso = build_zone(reachable_lines(edges, dist, limit))
        circle = circle_zone(surgeries, limit)

        iso_c = iso.intersection(cardiff).area / 1e6
        circ_c = circle.intersection(cardiff).area / 1e6
        stats["zones"].append({
            "walk_mins": mins,
            "distance_m": limit,
            "cardiff_area_km2": round(cardiff_km2, 1),
            "v1_buffer_km2": round(circ_c, 1),
            "v2_network_km2": round(iso_c, 1),
            "v1_pct_of_cardiff": round(100 * circ_c / cardiff_km2, 1),
            "v2_pct_of_cardiff": round(100 * iso_c / cardiff_km2, 1),
            "buffers_overstate_by_pct": round(100 * (circ_c - iso_c) / circ_c, 1) if circ_c else None,
        })

        label = f"Within {mins} min walk ({limit} m by path)"
        iso_rows.append({"zone": label, "walk_mins": mins, "distance_m": limit, "geometry": iso})
        over = circle.difference(iso)
        over_rows.append({
            "zone": f"Inside {limit} m circle but over {mins} min on foot",
            "walk_mins": mins, "geometry": over,
        })

    # Biggest zone first so the 10-minute zone draws on top
    iso_gdf = gpd.GeoDataFrame(iso_rows[::-1], crs=BNG).to_crs(WGS)
    over_gdf = gpd.GeoDataFrame(over_rows[::-1], crs=BNG).to_crs(WGS)
    iso_gdf.to_file(args.out / "cardiff_gp_walk_isochrones.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    over_gdf.to_file(args.out / "overstated_by_buffers.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    (args.out / "isochrone_stats.json").write_text(json.dumps(stats, indent=2))

    print("\nResults (area within Cardiff's boundary):")
    for z in stats["zones"]:
        print(f"  {z['walk_mins']:>2} min:  circles {z['v1_pct_of_cardiff']:>5}%   "
              f"real paths {z['v2_pct_of_cardiff']:>5}%   "
              f"(circles overstate by {z['buffers_overstate_by_pct']}%)")
    print(f"\nFiles written to {args.out.resolve()}")


if __name__ == "__main__":
    main()
