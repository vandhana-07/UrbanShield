import sqlite3
import tempfile
import unittest
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import pandas as pd

from layers.optimize import OptimizeLayer
from layers.sense import DEFAULT_CSV_PATH, DEFAULT_DB_PATH, SenseLayer


class RainfallUnitTests(unittest.TestCase):
    def test_station_amounts_use_millimetres(self):
        stations = SenseLayer()._load_rainfall_stations().set_index("station")
        self.assertEqual(stations.loc["TAMBARAM", "rainfall_mm"], 490)
        self.assertEqual(stations.loc["CHEMBARABAKKAM", "rainfall_mm"], 470)
        self.assertEqual(stations.loc["CHENNAI AP", "rainfall_mm"], 350)

    def test_original_station_csv_header_preserves_centimetres(self):
        with tempfile.TemporaryDirectory() as tmp:
            station_path = Path(tmp) / "stations.csv"
            station_path.write_text("WEATHER STATION,LOCATION,RAINFALL\nTAMBARAM,TAMBARAM,49\n")
            with patch("layers.sense.RAINFALL_CSV_PATH", station_path):
                self.assertEqual(SenseLayer()._load_rainfall_stations()["rainfall_mm"].item(), 490)

    def test_cached_rainfall_correction_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "zones.db"
            copyfile(DEFAULT_DB_PATH, db_path)
            with sqlite3.connect(db_path) as conn:
                conn.execute("PRAGMA user_version = 0")
                conn.execute("UPDATE zones SET rainfall_mm = rainfall_mm / 10")
                conn.execute("UPDATE zones SET data_source = 'Field reading' WHERE zone_id = 'CHN-Z01'")

            sense = SenseLayer(db_path=db_path)
            for _ in range(2):
                zones = sense.get_structured_state().set_index("zone_id")
                self.assertEqual(zones.loc["CHN-Z04", "rainfall_mm"], 490)
                self.assertEqual(zones.loc["CHN-REC-01", "rainfall_mm"], 470)
                self.assertEqual(zones.loc["CHN-Z01", "rainfall_mm"], 35)

    def test_snapshots_agree_and_nine_sites_require_an_additional_pump(self):
        csv = pd.read_csv(DEFAULT_CSV_PATH).set_index("zone_id")
        with sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True) as conn:
            db = pd.read_sql_query("SELECT zone_id, rainfall_mm FROM zones", conn).set_index("zone_id")
        pd.testing.assert_series_equal(csv["rainfall_mm"].sort_index(), db["rainfall_mm"].sort_index())
        self.assertEqual(csv.loc["CHN-Z04", "rainfall_mm"], 490)

        optimizer = OptimizeLayer()
        changed = set()
        for zone, row in csv.iterrows():
            before = optimizer.calculate_zone_requirements({**row, "rainfall_mm": row["rainfall_mm"] / 10})[0]
            after = optimizer.calculate_zone_requirements(row)[0]
            if before != after:
                self.assertEqual((before, after), (1, 2))
                changed.add(zone)
        self.assertEqual(changed, {
            "CHN-Z05", "CHN-Z06", "CHN-Z08", "CHN-Z09", "CHN-Z10",
            "CHN-Z11", "CHN-Z12", "CHN-Z13", "CHN-Z15",
        })
