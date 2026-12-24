# Draft length benchmark

Measures DFlash2 with fixed draft lengths, with `--spec-draft-p-min` and with `--spec-draft-auto-cost`. This branch is the PR branch plus this folder, which is not part of the PR.

## Run it

Build `bel-server` from this branch with CUDA, then:

```sh
hf download ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf --local-dir models

python3 bench-draft-length/bench.py --server ./build/bin/bel-server --args "-m models/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf -md models/dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf -ngl all -ngld all --fit off --load-mode none --spec-type draft-dflash2 --spec-draft-sampling probabilistic -fa on -ctk q8_0 -ctv q8_0 -c 32768 --jinja"
```

The full run took 25 minutes on a 16 GB card. For a short check, add `--only "fixed 4,fixed 15,auto" --passes 1`. To use another target and DFlash2 draft, change `--args`.

The last line of the output is the cost measured on your machine. If it is far from 0.038, run again with `--cost`.

To print the table below from the raw data: `python3 bench-draft-length/bench.py --report bench-draft-length/results.json`

## Results

RTX 5060 Ti 16 GB (memory +2000 MHz, PCIe 3.0 x8), driver 621.24, CUDA 13.3.1, WSL2 with Docker, 2026-12-24. Draft SHA-256 `0293c28e24edb277...`. Raw data: `results.json`.

median tok/s (min-max), 3 seeds x 2 passes per cell

| draft | code | reasoning | prose | rewrite | geometric mean | accepted per round | ms per round |
|---|---|---|---|---|---|---|---|
| fixed 4 | 78.2 (72-82) | 76.5 (70-79) | 45.1 (40-47) | 91.6 (87-96) | 70.5 | 2.26 | 50.6 |
| fixed 7 | 91.1 (80-98) | 89.5 (83-94) | 35.9 (35-40) | 123.8 (117-128) | 77.6 | 2.83 | 58.8 |
| fixed 15 | 111.8 (100-119) | 95.5 (94-103) | 36.2 (36-38) | 163.5 (138-191) | 89.2 | 3.64 | 66.1 |
| 15, p-min 0.3 | 102.9 (89-113) | 81.4 (73-97) | 29.4 (26-33) | 150.6 (148-164) | 78.0 | 3.26 | 71.9 |
| auto | 112.2 (100-118) | 94.5 (91-103) | 43.0 (42-45) | 166.4 (140-194) | 93.3 | 3.52 | 59.0 |

measured cost for this machine: 0.031

The two passes gave the same tokens for every seed, so each cell has 3 different answers, each measured twice.

On code, reasoning and rewrite, `auto` drafted and accepted exactly the same tokens as `fixed 15`: it never went short there, and the difference is timing noise. On prose it went short in all answers.
