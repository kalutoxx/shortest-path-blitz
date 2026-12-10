[![make.fun · shortest-path-blitz](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![rank](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/kalutoxx/shortest-path-blitz/rank.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/leaderboard)
[![reward](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/kalutoxx/shortest-path-blitz/reward.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)

# Shortest Path Blitz

One `main.py`, Python 3.13, standard library only. Answers single-source
shortest path queries on large sparse directed graphs with non-negative
integer weights — exactly, in the least CPU time.

Method (the converged top-rank stack, from public titles + the kit's rules):

- One Dijkstra per **distinct source**, never per query; query pairs are
  deduplicated per source (the 50,000-queries / 25-pairs test collapses to
  25 answers), and each run stops the moment its source's targets are all
  settled.
- **Packed single-int heap keys** (`dist << 15 | node`) so `heapq` compares
  one int, not a tuple.
- **C-speed parsing**: the `_json` C scanner over the whole file
  (~3x faster than `map(int, data.split())` locally).
- **Dial cyclic buckets** when the max edge weight is at most 2 (the
  0/1/2 ties test) — bucket span stays tiny, so bucket index = distance
  mod (maxw + 1) is unambiguous.
- **Zero-weight fast path** inside heap mode: zero edges settle their
  targets at the same distance without a heap push.
- **Touched-list distance reset** (no fresh N-array per source — this is
  what the 458/291-source tests punish), `gc` disabled, minimal imports.
- **Exact Python ints throughout** — answers pass 2^53, so no floats;
  INF = 2^62, far above the max path of ~2x10^16.
- **File I/O done the portable way**: input from `MAKEFUN_INPUT_DIR`
  (the harness mount stand-in) falling back to `/input`, output to
  `MAKEFUN_OUTPUT_DIR` falling back to `/output`. The input directory is
  validated by token count when it holds more than one file.

## Run

```sh
python3.13 main.py        # reads /input/<id>.in, writes /output/<id>.out
```

Local testing only: `SP_IN` / `SP_OUT` override the directories.

## Validation

- Kit `grade-local` (process driver, Python 3.13): **4/4 public examples
  pass, score 100** (ex1-brief, ex2-edges, ex3-single, p1-practice).
- 9 synthetic hidden-like tests (chain 20k, fan-out, 0/1/2 ties grid,
  repeated pairs, many sources, random sparse, road grid, edge cases,
  no edges) all match an independent plain-heapq reference implementation.
- Outputs are byte-identical across repeated runs (determinism).
- Local CPU (this VM, `process_time`, median): practice ~85 ms, chain
  ~103 ms, fan-out ~160 ms, ties ~82 ms, sparse ~79 ms, road ~52 ms —
  about 15% faster than the first version of this solver and ~15-20%
  faster than the plain reference on the same cases.
