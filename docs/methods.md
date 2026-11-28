# Methods: CMJ force-time analysis

This document describes the methodological decisions behind `cmj-processor`,
mapping each decision to the code that implements it and stating why each
one was made.

Where a decision is still unresolved, that is stated explicitly.

## Overview

_cmj-processor_ analyses countermovement jump force-time data using a reproducible workflow that combines automated signal processing with explicit analyst decisions. Raw force-platform exports are converted to a common data structure before the force-time signal is processed and the relevant phases and outcome measures are identified.

The analysis follows a consistent sequence. Bodyweight and body mass are first established from an analyst-selected period of quiet standing. The force-time signal can then be filtered if required before movement onset is identified. From movement onset, centre of mass velocity and displacement are calculated by numerical integration, the phases of the countermovement are identified, and take-off and landing are determined. Outcome measures are then calculated from these signals and phase boundaries.

Analyst input is retained where visual inspection is preferable to an automated assumption. The weighing period is selected manually and automatically identified boundaries can be reviewed and adjusted where required. These decisions are recorded with the analysis results so that intervention remains explicit and the analysis can be reproduced.

## 1. Importing data (readers)

Force-platform data are imported using vendor-specific readers and converted to a common `Trial` representation before analysis. Each trial contains a time vector (s), combined vertical ground reaction force (N), sampling rate, plate type, and available metadata.

### Common rules

Sampling rate is calculated directly from the time vector as the inverse of the median sample interval rather than relying on metadata supplied by the recording software. This allows individual trials within the same export to have different sampling rates.

The appropriate reader is normally identified automatically from the structure of the exported file. Files that cannot be matched to a supported format are rejected rather than interpreted using assumptions about their structure.

### Hawkin Dynamics (`readers/hawkin.py`)

Hawkin Dynamics exports contain one trial per file. `Time (s)` and `Combined (N)` are used for analysis. The individual left- and right-plate force signals are not currently analysed.

### PASCO Capstone (`readers/pasco.py`)

PASCO Capstone can export multiple runs within a single file, with each run represented by a separate set of columns. Each run is imported as an individual `Trial` using its paired `Time (s)` and `Fz (N)` observations. Variables calculated by PASCO Capstone, including body mass, flight time, and jump height, are not used in the analysis. Body mass is calculated from the analyst-selected weighing window described in Section 2, and all subsequent outcome measures are calculated within the _cmj-processor_ analysis pipeline.

## 2. Body mass and the weighing window (`processing/weighing.py`)

Bodyweight (BW) and body mass are determined from a quiet-standing period identified by the analyst. The analyst selects the start of this period on the force-time trace, and the weighing window begins at the sample nearest to this selection and continues for `weighing_duration_s` (1 s by default).

BW is calculated as the mean vertical force over the weighing window, with the standard deviation (SD) calculated using the sample standard deviation (`ddof` = 1). Body mass is calculated as BW / g. The BW and SD derived from this window are subsequently used to identify movement onset. A weighing window shorter than `weighing_min_window_s` (0.5 s by default) is rejected. This occurs when the selected start is too close to the end of the recording to provide a sufficient weighing period, requiring the analyst to select a new window.

The weighing period is selected manually because movement during quiet standing can alter both BW and its SD and, consequently, the threshold used to identify movement onset. Visual inspection allows the analyst to select an appropriate period of quiet standing rather than relying on an automated estimate. The analyst's original selection time is recorded as `weighing_start_s`, rather than the time of the nearest sample used internally. This preserves the analyst's decision independently of subsequent processing and allows it to be reapplied when the trial is reanalysed.

## 3. Filtering (`processing/filtering.py`)

Force data can be filtered optionally using a zero-lag (filtfilt) low-pass Butterworth filter, with a fourth-order 50 Hz filter available as the default filtering configuration (Harry et al., 2022). Filtering is applied once to the complete force-time signal before any subsequent analysis.

