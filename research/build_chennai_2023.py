"""Build the 2023 replay from ERA5 and the georeferenced NRSC Michaung map."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from pypdf import PdfReader
import pymupdf
from shapely import Point, STRtree, box, transform

from build_chennai_2015 import PROJECT, ROOT, archive_rainfall


DATE = "2023-12-04"
MAP_URL = (
    "https://ndrf.nrsc.gov.in/documents/Disaster_Document/2023/TN/"
    "tncyclone50dsc07122023_0600hrs/tncyclone50dsc07122023_0600hrs_map.pdf"
)
MAP_SHA256 = "6ffe3ee78b16cce93827c7159276f9073b19a0d80e6c54dc1125b54825f38d0a"
RENDER_DPI = 200
CROP_MARGIN_DEGREES = 0.10


def digitize_extent(pdf, coordinates):
    if sha256(pdf.read_bytes()).hexdigest() != MAP_SHA256:
        raise ValueError("The GeoPDF does not match the pinned NRSC Michaung map.")

    # Page 1's largest viewport is the Chennai map, with geographic WGS84 corners.
    source = PdfReader(pdf).pages[0]
    viewport = max(
        (item.get_object() for item in source["/VP"]),
        key=lambda item: abs((item["/BBox"][2] - item["/BBox"][0]) * (item["/BBox"][3] - item["/BBox"][1])),
    )
    frame = viewport["/BBox"]
    measure = viewport["/Measure"]
    anchors = list(measure["/GPTS"])
    if list(measure["/LPTS"]) != [0, 1, 0, 0, 1, 0, 1, 1]:
        raise ValueError("Unexpected NRSC registration order.")
    south, north = min(anchors[::2]), max(anchors[::2])
    west, east = min(anchors[1::2]), max(anchors[1::2])
    left, right = sorted((float(frame[0]), float(frame[2])))
    height = float(source.mediabox.height)
    top, bottom = sorted((height - float(frame[1]), height - float(frame[3])))

    longitudes, latitudes = zip(*coordinates, strict=True)
    crop_west = min(longitudes) - CROP_MARGIN_DEGREES
    crop_east = max(longitudes) + CROP_MARGIN_DEGREES
    crop_south = min(latitudes) - CROP_MARGIN_DEGREES
    crop_north = max(latitudes) + CROP_MARGIN_DEGREES
    if not (west < crop_west < crop_east < east and south < crop_south < crop_north < north):
        raise ValueError("The study crop is outside the embedded map viewport.")

    def page_x(longitude):
        return left + (longitude - west) / (east - west) * (right - left)

    def page_y(latitude):
        return top + (north - latitude) / (north - south) * (bottom - top)

    clip = pymupdf.Rect(page_x(crop_west), page_y(crop_north), page_x(crop_east), page_y(crop_south))
    with pymupdf.open(pdf) as document:
        pixmap = document[0].get_pixmap(dpi=RENDER_DPI, clip=clip, colorspace=pymupdf.csRGB, alpha=False)
        rgb = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3).astype(np.int16)

    # The viewport legend marks flood or standing water in red. The Chennai crop excludes the legend.
    red, green, blue = np.moveaxis(rgb, -1, 0)
    rows, columns = np.where((red >= 175) & (red - green >= 65) & (red - blue >= 65))
    if len(rows) == 0:
        raise ValueError("No red flood pixels were found in the Chennai crop.")
    pixel_points = 72 / RENDER_DPI
    lon_step = (east - west) / (right - left) * pixel_points
    lat_step = (north - south) / (bottom - top) * pixel_points
    lon = west + ((columns + pixmap.x) * pixel_points - left) / (right - left) * (east - west)
    lat = north - ((rows + pixmap.y) * pixel_points - top) / (bottom - top) * (north - south)
    cells = transform(box(lon, lat - lat_step, lon + lon_step, lat), PROJECT, interleaved=False)
    crop = transform(box(crop_west, crop_south, crop_east, crop_north), PROJECT, interleaved=False)
    return STRtree(cells), crop.boundary


def build_snapshot(pdf):
    with (ROOT / "data" / "zones.csv").open(newline="", encoding="utf-8") as source:
        sites = sorted(csv.DictReader(source), key=lambda row: row["zone_id"])
    coordinates = [(float(site["longitude"]), float(site["latitude"])) for site in sites]
    extent, boundary = digitize_extent(pdf, coordinates)
    archive = archive_rainfall(sites, date=DATE)
    locations = []
    for site, weather, (longitude, latitude) in zip(sites, archive, coordinates, strict=True):
        point = Point(*PROJECT(longitude, latitude))
        distance = point.distance(extent.geometries[extent.nearest(point)])
        if distance >= point.distance(boundary):
            raise ValueError(f"Expand the map crop around {site['zone_id']} to verify its nearest flood cell.")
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
            "id": "chennai-2023",
            "name": "Cyclone Michaung",
            "label": "December 2023",
            "rainfall_date": DATE,
            "timezone": "Asia/Kolkata",
            "rainfall_source": "ERA5 via Open-Meteo",
            "rainfall_source_url": "https://open-meteo.com/en/docs/historical-weather-api",
            "extent_source": "NRSC / ISRO Michaung GeoPDF",
            "extent_source_url": MAP_URL,
            "extent_sha256": MAP_SHA256,
            "extent_date": "2023-12-07",
            "extent_description": "Distances use red flood and standing-water pixels digitized from the georeferenced 7 December 2023 satellite map.",
        },
        "locations": locations,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map_pdf", type=Path, help="Pinned NRSC Michaung GeoPDF")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "chennai_2023_replay.json")
    args = parser.parse_args()
    args.output.write_text(json.dumps(build_snapshot(args.map_pdf), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
