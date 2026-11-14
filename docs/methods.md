# Methods: CMJ force-time analysis

This document describes the methodological decisions behind `cmj-processor`,
mapping each decision to the code that implements it and stating why each
one was made.

Where a decision is still unresolved, that is stated explicitly.

## Overview

```
raw export ──readers──> Trial ──pipeline──> AnalysisResult ──export──> results CSV
                          ^                     |
                          |                     v
                    analyst decision (weighing window, boundary overrides)
```

- **Readers** (`src/cmj/readers/`) convert vendor exports into one
  normalised `Trial` per recording: a time vector (s), a combined vertical
  force vector (N), the plate type, the sampling rate, and metadata
  (`src/cmj/model.py`).
- **Pipeline** (`src/cmj/processing/`, `src/cmj/pipeline.py`) is a pure
  function: `run_pipeline(trial, config, weighing_start_s)`. No I/O, no
  GUI.
- **Decisions** (`src/cmj/app/decisions.py`) hold the analyst's manual
  inputs and are logged verbatim in the results CSV.
- **Export** (`src/cmj/export.py`) writes one row per analysed trial.

The manual inspection steps are a design feature, not friction: every
boundary the analyst controls is an explicit, logged decision, which is far
easier to audit than buried spreadsheet formulas.

## 1. Importing data (readers)

### Common rules

- **Sampling rate is derived from the data** — the median of `diff(t)`.
  Trials inside one file can differ in rate (PASCO does), and metadata is
  unreliable across vendors (`readers/base.py: sampling_rate`).
- Auto-detection parses the header and dispatches to the matching vendor
  reader; `plate_type=` forces a specific reader when a new export variant
  must be tested (`readers/__init__.py: read_csv_any`).
- Unrecognised files fail with the header that was found.

### Hawkin Dynamics (`readers/hawkin.py`)

One trial per file. The analysis uses `Time (s)` and `Combined (N)`;
`Left (N)` and `Right (N)` are present in exports but not used. Extra
columns and UTF-8 BOMs are tolerated.

### PASCO Capstone (`readers/pasco.py`)

When exporting from PASCO Capstone, one file can contain several runs side
by side, each with its own column group suffixed `Run #N`, ending at
different times (ragged rows). The reader produces one `Trial` per run from
the run's `Time (s)` and `Fz (N)` columns, pairs them row-wise, drops rows
where either is empty, and records the run number in `Trial.meta["run"]`.

**Columns calculated within PASCO Capstone (weight, hangtime, mass, jump
height, etc.) are deliberately ignored.** Body mass comes from the
analyst-selected weighing window (section 2) and every metric from the
pipeline.

## 2. Body mass and the weighing window (`processing/weighing.py`)

The analyst clicks the start of a quiet-standing period; the window runs
from the sample nearest that click for `weighing_duration_s` (1 s
default). Body weight (BW) is the window mean, SD the sample standard
deviation (ddof = 1), and mass = BW / g.

- A window shorter than `weighing_min_window_s` (0.5 s) is rejected: the
  weighing start was selected too late into the trial and must be
  re-selected.
- **The logged decision is the raw click time**, never the snapped
  sample time or any derived onset value. A batch reprocess after a
  methods tweak (different filter, different onset rule) therefore
  replays the analyst's decision honestly. The click is logged at
  microsecond precision so it round-trips exactly through CSV text
  (`export.py: result_row`).

Why manual: a weighing window over a fidgety period silently shifts BW,
SD, and therefore the onset threshold. A human looking at the trace is
the cheapest reliable detector of a bad window, and a logged decision is
auditable in a way a heuristic is not.

## 3. Filtering (`processing/filtering.py`)

