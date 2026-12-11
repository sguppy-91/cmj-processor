# cmj-processor

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25086796.svg)](https://doi.org/10.5281/zenodo.25086796)

Plate-agnostic countermovement jump (CMJ) force-time analysis.

Processes force-time curves from multiple force plate systems (Hawkin
Dynamics, PASCO) through one normalised `Trial` data model and one pure
analysis pipeline, with an analyst-in-the-loop interactive workflow.

## Status

Under development. Still to come: 
- `search_last_bw` onset method (unpicks the `bw_search` preset)
- phase-metric export (schema v3)

## Install

```bash
pip install -e .
```

## Usage

Library use:

```python
from cmj import CMJConfig, read_csv_any, run_pipeline

trial = read_csv_any("jump.csv")[0]
result = run_pipeline(trial, CMJConfig.preset("raw"), weighing_start_s=1.2)
print(result.metrics)
```

Launch the interactive workflow (file selection, weighing-window
inspection, accept/adjust/discard verification gate):

```bash
cmj-gui
```

Or double-click `scripts/launch-cmj-gui.command` (a copy can live
anywhere - the Desktop is a good spot). A copied launcher uses the last
project location or asks you to choose the project folder and remembers
your choice. If the project moves, it asks again. The launcher uses the
project's `.venv`; create it with `python3 -m venv .venv`, then install
with `.venv/bin/python -m pip install -e .` from the project folder.

## Methods

The full methodological write-up, mapped one-to-one onto the code, is in
[docs/methods.md](docs/methods.md).

## Methodological Basis and References
The analytical procedures implemented in this software were informed by the following methodological literature:

- Chiu, L. Z. F., & Daehlin, T. E. (2020). Comparing numerical methods
  to estimate vertical jump height using a force platform.
  *Measurement in Physical Education and Exercise Science*, *24*(1),
  25–32.
- Harry, J. R., Barker, L. A., & Paquette, M. R. (2020). A joint power
  approach to define countermovement jump phases using force platforms.
  *Medicine & Science in Sports & Exercise*, *52*(5), 993–1000.
- Harry, J. R., Blinch, J., Barker, L. A., Krzyszkowski, J., & Chowning,
  L. (2022). Low-pass filter effects on metrics of countermovement
  vertical jump performance. *Journal of Strength and Conditioning
  Research*, *36*(5), 1459–1467.
- Lake, J., Mundy, P., Comfort, P., McMahon, J. J., Suchomel, T. J., &
  Carden, P. (2018). Concurrent validity of a portable force plate
  using vertical jump force-time characteristics. *Journal of Applied
  Biomechanics*, *34*(5), 410–413.
- McMahon, J. J., Suchomel, T. J., Lake, J. P., & Comfort, P. (2018).
  Understanding the key phases of the countermovement jump force-time
  curve. *Strength & Conditioning Journal*, *40*(4), 96–106.
- Owen, N. J., Watkins, J., Kilduff, L. P., Bevan, H. R., & Bennett,
  M. A. (2014). Development of a criterion method to determine peak
  mechanical power output in a countermovement jump. *Journal of
  Strength and Conditioning Research*, *28*(6), 1552–1558.
- Street, G., McMillan, S., Board, W., Rasmussen, M., & Heneghan, J. M. (2001). Sources of
  error in determining countermovement jump height with the impulse
  method. *Journal of Applied Biomechanics*, *17*(1), 43–54.

## Acknowledgments

The development of this software was supported by a NSCA Foundation Young
Investigator Grant.

## Development and Generative AI Use Disclosure

I use generative AI during the development of this software, specifically Z.ai's GLM 5 model family (hosted by Mistral AI, France) and Mistral AI's Large 4. These tools are used for iterative planning, code generation and refinement, test development, debugging, and documentation. I specify the analytical methods, make the methodological decisions, and design the overall software architecture. AI-generated code is critically reviewed, tested, and revised before incorporation into the analysis workflow. 

I retain responsibility for the scientific methods implemented within the software and the correctness of their implementation.