When filtering is enabled, bodyweight (BW) and the standard deviation of the weighing window are calculated from the filtered signal. The BW ± `sd_multiplier` x SD onset threshold and the force-time data to which it is applied are therefore derived from the same signal. This is important as filtering alters the variability within the quiet-standing period and consequently the threshold used to identify movement onset.

Filtering is optional and the raw force signal can be analysed directly instead. The filtering method used is specified by `filter_spec`, including the filter order, cut-off frequency, and edge handling method. Zero-lag filtering can introduce distortion near the edges of the recording, so edge handling is an explicit configuration choice (`pad` by default, with `mirror` also available).

## 4. Movement onset (`processing/onset.py`)

Movement onset is identified in three stages. The plausible onset region is first bounded using the force-time curve, an initial onset is identified using a bodyweight threshold, and this point is then refined according to the selected onset method.

**Bounding the onset search**

The onset search is restricted to the portion of the force-time curve in which movement can plausibly begin. Three landmarks are used:
- Coarse take-off is the first sample below `takeoff_coarse_n` (10 N) after the weighing window and provides an upper bound for the jump.
- Peak force is identified between the end of the weighing window and coarse take-off. This peak occurs during propulsion and prevents the later force-time curve from being considered during onset detection.
- Minimum force is identified between the weighing window and peak force and defines the end of the onset search interval.

The BW threshold is therefore searched only between the end of the weighing window and this force minimum. This prevents the subsequent propulsion phase or landing from being mistaken for movement onset.

**Initial onset detection**

Within the bounded search interval, the initial onset is the **first sample beyond** the BW ± 5 SD threshold (Owen et al., 2014). Both sides of the BW threshold are considered. A typical countermovement departs from BW in a downward direction, but a pre-movement rise may produce a legitimate upward departure before the force subsequently falls. The direction of this initial departure is therefore recorded as rising or declining rather than assuming that onset must occur below BW.

If the onset threshold is not crossed within the bounded interval, detection fails with `OnsetError`. The pipeline does not substitute the force minimum or search later portions of the force-time curve for an alternative onset. The trial instead requires analyst intervention, as described in Section 9.

**Onset refinement**

The initial BW ± 5 SD threshold crossing is refined according to `onset_method`:

- **`backtrack_ms`**: onset is placed `onset_backtrack_s` before the initial onset (100 ms by default).
- **`search_last_bw`**: working backwards from the initial threshold crossing, onset is placed at the final crossing of BW (Street et al., 2001). This method is not yet implemented; selecting it currently raises `NotImplementedError`.

The onset method used for each trial is recorded in the exported results, allowing the analysis method to be identified and alternative onset methods to be compared.

## 5. Integration (`processing/integration.py`)

From movement onset, net force is calculated as Fz - BW and acceleration as net force / body mass. Centre of mass velocity and displacement are then calculated by trapezoidal integration of acceleration and velocity, respectively (McMahon et al., 2018).

## 6. Jump phases (`processing/phases.py`)

The phases of the countermovement can be identified using one of two methods selected by `phase_method`. The methods differ primarily in how the downward portion of the countermovement is partitioned. The McMahon method uses centre-of-mass (COM) velocity to identify the unweighting and braking phases, whereas the Harry method additionally uses minimum vertical force to identify the end of the unloading.

**McMahon ('mcmahon', default; McMahon et al., 2018)**

The unweighting phase extends from movement onset to minimum COM velocity. The braking phase then extends from minimum COM velocity to the first sample at which COM velocity becomes positive. The propulsion phase extends from this point to take-off.

**Harry (`harry`, Harry, Barker & Paquette, 2020)**

The Harry method identifies the end of the unloading at minimum vertical force. The subsequent eccentric phase extends from minimum vertical force until COM velocity becomes positive and is divided at minimum COM velocity into two sub-phases:
- `Eccentric yielding` extends from minimum vertical force to minimum COM velocity, while the COM is still accelerating downwards.
- `Eccentric braking` extends from minimum COM velocity until COM velocity becomes positive, while the downward movement of the COM is being decelerated.

