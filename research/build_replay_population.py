"""Query year-matched WorldPop estimates for the same study-site catchments."""

import argparse
import csv
import json
import math
from pathlib import Path

import requests
from pyproj import Transformer
from shapely import Point, to_geojson, transform

from build_chennai_2015 import PROJECT, ROOT


WORLDPOP_API = "https://api.worldpop.org/v3/population"
WORLDPOP_SOURCE = "WorldPop Global2 R2025A, 100 m"
YEARS = (2015, 2023)
RADIUS_M = 500


def build_population():
    with (ROOT / "data" / "zones.csv").open(newline="", encoding="utf-8") as source:
        sites = sorted(csv.DictReader(source), key=lambda row: row["zone_id"])
    to_wgs84 = Transformer.from_crs("EPSG:32644", "EPSG:4326", always_xy=True).transform
    catchments = [
        Point(*PROJECT(float(site["longitude"]), float(site["latitude"]))).buffer(RADIUS_M, quad_segs=24)
        for site in sites
    ]
    for i, catchment in enumerate(catchments):
        if any(catchment.intersects(other) for other in catchments[:i]):
            raise ValueError("Study catchments overlap, so summing residents would double-count them.")

    estimates = {str(year): {} for year in YEARS}
    with requests.Session() as session:
        for site, catchment in zip(sites, catchments, strict=True):
            response = session.post(
                WORLDPOP_API,
                json={
                    "geojson": json.loads(to_geojson(transform(catchment, to_wgs84, interleaved=False))),
                    "years": list(YEARS),
                },
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            if payload["data_source"] != WORLDPOP_SOURCE:
                raise ValueError("The requested WorldPop series has changed.")
            records = {row["data_year"]: row["total_population"] for row in payload["years"]}
            if set(records) != set(YEARS) or any(not math.isfinite(n) or n < 0 for n in records.values()):
                raise ValueError(f"Missing or invalid population for {site['zone_id']}.")
            for year, population in records.items():
                estimates[str(year)][site["zone_id"]] = population

    return {
        "source": WORLDPOP_SOURCE,
        "source_url": "https://api.worldpop.org/v3/documentation",
        "license": "CC BY 4.0",
        "radius_m": RADIUS_M,
        "estimates": estimates,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "chennai_replay_population.json")
    args = parser.parse_args()
    args.output.write_text(json.dumps(build_population(), indent=2) + "\n", encoding="utf-8")