An optional zero-lag (filtfilt) low-pass Butterworth filter is included within the workflow, defaulting to a fourth-order filter at 50 Hz (Harry et al., 2022). When filtering is enabled, the signal is filtered once, and BW and SD are computed from the *filtered* signal, so the BW ± SD threshold and the data it is applied to are consistent (`pipeline.py`). Filtering changes the quiet-standing SD (and therefore the onset threshold), so its position relative to the weighing window cannot be left implicit. When no filter is used, this issue is not relevant.

Filtering has two practical consequences for the analysis. First, it reduces the quiet standing SD and therefore changes the onset threshold, but does not eliminate signal noise. Second, zero-lag filtering can introduce edge effects near the beginning and end of the recording. These behavious are explicitly tested (`tests/test_filtering.py`).

## 4. Movement onset (`processing/onset.py`)

Movement onset is identified in three stages. The plausible onset region is first bounded using the force-time curve, an initial onset is identified using a body-weight threshold, and this point is then refined according to the selected onset method.

**Bounding the onset search**
The onset search is restricted to the portion of the force-time curve in which movement can plausibly begin. Three landmarks are used:
- Coarse take-off is the first sample below `takeoff_coarse_n` (10 N) after the weighing window and provides an upper bound for the jump.
- Peak force is identified between the end of the weighing window and coarse take-off. This peak occurs during propulsion and prevents the later force-time curve from being considered during onset detection.
- Minimum force is identified between the weighing window and peak force and defines the end of the onset search interval.

The BW threshold is therefore searched only between the end of the weighing window and this force mininmum. This prevents the subsequent propulsion phase or landing from being mistaken for movement onset.

**Initial onset detection**
Within the bounded search interval, the initial onset is the **first sample
beyond** the BW ± 5 SD threshold (Owen et al., 2014). Both sides of the BW threshold are considered. A typical countermovement departs from BW in a downward direction, but a pre-movement rise may produce a legitimate upward departure before the force subsequently falls. The direction of this initial departure is therefore recorded as rising or declining rather than assuming that onset must occur below BW.

If the onset threshold is not crossed within the bounded interval, detection fails with `OnsetError`. The pipeline does not substitute the force minimum or search later portions of the force-time curve for an alternative onset. The trial instead requires analyst intervention, as described in Section 9.

**Onset refinement**
The initial BW ± 5 SD threshold crossing is refined according to `onset_method`:

- **`backtrack_ms`**: onset is placed  `onset_backtrack_s` before the initial onset (100 ms by default).
- **`search_last_bw`**: working backwards from the initial threshold crossing, onset is placed at the final crossing of BW (Street et al., 2001). This method is not yet implemented; selecting it currently raises `NotImplementedError`.

The onset method use for each trial is recorded in the exported results, allowing the analysis method to be identified and alternative onset methods to be compared.

## 5. Integration (`processing/integration.py`)

From onset onward: net force = Fz − BW; acceleration = net force / mass;
velocity and displacement by trapezoidal integration of acceleration and
velocity respectively (McMahon et al., 2018).

## 6. Jump phases (`processing/phases.py`)

Two phase-identification taxonomies are implementedd as part of this analysis workflow and can be selected by `phase_method`.

**`mcmahon` (default; McMahon et al., 2018)**

- **Unweighting ends** at minimum velocity.
- **Braking ends** at the first positive-velocity sample after the
  unweighting minimum.
- Propulsion runs from braking end to take-off.

**`harry` (Harry, Barker & Paquette, 2020)**

The countermovement is split at the force minimum rather than at
minimum velocity, matching where the summed lower-limb joint power
turns negative and positive.

- **Unloading ends** at the local minimum vertical force.
- The **eccentric phase** runs from unloading end to the first
  positive-velocity sample and, per the paper's recommendation,
   divides at minimum COM velocity into:
  - **yielding** (unloading end → minimum velocity): eccentric
    actions while the COM still accelerates downward;
  - **braking** (minimum velocity → first positive velocity):
    eccentric actions while the COM decelerates downward.
- The **concentric phase** runs from braking end to take-off.

## 7. Take-off and landing (`processing/takeoff.py`)

