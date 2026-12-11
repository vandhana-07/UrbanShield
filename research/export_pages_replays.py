"""Export pre-solved replay plans for the static site."""

import argparse
from itertools import product
import json
import logging
from pathlib import Path

from layers.replay import EVENT_SNAPSHOTS, RESOURCE_ORDER, reachable_resource_states, run_replay


def distinct_caps(states):
    """Enumerate the feasible resource sets induced by continuous cap choices."""
    masks = []
    for axis in range(len(RESOURCE_ORDER)):
        totals = sorted({state[axis] for state in states})
        masks.append([
            sum(1 << index for index, state in enumerate(states) if state[axis] <= cap)
            for cap in totals
        ])
    feasible_sets = {crews & pumps & budget for crews, pumps, budget in product(*masks)}
    caps = []
    for feasible in feasible_sets:
        totals = [state for index, state in enumerate(states) if feasible & (1 << index)]
        caps.append(tuple(map(max, zip(*totals, strict=True))))
    return sorted(caps)


def export_event(event_id):
    result = run_replay(event_id=event_id)
    locations = [
        {
            key: value for key, value in site.items()
            if key not in {"matches_reference", "solver_reason", "population_solver_reason"}
        }
        for site in result["locations"]
    ]
    states = reachable_resource_states(site["requirements"] for site in locations)
    allocations = {}
    for caps in distinct_caps(states):
        replay = run_replay(event_id=event_id, **dict(zip(RESOURCE_ORDER, caps, strict=True)))
        allocations[":".join(map(str, caps))] = {
            name: {
                key: value for key, value in plan.items()
                if key not in {"reference_sites_assigned", "reference_sites_total", "nearby_residents_at_reference_sites"}
            }
            for name, plan in replay["plans"].items()
        }
    return {
        "event": result["event"],
        "population": result["population"],
        "locations": locations,
        "resource_states": states,
        "allocations": allocations,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.getLogger("UrbanShield.Optimize").setLevel(logging.WARNING)
    args.output.mkdir(parents=True, exist_ok=True)
    for event_id in EVENT_SNAPSHOTS:
        event = export_event(event_id)
        (args.output / f"{event_id}.json").write_text(
            json.dumps(event, separators=(",", ":")) + "\n", encoding="utf-8"
        )
        print(f"{event_id}: {len(event['allocations'])} distinct allocations")
