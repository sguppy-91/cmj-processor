"""Jump metrics.

Jump height from take-off velocity plus COM displacement at take-off
(Chiu & Daehlin, 2020). Every other metric comes from the phase spans
the active identification method defines (phases.phase_spans): each
phase reports its duration plus mean and peak net force. Renaming to
manuscript terminology happens with the export-schema step.
"""

from __future__ import annotations

from ..config import CMJConfig
from ..model import Kinematics, TakeoffInfo, WeighingInfo
from .phases import phase_spans

# Span names follow each method's own terminology; metric keys stay
# method-independent so the shared metrics compare across methods and
# the export schema stays stable. Harry's concentric phase is reported
# as the propulsive phase until the metric-terminology open item
# (methods.md) is resolved.
_METRIC_KEY = {"concentric": "propulsive"}


def compute_metrics(
    kinematics: Kinematics,
    boundaries: dict[str, int],
    takeoff: TakeoffInfo,
    weighing: WeighingInfo,
    config: CMJConfig,
) -> dict[str, float]:
    v_takeoff = kinematics.velocity[takeoff.idx]
    s_takeoff = kinematics.displacement[takeoff.idx]

    spans = phase_spans(config.phase_method, boundaries, takeoff.idx)

    # The eccentric (downward) portion of the jump is every span before
    # the final one, so eccentric displacement runs from onset to the
    # start of the propulsive/concentric span - braking_end under both
    # methods, now derived from the phase structure rather than by
    # boundary key name.
    eccentric_end = spans[-1][1]

    metrics: dict[str, float] = {
        "mass_kg": weighing.mass_kg,
        "jump_height_m": float((v_takeoff**2) / (2 * config.gravity) + s_takeoff),
        "total_movement_time_s": float(kinematics.t[takeoff.idx] - kinematics.t[0]),
        "eccentric_displacement_m": float(
            kinematics.displacement[eccentric_end] - kinematics.displacement[0]
        ),
    }

    for name, start, end in spans:
        key = _METRIC_KEY.get(name, name)
        metrics[f"{key}_time_s"] = float(kinematics.t[end] - kinematics.t[start])
        if start == end:
            # Boundary overrides can collapse adjacent boundaries onto
            # the same sample; report the phase as absent (NaN) rather
            # than letting numpy warn on empty-slice statistics.
            metrics[f"mean_{key}_force_n"] = float("nan")
            metrics[f"peak_{key}_force_n"] = float("nan")
        else:
            segment = kinematics.net_force[start:end]
            metrics[f"mean_{key}_force_n"] = float(segment.mean())
            metrics[f"peak_{key}_force_n"] = float(segment.max())

    return metrics
