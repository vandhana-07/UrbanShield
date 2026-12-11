"""Compare response plans against a fixed historical inundation reference."""

import argparse
import json
from pathlib import Path

import pandas as pd

from layers.optimize import (
    DEFAULT_TOTAL_BUDGET,
    DEFAULT_TOTAL_CREWS,
    DEFAULT_TOTAL_PUMPS,
    OptimizeLayer,
)
from layers.predict import PredictLayer
from layers.prioritize import PrioritizeLayer
from layers.sense import haversine_distance


DATA_PATH = Path(__file__).resolve().parent.parent / "data"
DEFAULT_EVENT = "chennai-2015"
EVENT_SNAPSHOTS = {
    "chennai-2015": "chennai_2015_replay.json",
    "chennai-2023": "chennai_2023_replay.json",
}
DEFAULT_LIMITS = {
    "crews": DEFAULT_TOTAL_CREWS,
    "pumps": DEFAULT_TOTAL_PUMPS,
    "budget": int(DEFAULT_TOTAL_BUDGET),
}
MAX_RESOURCE_LIMIT = 2_147_483_647
DEFAULT_RADIUS_METRES = 250
REFERENCE_RADII_METRES = (0, 250, 500)
RESOURCE_ORDER = ("crews", "pumps", "budget")


def validate_limits(limits):
    for resource, value in limits.items():
        if type(value) is not int or not 0 <= value <= MAX_RESOURCE_LIMIT:
            raise ValueError(f"{resource.capitalize()} must be a non-negative whole number up to {MAX_RESOURCE_LIMIT:,}.")


def rank_locations(locations):
    fields = ["zone_id", "zone_name", "latitude", "longitude", "hazard_category", "rainfall_mm"]
    state = pd.DataFrame(locations)[fields].copy()
    # A zero contribution removes the unavailable depth signal from the existing formula.
    state["inundation_depth_inches"] = 0.0
    state["rainfall_station_dist_km"] = [
        haversine_distance(
            row["latitude"], row["longitude"], row["rainfall_grid_latitude"], row["rainfall_grid_longitude"]
        )
        for row in locations
    ]
    predicted = PredictLayer().get_predictions(state)
    ranked = PrioritizeLayer().prioritize_zones(predicted)
    return ranked.sort_values(["priority_score", "zone_id"], ascending=[False, True]).reset_index(drop=True)


def site_requirements(ranked, optimizer):
    requirements = {}
    for _, site in ranked.iterrows():
        pumps, crews, cost = optimizer.calculate_zone_requirements(site)
        requirements[site["zone_id"]] = {"crews": crews, "pumps": pumps, "budget": int(cost)}
    return requirements


def reachable_resource_states(requirements):
    states = {(0, 0, 0)}
    for entry in requirements:
        crews, pumps, budget = (entry[resource] for resource in RESOURCE_ORDER)
        states |= {(c + crews, p + pumps, b + budget) for c, p, b in states}
    return sorted(states)


def tight_resource_caps(states, limits):
    """Remove spare headroom without changing which selections are feasible."""
    crews, pumps, budget = (limits[resource] for resource in RESOURCE_ORDER)
    feasible = [(c, p, b) for c, p, b in states if c <= crews and p <= pumps and b <= budget]
    return tuple(map(max, zip(*feasible, strict=True)))


def greedy_plan(requirements, limits):
    """Take locations in priority order, skipping any that exceed a remaining cap."""
    remaining = limits.copy()
    assignments = {}
    for zone_id, required in requirements.items():
        if all(required[key] <= remaining[key] for key in remaining):
            assignments[zone_id] = required
            for key in remaining:
                remaining[key] -= required[key]
    return assignments


def solver_plan(ranked, optimizer, tight_caps, coefficients=None):
    crews, pumps, budget = tight_caps
    allocated, summary = optimizer.optimize_allocation(
        ranked, total_crews=crews, total_pumps=pumps, total_budget=budget,
        deterministic=True, objective_coefficients=coefficients,
    )
    selected = allocated[allocated["allocation_status"] == "ALLOCATED"]
    assignments = {
        row.zone_id: {
            "crews": int(row.allocated_crews),
            "pumps": int(row.allocated_pumps),
            "budget": int(row.allocated_cost),
        }
        for row in selected.itertuples(index=False)
    }
    return assignments, summary["solver_status"]


def solver_reasons(assignments, requirements, limits):
    remaining = {
        resource: cap - sum(entry[resource] for entry in assignments.values())
        for resource, cap in limits.items()
    }
    reasons = {}
    for zone_id, required in requirements.items():
        if zone_id in assignments:
            reasons[zone_id] = f"ALLOCATED: {required['pumps']} pumps, {required['crews']} crews (₹{required['budget']:,.0f})"
            continue
        unfilled = [
            f"requires {required[resource]:,} {resource}, {remaining[resource]:,} available"
            for resource in RESOURCE_ORDER if required[resource] > remaining[resource]
        ]
        reasons[zone_id] = (
            "SKIPPED: " + ", ".join(unfilled)
            if unfilled else "SKIPPED: Other sites provide a higher combined objective under the shared limits"
        )
    return reasons


