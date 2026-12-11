from itertools import combinations
import unittest

from backend.app import create_app
from backend.config import Config
from layers.optimize import OptimizeLayer
from layers.replay import run_replay


class ReplayTestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app(ReplayTestConfig).test_client()

    def test_all_plans_obey_each_shared_limit(self):
        limits = {"crews": 3, "pumps": 4, "budget": 315_000}
        for event in ("chennai-2015", "chennai-2023"):
            with self.subTest(event=event):
                result = run_replay(event_id=event, **limits)
                self.assertEqual(result["limits"], limits)
                self.assertEqual(set(result["plans"]), {"greedy", "optimized", "population_aware"})
                for plan in result["plans"].values():
                    self.assertLessEqual(plan["crews_used"], limits["crews"])
                    self.assertLessEqual(plan["pumps_used"], limits["pumps"])
                    self.assertLessEqual(plan["budget_used"], limits["budget"])
                    self.assertEqual(plan["sites_assigned"], len(plan["assignments"]))

    def test_reference_radius_changes_evaluation_without_changing_any_plan(self):
        exact = run_replay(radius_m=0)
        buffered = run_replay(radius_m=250)
        self.assertEqual(len(exact["locations"]), 16)
        for name in buffered["plans"]:
            self.assertEqual(exact["plans"][name]["assignments"], buffered["plans"][name]["assignments"])
            self.assertEqual(exact["plans"][name]["reference_sites_total"], 1)
            self.assertEqual(buffered["plans"][name]["reference_sites_total"], 6)
        self.assertEqual(buffered["plans"]["greedy"]["reference_sites_assigned"], 2)
        self.assertEqual(buffered["plans"]["optimized"]["reference_sites_assigned"], 1)

    def test_population_objective_matches_exhaustive_search(self):
        optimizer = OptimizeLayer()
        for event in ("chennai-2015", "chennai-2023"):
            with self.subTest(event=event):
                result = run_replay(event_id=event)
                locations = result["locations"]
                weights = {
                    row["zone_id"]: round(row["priority_score"] * 10_000) * round(row["nearby_population"] * 100)
                    for row in locations
                }
                requirements = {
                    row["zone_id"]: optimizer.calculate_zone_requirements({**row, "inundation_depth_inches": 0})
                    for row in locations
                }
                limits = result["limits"]
                best = 0
                for count in range(1, limits["crews"] + 1):
                    for combination in combinations(requirements, count):
                        pumps, crews, cost = map(sum, zip(*(requirements[zone] for zone in combination), strict=True))
                        if pumps <= limits["pumps"] and crews <= limits["crews"] and cost <= limits["budget"]:
                            best = max(best, sum(weights[zone] for zone in combination))
                plan = result["plans"]["population_aware"]
                self.assertEqual(sum(weights[zone] for zone in plan["assignments"]), best)
                self.assertEqual(plan["nearby_residents_assigned"], round(
                    sum(row["nearby_population"] for row in locations if row["zone_id"] in plan["assignments"]), 2
                ))

    def test_michaung_route_uses_2023_population_and_reference(self):
        response = self.client.get("/api/replays/chennai-2023?radius_m=500")
        self.assertEqual(response.status_code, 200)
        result = response.json["data"]
        self.assertEqual(result["event"]["rainfall_date"], "2023-12-04")
        self.assertEqual(result["event"]["extent_date"], "2023-12-07")
        self.assertEqual(result["population"]["year"], 2023)
        self.assertEqual(result["population"]["radius_m"], 500)
        self.assertEqual(sum(row["matches_reference"] for row in result["locations"]), 4)
        self.assertEqual(result["plans"]["population_aware"]["reference_sites_assigned"], 0)
        self.assertEqual(self.client.get("/api/replays/chennai-2030").status_code, 404)

    def test_zero_caps_return_valid_empty_plans(self):
        response = self.client.get("/api/replays/chennai-2015?crews=0&pumps=0&budget=0")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["meta"]["source"], "historical_replay")
        for plan in response.json["data"]["plans"].values():
            self.assertEqual(plan["assignments"], {})
            self.assertEqual(plan["priority_coverage_pct"], 0)

    def test_invalid_caps_and_evaluation_radius_are_reported(self):
        for query in ("crews=-1", "pumps=3.2", "budget=2147483648", "radius_m=abc", "radius_m=100"):
            with self.subTest(query=query):
                response = self.client.get(f"/api/replays/chennai-2015?{query}")
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json["success"])


if __name__ == "__main__":
    unittest.main()
