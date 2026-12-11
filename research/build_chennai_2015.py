"""Build the checked-in replay snapshot from the pinned extent and ERA5 rainfall."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path

import pyarrow.parquet as pq
from pyproj import Transformer
import requests
from shapely import Point, STRtree, from_wkb, get_parts, make_valid, transform


ROOT = Path(__file__).resolve().parent.parent
DATE = "2015-12-01"
RAINFALL_API = "https://archive-api.open-meteo.com/v1/archive"
FLOOD_URL = (
    "https://huggingface.co/datasets/CashlessConsumer/chennai-flood-history/resolve/"
    "60074d53fc80d5b61e07494d4c52cebafe242198/flood_extents/nrsc_flood_extent_2015.parquet"
)
FLOOD_SHA256 = "60735a3a24040906f3dab9abfa21ef8c24a646e7f3db1e94e8986534ede5626d"
PROJECT = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True).transform


def archive_rainfall(locations, date=DATE):
    response = requests.get(
        RAINFALL_API,
        params={
            "latitude": ",".join(row["latitude"] for row in locations),
            "longitude": ",".join(row["longitude"] for row in locations),
            "start_date": date,
            "end_date": date,
            "daily": "precipitation_sum",
            "timezone": "Asia/Kolkata",
            "models": "era5",
            "cell_selection": "nearest",
        },
        timeout=30,
    )
    response.raise_for_status()
    archive = response.json()
    if not isinstance(archive, list) or len(archive) != len(locations):
        raise ValueError("Expected one ERA5 response per location.")
    for index, row in enumerate(archive):
        if row.get("location_id", 0) != index:
            raise ValueError("Unexpected location order in the ERA5 response.")
        if row["daily"]["time"] != [date] or row["daily_units"]["precipitation_sum"] != "mm":
            raise ValueError("Unexpected date or rainfall units in the ERA5 response.")
        amount = row["daily"]["precipitation_sum"][0]
        if amount is None or not math.isfinite(amount) or amount < 0:
            raise ValueError(f"Missing or invalid rainfall for {locations[index]['zone_id']}.")
    return archive


def load_extent(path):
    if sha256(path.read_bytes()).hexdigest() != FLOOD_SHA256:
        raise ValueError("The flood extent does not match the pinned NRSC archive file.")

    archive = pq.ParquetFile(path)
    metadata = json.loads(archive.schema_arrow.metadata[b"geo"])["columns"]["geometry"]
    if metadata["crs"]["id"] != {"authority": "EPSG", "code": 4326}:
        raise ValueError("Expected the flood extent in EPSG:4326.")

    polygons = []
    for geometry in archive.read(columns=["geometry", "pixelvalue"]).to_pylist():
        # Use a single documented project proxy, rather than combining unlabeled raster classes.
        if geometry["pixelvalue"] == 1:
            repaired = make_valid(from_wkb(geometry["geometry"]))
            polygons.extend(
                transform(part, PROJECT, interleaved=False)
                for part in get_parts(repaired)
                if part.geom_type in {"Polygon", "MultiPolygon"}
            )
    if not polygons:
        raise ValueError("The flood reference has no usable class 1 geometry.")
    return STRtree(polygons)


def build_snapshot(extent_path):
    extent = load_extent(extent_path)
    with (ROOT / "data" / "zones.csv").open(newline="", encoding="utf-8") as source:
        sites = sorted(csv.DictReader(source), key=lambda row: row["zone_id"])
    archive = archive_rainfall(sites)

    locations = []
    for site, weather in zip(sites, archive, strict=True):
        longitude = float(site["longitude"])
        latitude = float(site["latitude"])
        point = Point(*PROJECT(longitude, latitude))
        distance = point.distance(extent.geometries[extent.nearest(point)])
        locations.append({
            "zone_id": site["zone_id"],
            "zone_name": site["zone_name"],
            "latitude": latitude,
            "longitude": longitude,
            "hazard_category": site["hazard_category"],
            "rainfall_mm": weather["daily"]["precipitation_sum"][0],
            "rainfall_grid_latitude": weather["latitude"],
            "rainfall_grid_longitude": weather["longitude"],
            "in_mapped_extent": distance == 0,
            "extent_distance_m": round(distance, 2),
        })

    return {
        "event": {
            "id": "chennai-2015",
            "name": "Chennai floods",
            "label": "December 2015",
            "rainfall_date": DATE,
            "timezone": "Asia/Kolkata",
            "rainfall_source": "ERA5 via Open-Meteo",
            "rainfall_source_url": "https://open-meteo.com/en/docs/historical-weather-api",
            "extent_source": "NRSC / Chennai Flood DSS",
            "extent_source_url": "https://data.opencity.in/dataset/chennai-floods-2015-data/resource/2056abd6-26d7-413b-9dfa-e63cbbf41ee7",
            "extent_archive_url": FLOOD_URL,
            "extent_sha256": FLOOD_SHA256,
            "extent_pixel_class": 1,
        },
        "locations": locations,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extent", type=Path, help="Pinned NRSC GeoParquet archive")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "chennai_2015_replay.json")
    args = parser.parse_args()
    snapshot = build_snapshot(args.extent)
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