def summarize_plan(assignments, ranked, reference_ids, population, weighted_scores):
    served_ids = set(assignments)
    selected = ranked["zone_id"].isin(served_ids)
    available_score = ranked["priority_score"].sum()
    covered_score = ranked.loc[selected, "priority_score"].sum()
    available_weighted_score = sum(weighted_scores.values())
    covered_weighted_score = sum(weighted_scores[zone_id] for zone_id in served_ids)
    served_reference_ids = served_ids & reference_ids
    return {
        "assignments": assignments,
        "sites_assigned": len(served_ids),
        "reference_sites_assigned": len(served_reference_ids),
        "reference_sites_total": len(reference_ids),
        "priority_coverage_pct": float(round(100 * covered_score / available_score, 2)) if available_score else 0.0,
        "weighted_priority_coverage_pct": round(100 * covered_weighted_score / available_weighted_score, 2) if available_weighted_score else 0.0,
        "nearby_residents_assigned": round(sum(population[zone_id] for zone_id in served_ids), 2),
        "nearby_residents_at_reference_sites": round(sum(population[zone_id] for zone_id in served_reference_ids), 2),
        "crews_used": sum(value["crews"] for value in assignments.values()),
        "pumps_used": sum(value["pumps"] for value in assignments.values()),
        "budget_used": sum(value["budget"] for value in assignments.values()),
    }


def run_replay(
    *, crews=DEFAULT_TOTAL_CREWS, pumps=DEFAULT_TOTAL_PUMPS,
    budget=int(DEFAULT_TOTAL_BUDGET), radius_m=DEFAULT_RADIUS_METRES, event_id=DEFAULT_EVENT,
):
    limits = {"crews": crews, "pumps": pumps, "budget": budget}
    validate_limits(limits)
    if type(radius_m) is not int or radius_m not in REFERENCE_RADII_METRES:
        raise ValueError("Reference radius must be 0, 250, or 500 metres.")
    if event_id not in EVENT_SNAPSHOTS:
        raise ValueError(f"Unsupported replay event: {event_id}")
    snapshot = json.loads((DATA_PATH / EVENT_SNAPSHOTS[event_id]).read_text(encoding="utf-8"))
    locations = snapshot["locations"]
    population_archive = json.loads((DATA_PATH / "chennai_replay_population.json").read_text(encoding="utf-8"))
    year = snapshot["event"]["rainfall_date"][:4]
    population = population_archive.pop("estimates")[year]
    ranked = rank_locations(locations)
    # Use score basis points and population hundredths to keep CP-SAT coefficients integral.
    weighted_scores = {
        row.zone_id: round(row.priority_score * 10_000) * round(population[row.zone_id] * 100)
        for row in ranked.itertuples(index=False)
    }

    optimizer = OptimizeLayer()
    requirements = site_requirements(ranked, optimizer)
    tight_caps = tight_resource_caps(reachable_resource_states(requirements.values()), limits)
    greedy = greedy_plan(requirements, limits)
    optimized, status = solver_plan(ranked, optimizer, tight_caps)
    aware, aware_status = solver_plan(ranked, optimizer, tight_caps, weighted_scores)
    reasons = solver_reasons(optimized, requirements, limits)
    aware_reasons = solver_reasons(aware, requirements, limits)

    # The satellite reference is read only for evaluation, after both plans are fixed.
    reference_ids = {
        location["zone_id"]
        for location in locations
        if location["in_mapped_extent"] or (radius_m > 0 and location["extent_distance_m"] <= radius_m)
    }
    scores = ranked.set_index("zone_id")[["risk_score", "priority_score"]].to_dict(orient="index")
    by_id = {location["zone_id"]: location for location in locations}
    return {
        "event": snapshot["event"],
        "limits": limits,
        "population": {**population_archive, "year": int(year)},
        "reference_radius_m": radius_m,
        "locations": [
            {
                **by_id[zone_id], **scores[zone_id], "rank": rank,
                "requirements": requirements[zone_id],
                "nearby_population": population[zone_id],
                "matches_reference": zone_id in reference_ids,
                "solver_reason": reasons[zone_id],
                "population_solver_reason": aware_reasons[zone_id],
            }
            for rank, zone_id in enumerate(ranked["zone_id"], start=1)
        ],
        "plans": {
            "greedy": summarize_plan(greedy, ranked, reference_ids, population, weighted_scores),
            "optimized": {
                **summarize_plan(optimized, ranked, reference_ids, population, weighted_scores),
                "solver_status": status,
            },
            "population_aware": {
                **summarize_plan(aware, ranked, reference_ids, population, weighted_scores),
                "solver_status": aware_status,
            },
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in DEFAULT_LIMITS.items():
        parser.add_argument(f"--{name}", type=int, default=default)
    parser.add_argument("--event", dest="event_id", default=DEFAULT_EVENT, choices=EVENT_SNAPSHOTS)
    parser.add_argument("--radius-m", type=int, choices=REFERENCE_RADII_METRES, default=DEFAULT_RADIUS_METRES)
    arguments = parser.parse_args()
    try:
        result = run_replay(**vars(arguments))
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