Take-off is identified in three stages per Lake et al. (2018):

1. **Coarse take-off** brackets the flight phase: the first sample
   below `takeoff_coarse_n` (10 N), and the **next sample above it**
   closes the bracket (the landing; `find_landing`).
2. **Flight statistics window**: `takeoff_flight_trim_s` (30 ms) is
   trimmed from each end of the bracketed flight, and the window's
   mean + `sd_multiplier` × SD gives a data-driven threshold. This
   adapts to per-recording noise instead of assuming a fixed force
   level.
3. **Refined take-off** (default): the first sample below the
   threshold after braking ends.

The static threshold alternative (`takeoff_method="fixed_n"`,
`takeoff_fixed_n=20 N`) is implemented and recorded per trial.

Fallbacks are deliberate and logged as warnings on the result and the
verification figure:

- No landing in the trace (truncated file): coarse take-off used.
- Bracketed flight too short for a statistics window: coarse take-off
  used.
- Refined threshold never crossed: coarse take-off used.

## 8. Metrics (`processing/metrics.py`)

- **Jump height** = v²_takeoff / (2g) + COM displacement at take-off
  (Chiu & Daehlin, 2020).
- **Total movement time** = onset to take-off.
- **Mean braking force** = mean net force over the braking phase.
- **Eccentric displacement** = COM displacement at braking end relative
  to onset.
- **Mass** = BW / g from the weighing window (section 2).

Metric keys currently use provisional terminology. Renaming to match the
terminology of McMahon et al. (2018) and Harry et al. (2020) is planned with
a later export schema bump; See Open items.

## 9. Analyst decisions and the audit trail (`app/decisions.py`, `export.py`)

Per trial the analyst makes an explicit **accept / adjust / discard**
decision at a verification figure showing force, thresholds, boundaries,
velocity, and displacement, with any fallback warnings rendered on the
figure.

- **Accept** — log and write.
- **Adjust** — re-open the weighing-window selection, place the onset
  manually (only offered when onset detection failed), or move a
  boundary (unweighting end, braking end, take-off) by clicking at its
  new time; affected metrics recompute and the trial is written with
  `adjusted = True`, the manual onset time in `onset_start_s`, and any
  overrides in `boundary_overrides`.
- **Discard** — nothing is written.

Boundary overrides must respect phase ordering
(0 ≤ unweighting end ≤ braking end ≤ take-off); violations are rejected.

A row logs enough to replay the analysis exactly: the raw
`weighing_start_s`, the manual onset click time `onset_start_s` (empty
when the onset was detected), the `adjusted` flag, overrides as JSON,
onset strategy and method, take-off method, config preset, plate type,
source file, run number, and warnings, under `schema_version = 2`.
When the GUI combines a named preset with a non-default phase method,
the logged `config_preset` is `preset/phase_method` (e.g. `raw/harry`),
so the taxonomy that produced the boundaries is identifiable from the
log. A decision read back from the CSV and re-run reproduces the original
metrics exactly (`tests/test_decisions.py`,
`tests/test_manual_onset.py`). `append_result` verifies an existing
results file carries the schema v2 header before appending — a
mismatched (e.g. v1) file raises `ExportError` instead of silently
misaligning columns; rename or migrate such files before appending.

## 10. Configuration (`config.py`)

Every constant lives in one frozen dataclass; `docs` map one-to-one onto
code. Named presets reproduce a methods section by name:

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

**Caveat**: loading `bw_search` today raises `NotImplementedError` at
onset until `search_last_bw` is implemented (section 4). Filtering and
the fixed 20 N take-off are implemented and tested.

## Open items

Decisions the code currently defers, stated here so they are not
rediscovered the hard way:

1. `search_last_bw` onset — implement against Street et al. (2001), then
   unpick the `bw_search` preset.
2. Metric terminology and the three per-sub-phase mean forces
   — a later export schema bump (v2 was taken by `onset_start_s`).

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
