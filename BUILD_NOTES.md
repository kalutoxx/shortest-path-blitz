# Shortest Path Blitz v2 — build notes

Entry for `u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6`
(pot $2; 1st $1.30 / 2nd $0.40 / 3rd $0.30; deadline 2026-12-12T23:00Z).
Handle @kalluto. v2 replaces v1 (commit 8b4d25b, submission
01a25ed1-112e-7537-aa10-d73635972d15) under Force_Last.

## What changed vs v1

From the v2 research plan (`workspace/makefun/code-sprints-v2-plan.md`,
§2; full report `workspace/makefun/shortest-path-v2-exp/REPORT.md`),
`final2.py` = micro-opts + flat target array + gated inline chain-walk
+ gated bidirectional few-pair + direct `_json` import:

1. **Micro-opts** (parse/grouping/output): `_json` via `translate`,
   `"\n".join(map(str, ans))` output, zip-slice grouping. −3.3% total.
2. **Flat target array**: `[None]*N` holding each target's query-index
   list, set/cleared per source via the touched pattern — replaces the
   `istgt` bytearray + `tset.pop(u)` dict hash per settled target. −3.5%.
3. **Inline chain walk** (gated): relaxing u→v with indeg(v)==1 settles
   v immediately (its only path is via u) with no heap push, and walks
   its single-successor chain the same way, answering targets en route.
   Gate: mean nodes/source ≥ 500 AND degree-(1,1) fraction ≥ 10%;
   indeg computed only when gate 1 passes. Two bugs were found and fixed
   during research by the reference-output check (self-loop infinite
   loop; branching walk nodes' edges never relaxed — 7,885/10,000 wrong
   in the buggy version). The shipped code is the fixed inline walk.
4. **Bidirectional Dijkstra, few-pair mode** (gated to ≤ 64 distinct
   pairs and N ≥ 1,000): forward from s + backward on reversed edges
   from t, stop when top_f + top_b ≥ μ. Only the repeated-pairs family
   hits this gate among the test cases.
5. **Direct `_json` import**: `from _json import make_scanner` with a
   minimal context object — `import json` costs ~10.8 ms CPU per fresh
   process (json/__init__ + re), and the grader runs a fresh process per
   case, so it counts in full against the null control. Parse speed is
   identical.

Unchanged from v1: packed-int Dijkstra per source + early stop + pair
dedupe, Dial cyclic buckets (maxw ≤ 2), zero-weight fast path, exact
ints (INF = 2^62), file I/O (`MAKEFUN_INPUT_DIR` /
`MAKEFUN_OUTPUT_DIR` first, `/input` / `/output` fallback, token-count
validation for multi-file dirs).

## Rejected (measured, do not re-add)

- Preprocessing chain/leaf contraction: +8.9% (setup eats the saving).
- Radix heap: +41…+90% everywhere (Python bucket overhead ≫ C heapq).
- Dial on road (cyclic, ungated): +19.3%; Dial + heap of bucket
  distances: +35.8% on road.
- CSR adjacency full variant: +9.9% (build eats the search win).
- Parallel to/w lists: +7…+26%; tuple adj: inconsistent.
- `os._exit(0)`: NOT verified (contradictory fresh-subprocess numbers,
  ±25% noise) — deliberately not included in v2.

## Validation (this build, same machine, Python 3.13.0)

- Kit `grade-local --driver process --worktree`: **4/4, score 100**
  (v1 also 4/4, score 100 — the gate is speed, not correctness).
- ABAB in-process CPU, 9 reps, 9 heavy cases, all byte-identical:
  total **698.1 → 575.0 ms (−17.6%)**; practice −6.7%, chain −25.7%,
  fan-out −1.3%, repeated −59.4%, ties +1.5%, road +3.1%, sparse −0.9%,
  manysrc −4.5%, edgecases −2.8%.
- Full 13-case suite (4 public + 9 synthetic) byte-identical
  in-process (3 reps) and in a fresh subprocess (13/13 OK).
- Determinism: outputs byte-identical across repeated runs.

## Honest standing

Likely still ~10–25% behind #1 (marcus-rashford, 73,500 µs) on the dev
proxy; the biggest verified wins are on hidden-test families (chain,
repeated-pairs). Open next steps (research §6): deferred heap pushes
(the one top-1 technique not cracked), `_exit` verification on a quiet
machine, cheaper road gate-2 proxy.
