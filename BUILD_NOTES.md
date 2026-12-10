# Shortest Path Blitz — build notes

Entry for `u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6`
(pot $2; 1st $1.30 / 2nd $0.40 / 3rd $0.30; deadline 2026-12-12T23:00Z).
Handle @kalluto. BUILD ONLY — no submit without the user confirming the
exact commit + title.

## Method

The top-rank analysis (`workspace/makefun/code-sprints-toprank.md`, §2)
showed the leaders converged on one stack; this entry implements it:

1. **One Dijkstra per distinct source, never per query.** Queries are
   grouped by source and deduplicated by pair (the 50k-queries / 25-pairs
   hidden test collapses to 25 answers). Each run stops the moment its
   source's targets are all settled. `s == t` answers 0 without a search.
2. **Packed single-int heap keys** (`dist << 15 | node`, N ≤ 25,000 <
   2^15) so `heapq` compares one int, not a tuple.
3. **C-speed parsing.** The `_json` C scanner over the whole file:
   `json.loads(b'[' + data.replace(b' ', b',').replace(b'\n', b',')[:-1]
   + b']')`, with a `map(int, data.split())` fallback. Measured 9.8 ms vs
   29.9 ms for split+map on the practice input (local, 5-run mean).
4. **Dial cyclic buckets when max edge weight ≤ 2** (the 0/1/2 ties test).
   Bucket span is at most maxw, so `dist mod (maxw+1)` is unambiguous;
   bucket count ≤ 3. A `pending` counter terminates the run when all
   remaining targets are unreachable (an empty-bucket scan would spin
   forever otherwise).
5. **Zero-weight fast path in heap mode.** Zero edges settle their targets
   at the same distance via a stack, no heap push. Correctness: the popped
   distance d is the minimum unsettled distance, and zero edges keep d, so
   d is final for those nodes; settled nodes are marked with a dist
   sentinel of -1, which also makes stale heap entries fail the
   `dist[u] != d` check with a single comparison.
6. **Touched-list distance reset.** No fresh N-array per source — the
   458/291-source hidden tests punish per-source setup cost.
7. **Exact Python ints throughout** (answers pass 2^53); INF = 2^62.
   Parallel edges are all kept (keeping only first/last is a listed bug);
   zero edges, zero cycles, self-loops all handled.
8. **File I/O the portable way.** Input from `MAKEFUN_INPUT_DIR`, output
   to `MAKEFUN_OUTPUT_DIR`, falling back to `/input` / `/output`. See
   "The /input lesson" below — this was a real bug found by grade-local.

## Validation

- Kit `grade-local --driver process --worktree` (Python 3.13.0):
  **4/4 public examples pass, score 100** (ex1-brief, ex2-edges,
  ex3-single, p1-practice). Note: this machine has no Python 3.13, so a
  standalone 3.13.0 was downloaded from astral-sh/python-build-standalone
  into `workspace/py313-python/` for the check; the grader runs 3.13.17.
- 9 synthetic hidden-like tests (chain 20k nodes, fan-out 21k, 0/1/2 ties
  grid, repeated pairs 50k/25, many sources 291, random sparse 15k,
  road grid, hand-made edge cases, no edges) all match an independent
  plain-heapq reference implementation exactly.
- Determinism: outputs byte-identical across repeated runs (required —
  the grader runs each case twice).
- Local CPU time (`process_time`, median, this VM): practice ~85 ms,
  chain ~103 ms, fan-out ~160 ms, ties ~82 ms (Dial), sparse ~79 ms,
  road ~52 ms, many-sources ~26 ms, repeated-pairs ~161 ms. About 15%
  faster than v1 of this solver (split parse + `_relax`/`_settle` calls +
  `done` bytearray) and ~15–20% faster than the plain reference on the
  same cases. Dev-board bar to beat: 118,300 µs (prize 1), 124,000 µs
  (last paid place), ~130,900 µs (top-9 heat). Local numbers are not
  grader numbers — the grader is 5–8x slower than a fast laptop and the
  dev cpu_us is net of the null control — so treat them as relative only.

## The /input lesson (found by grade-local, 2026-12-09)

The first grade-local run failed 0/4 with `IndexError` at the adjacency
build. Cause: the program read `/input` by absolute path and took the
first file listed — but under the local process driver `/input` is a
shared root directory, and a sibling agent's concurrent knapsack
grade-local had left a stale `f10-valuedp.in` there. The harness source
(`grader/sandbox/types.ts`, `MOUNT_POINTS`) says every mount stands in
for itself in the environment: `/input` → `MAKEFUN_INPUT_DIR`,
`/output` → `MAKEFUN_OUTPUT_DIR`. On the process driver those point at
the per-run host directories; in a container they are `/input` /
`/output`. The program now reads `MAKEFUN_INPUT_DIR` /
`MAKEFUN_OUTPUT_DIR` first (with `/input` / `/output` fallback), and
when the input dir holds more than one file it validates candidates by
token count (`3 + 3M + 2Q`) and takes the newest valid one. After this
fix, grade-local passes 4/4. In real server grading (docker) `/input`
holds exactly one file, so the fallback path is safe either way.

## Rejected ideas (measured or reasoned, not built)

- **Degree-(1,≤1) chain/leaf contraction** (rank 1's edge, ~12.5% of its
  gap): would help the chain test only, needs cycle guards in the walk,
  and a bug zeroes the entry via the pass-everything gate. Skipped.
- **Dead-end skip** (don't push out-degree-0 non-targets): measured only
  ~2,200 dead non-targets on the synthetic fan-out (17% dead, 1,318 of
  them targets) — the per-edge check overhead eats the saving. Skipped.
- **Dial for the road grid** (weights 1–1,000 + highways to 27,692):
  bucket count 27,693 and distance-span advances up to ~10^6 make it
  slower than heapq. Dial stays gated to maxw ≤ 2.
- **Floats / `10**9` INF / first-or-last parallel edge / per-query search**:
  all listed planted bugs in the rules; none used.

## Files

- `main.py` — the entry (Python 3.13, stdlib only).
- `README.md` — badges + method + validation.
- `LICENSE` — MIT.
- Work files (not submitted): `workspace/makefun/sp-work/` — solver
  versions, benchmark/profiling scripts, synthetic test generator,
  grade-local output.
