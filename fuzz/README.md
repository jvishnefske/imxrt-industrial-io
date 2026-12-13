# Fuzzing

Coverage-guided fuzzing with [atheris](https://github.com/google/atheris) (libFuzzer for Python) of the text
parsers in `tools/`.

| Target | Entry point | Oracles |
| --- | --- | --- |
| `sexp` | `gen.sexp.parse` (KiCad s-expressions) | only `ValueError`; `parse(board.dump(tree)) == tree`, strings and bare atoms kept distinct |
| `pinparse` | `gen.pinparse.build` (datasheet contact tables, `pdftotext -layout` text) | only `ValueError`; every ball is a real grid cell and appears once; rows sorted, all CSV columns |
| `pinmux` | `rt1062_pinmux.build` (`fsl_iomuxc.h`) with the pad list from `data/rt1062_balls.csv` | never raises; each row comes from a matching `#define`; registers are hex; rows sorted |
| `balls` | `gen.balls.split_ball`, `ball_xy` | only `ValueError`; an accepted id formats back to itself and lies on the package |

## Run locally

```sh
pip install atheris==3.1.0      # Python 3.12/3.13
just fuzz 60                    # every target, 60 s each
python3 fuzz/fuzz_sexp.py <crash-file>   # reproduce
```

`fuzz/work/<target>/` collects new inputs (git-ignored); `fuzz/corpus/<target>/` holds the checked-in seeds
(a library footprint from `data/`, a generated BGA footprint, `#define`s rebuilt from
`data/rt1062_pinmux.csv`, and a synthetic contact-table excerpt).

## CI

`.github/workflows/fuzz.yml` runs every target for 60 s on pull requests and pushes to `main`, for 10 minutes
on the daily schedule, and for a chosen number of seconds via `workflow_dispatch`. The generated corpus is
carried between runs with `actions/cache`; crashing inputs are uploaded as artifacts.
