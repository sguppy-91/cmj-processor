"""Jump metrics.

Jump height from take-off velocity plus COM displacement at take-off
(Chiu & Daehlin, 2020); the remaining metrics are the braking- and
propulsive-phase net forces (mean and peak), phase durations, and
eccentric displacement. Renaming to manuscript terminology happens
with the export-schema step.
"""

from __future__ import annotations

import numpy as np

from ..config import CMJConfig
from ..model import Kinematics, TakeoffInfo, WeighingInfo


def compute_metrics(
    kinematics: Kinematics,
    boundaries: dict[str, int],
    takeoff: TakeoffInfo,
    weighing: WeighingInfo,
    config: CMJConfig,
) -> dict[str, float]:
    v_takeoff = kinematics.velocity[takeoff.idx]
    s_takeoff = kinematics.displacement[takeoff.idx]

    # The braking interval starts at minimum COM velocity under both
    # taxonomies: unweighting_end (mcmahon) and yielding_end (harry)
    # are the same instant.
    braking_start = (
        boundaries["yielding_end"]
        if "yielding_end" in boundaries
        else boundaries["unweighting_end"]
    )

    return {
        "mass_kg": weighing.mass_kg,
        "jump_height_m": float((v_takeoff**2) / (2 * config.gravity) + s_takeoff),
        "mean_braking_force_n": float(
            kinematics.net_force[braking_start : boundaries["braking_end"]].mean()
        ),
        "mean_propulsive_force_n": float(
            kinematics.net_force[boundaries["braking_end"] : takeoff.idx].mean()
        ),
        "peak_braking_force_n": float(
            kinematics.net_force[braking_start : boundaries["braking_end"]].max()
        ),
        "peak_propulsive_force_n": float(
            kinematics.net_force[boundaries["braking_end"] : takeoff.idx].max()
        ),
        "total_movement_time_s": float(kinematics.t[takeoff.idx] - kinematics.t[0]),
        "eccentric_displacement_m": float(
            kinematics.displacement[boundaries["braking_end"]]
            - kinematics.displacement[0]
        ),
        "braking_time_s": float(
            kinematics.t[boundaries["braking_end"]] - kinematics.t[braking_start]
        ),
        "propulsive_time_s": float(
            kinematics.t[takeoff.idx] - kinematics.t[boundaries["braking_end"]]
        ),
    }
