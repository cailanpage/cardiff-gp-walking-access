# Walking access to GP surgeries in Cardiff

How much of Cardiff can actually walk to a GP surgery in 10 minutes?

This project compares two ways of answering that question:

| Version | Method | Within 10 min walk | Within 20 min walk |
|---|---|---|---|
| **v1** | Straight-line buffers (800 m / 1.6 km) | **30.9%** of Cardiff | 67.3% |
| **v2** | Routing along the real walking network | **17.1%** of Cardiff | 42.7% |

**Simple buffers overstate walking access by almost half.** Rivers, railways, major roads and cul-de-sacs mean many places that look close on a map are much further on foot.

![v2 map: real walking zones (teal) and areas that buffers wrongly count as within 10 minutes (orange)](images/v2_map.png)

## Interactive maps

- **v1 – simple buffers:** [ArcGIS Online map](https://www.arcgis.com/home/item.html?id=0f123aaba71d412987ef27558cf6c3ea#overview)
- **v2 – real walking routes:** [ArcGIS Online map](https://www.arcgis.com/home/item.html?id=81b4c7a7b170441396fd32e1a6304580#overview)

## Method

**Data**
- GP surgery locations from OpenStreetMap (`amenity=doctors` / `healthcare=doctor` within Cardiff), with specialist clinics such as podiatry and dermatology removed – 32 surgeries.
- Walking network and Cardiff boundary from OpenStreetMap via [OSMnx](https://github.com/gboeing/osmnx).

**v1 – buffers** (`v1_buffers.py`)
1. Project surgeries to British National Grid (EPSG:27700) so distances are in metres.
2. Buffer each surgery by 800 m and 1.6 km (10 and 20 minutes at 4.8 km/h).
3. Merge overlapping buffers into one coverage zone per distance.

**v2 – network isochrones** (`v2_isochrones.py`)
1. Download Cardiff's walkable street and path network (~48,000 junctions, ~125,000 segments), padded 1 km beyond the boundary.
2. Snap each surgery to its nearest network node.
3. Run a single multi-source Dijkstra search from all surgeries, giving every node its walking distance to the *nearest* GP.
4. Keep every street segment reachable within 800 m / 1.6 km, including partial segments at the edge.
5. Buffer those segments by 40 m and fill small gaps (city blocks under 5 ha) to make walkable-area polygons.
6. Compare the result with the v1 buffers, inside Cardiff's boundary.

## Running it

Requires [uv](https://docs.astral.sh/uv/). Dependencies are declared in each script, so no setup is needed:

```bash
uv run v1_buffers.py
uv run v2_isochrones.py
```

Results are written to `output/`. The first v2 run downloads the walking network and takes a few minutes; later runs use a local cache.

## Limitations

- **Flat walking speed.** 4.8 km/h everywhere – hills are ignored, so steep northern suburbs are likely worse than shown.
- **Incomplete surgery data.** OpenStreetMap may be missing some practices; an official list (e.g. NHS Wales) would be more complete.
- **Area, not people.** Percentages are of land area, not population, and Cardiff's boundary includes some estuary water.
- **Snapping.** The short walk from each surgery's door to the nearest path is not counted.

## Next steps

- Weight results by population (Census 2021 output areas) to show how many *people* are within 10 minutes.
- Add hills using elevation data.
- **v3:** serve the results through a small API and deploy an interactive web map.

## Tools

Python · GeoPandas · OSMnx · NetworkX · Shapely · ArcGIS Online

Data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database Licence.