The concentric phase begins when COM velocity becomes positive and continues until take-off.

## 7. Take-off and landing (`processing/takeoff.py`)

Take-off and landing are identified using a two-stage procedure. The flight-phase is first located using a coarse force threshold, after which take-off is refined using the force recorded during flight (Lake et al., 2018).

**Identifying the flight phase**
Coarse take-off is identified as the first sample below `takeoff_coarse_n` (10 N) following the propulsion phase. Landing is identified as the next sample above this threshold. Together, these points provide an initial bracket for the flight phase.

To avoid the transitions into and out of flight, `takeoff_flight_trim_s` (30 ms by default) is removed from each end of this interval. The mean and SD of the remaining force signal are calculated and used to define a flight-derived threshold as mean flight force + `sd_multiplier` x SD.

**Refining take-off**
For the default `refined` method, take-off is identified as the first sample below the flight-derived threshold following the end of the braking phase. This allows the take-off threshold to reflect the noise present in the individual recording rather than assuming a fixed force threshold for all trials.

A fixed threshold method is also available. When `takeoff_method` = `"fixed_n"`, take-off is identified using `takeoff_fixed_n` (20 N by default) rather than the flight-derived threshold.

**Fallback behaviour**
When the refined method cannot provide a valid take-off point, the initial coarse take-off is retained. This occurs when landing is not present in the recording, the bracketed flight phase is too short to calculate the flight-derived threshold, or the refined threshold is not crossed. The use of coarse take-off as a fallback is recorded as a warning with the analysis result.

## 8. Jump metrics (`processing/metrics.py`)

Jump metrics are calculated from the force-time signal, integrated centre-of-mass (COM) motion, and phase boundaries identified in the preceding steps.

- Jump height is calculated from take-off velocity and COM displacement at take-off as v²/(2g) + COM displacement (Chiu & Daehlin, 2020).
- Total movement time is calculated from movement onset to take-off.
- Braking time and propulsive time are the durations of the braking and propulsive phases, bounded by minimum COM velocity, the first positive-velocity sample, and take-off.
- Mean braking force and mean propulsive force are the mean net vertical force during the braking and propulsive phases.
- Peak braking force and peak propulsive force are the maximum net vertical force during the braking and propulsive phases.
- Eccentric displacement is the change in COM displacement from movement onset to the end of the braking phase.

Body mass is calculated separately from the weighing window as described in Section 2 and is included with the exported results.

## 9. Analyst decisions and the audit trail (`app/decisions.py`, `export.py`)

Each analysed trial is presented to the analyst for verification before its results are exported. The verification figure displays the force-time signal, relevant thresholds and phase boundaries, centre of mass velocity and displacement, and any warnings generated during analysis. The analyst then chooses to accept, adjust, or discard the trial.

**Verification and adjustment**

An accepted trial is written to the results without modification. If adjustment is required, the analyst can reselect the weighing window or manually adjust the identified phase boundaries and take-off. Boundary adjustments must retain the correct temporal ordering of phases and are rejected if they would produce an invalid sequence.

When automatic movement-onset detection fails, the analyst can reselect the weighing window, place movement onset manually, or discard the trial. A manually placed onset is treated as an explicit analyst decision rather than an automatically detected boundary. Reselecting the weighing window clears any manual onset because the BW and SD used for onset detection have changed.

Discarded trials are not written to the results.

**Recording analyst decisions**

Manual decisions are recorded alongside the analysis results. These include the original weighing-window selection, any manually placed movement onset, and any overridden phase boundaries. The analysis configuration, phase-identification method, take-off method, source data, and warnings generated during processing are also retained.

The original analyst selections are recorded rather than values subsequently derived from them. This allows the same decisions to be reapplied if the trial is reanalysed following changes to the processing method.

**Reproducibility**
The recorded decisions and analysis configuration provide the information required to reproduce the analysed trial. Replaying a saved decision applies the same analyst selections and boundary overrides to the source data, allowing the resulting outcome measures to be reproduced.

