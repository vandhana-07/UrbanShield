from flask import Blueprint, request

from layers.replay import (
    DEFAULT_LIMITS,
    DEFAULT_RADIUS_METRES,
    EVENT_SNAPSHOTS,
    REFERENCE_RADII_METRES,
    run_replay,
    validate_limits,
)
from routes import make_error, make_response


replay_bp = Blueprint("replay", __name__)


@replay_bp.get("/replays/<event_id>")
def replay(event_id):
    if event_id not in EVENT_SNAPSHOTS:
        return make_error("UNKNOWN_EVENT", "This historical event is unavailable.", status_code=404)
    limits = {}
    for resource, default in DEFAULT_LIMITS.items():
        raw_value = request.args.get(resource, str(default))
        try:
            limits[resource] = int(raw_value)
        except ValueError:
            return make_error("INVALID_LIMIT", f"{resource.capitalize()} must be a whole number.")

    try:
        validate_limits(limits)
    except ValueError as error:
        return make_error("INVALID_LIMIT", str(error))
    radius = request.args.get("radius_m", str(DEFAULT_RADIUS_METRES))
    if radius not in {str(option) for option in REFERENCE_RADII_METRES}:
        return make_error("INVALID_RADIUS", "Reference radius must be 0, 250, or 500 metres.")
    result = run_replay(**limits, radius_m=int(radius), event_id=event_id)
    return make_response(result, source="historical_replay")