## 10. Analysis configuration (`config.py`)

The analysis settings are defined through configuration presets so that the processing method applied to a trial can be identified and reproduced. The configuration used for each analysed trial is recorded with the exported results.

**Default configuration**
The `raw` preset is the default configuration. Force data are analysed without filtering, movement onset is identified using the BW ± 5 SD threshold followed by a 100 ms backtrack, and take-off is identified using the flight-derived threshold described in Section 7. Jump phases are identified using the McMahon method.

The principal settings for the available presets are shown below.

| Parameter | `raw` | `bw_search` (backward search) |
|---|---|---|
| gravity | 9.81 | 9.81 |
| sd_multiplier | 5 | 5 |
| weighing_duration_s | 1.0 | 1.0 |
| onset_method | `backtrack_ms` (100 ms) | `search_last_bw` |
| filter_spec | none (raw force) | 4th-order, 50 Hz, zero-lag (Harry et al., 2022) |
| takeoff_method | `refined` (Lake et al., 2018) | `fixed_n` (20 N) |
| phase_method | `mcmahon` (unweighting at min velocity) | `mcmahon` |
| takeoff_coarse_n | 10 | 10 |
| takeoff_flight_trim_s | 0.030 | 0.030 |

**Experimental configuration**

The `bw_search` preset provides an alternative configuration using a fourth-order 50 Hz zero-lag Butterworth filter (Harry et al., 2022), backward searching to the final BW crossing for movement onset (Street et al., 2001), and a fixed 20 N take-off threshold.

The `search_last_bw` onset method is not yet implemented. Consequently, `bw_search` cannot currently complete an analysis and remains an experimental configuration rather than a supported alternative to the default `raw` preset.

## Open items

The following methodological decisions remain unresolved and are documented here so that they are explicit during ongoing development:

1. **Backward-search onset detection**: implement and validate `search_last_bw` against the method described by Street et al. (2001). Until this is complete, the `bw_search` configuration remains experimental.
2. **Jump metric terminology**: finalise metric names to ensure consistency with the terminology used by McMahon et al. (2018) and Harry et al. (2020).
3. **Phase-specific force measures**: determine and implement the mean force measures reported for the relevant countermovement sub-phases.

## References

- Chiu, L. Z. F., & Daehlin, T. E. (2020). Comparing numerical methods
  to estimate vertical jump height using a force platform.
  *Measurement in Physical Education and Exercise Science*, 24(1),
  25–32.
- Harry, J. R., Barker, L. A., & Paquette, M. R. (2020). A joint power
  approach to define countermovement jump phases using force platforms.
  *Medicine & Science in Sports & Exercise*, 52(5), 993–1000.
- Harry, J. R., Blinch, J., Barker, L. A., Krzyszkowski, J., & Chowning,
  L. (2022). Low-pass filter effects on metrics of countermovement
  vertical jump performance. *Journal of Strength and Conditioning
  Research*, 36(5), 1459–1467.
- Lake, J., Mundy, P., Comfort, P., McMahon, J. J., Suchomel, T. J., &
  Carden, P. (2018). Concurrent validity of a portable force plate
  using vertical jump force–time characteristics. *Journal of Applied
  Biomechanics*, 34(5), 410–413.
- McMahon, J. J., Suchomel, T. J., Lake, J. P., & Comfort, P. (2018).
  Understanding the key phases of the countermovement jump force-time
  curve. *Strength & Conditioning Journal*, 40(4), 96–106.
- Owen, N. J., Watkins, J., Kilduff, L. P., Bevan, H. R., & Bennett,
  M. A. (2014). Development of a criterion method to determine peak
  mechanical power output in a countermovement jump. *Journal of
  Strength and Conditioning Research*, 28(6), 1552–1558.
- Street, G., McMillan, S., Board, W., Rasmussen, M., & Heneghan, J. M.
  (2001). Sources of error in determining countermovement jump height
  with the impulse method. *Journal of Applied Biomechanics*, 17(1), 43–54.
