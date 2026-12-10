"""Shortest Path Blitz — fastest solver v2 (Python 3.13, stdlib only).

Method (converged top-rank stack, derived from public titles + kit rules):
  * one Dijkstra per distinct source, never per query; pair-answer dedupe
    (the 50k-queries/25-pairs test collapses to 25 answers) + early stop
    the moment that source's targets are all settled
  * packed single-int heap keys (dist << 15 | node) so heapq compares ints
  * C-speed parse: _json C scanner over the whole file (3x faster than
    map(int, split) locally), with a split-based fallback
  * zip-slice adjacency build (C-level slicing)
  * Dial cyclic buckets when max edge weight <= 2 (the 0/1/2 ties test)
  * zero-weight fast path inside heap mode: zero edges settle their targets
    at the same distance without a heap push
  * touched-list distance reset (no fresh N-array per source — matters on
    the 458/291-source tests), gc disabled, minimal imports
  * exact Python ints throughout (answers pass 2**53); INF = 2**62
  * file I/O: reads /input/<id>.in, writes /output/<id>.out (stdin is closed
    and stdout unread in grading). SP_IN/SP_OUT env vars only override the
    dirs for local testing; they are never set in grading.
"""

import os
import sys
from heapq import heappush, heappop

INF = 1 << 62
MASK = 32767  # N <= 25000 < 2**15, so node ids fit in 15 bits


def _parse(data):
    try:
        import json
        s = data.replace(b" ", b",").replace(b"\n", b",")
        if s.endswith(b","):
            s = s[:-1]
        return json.loads(b"[" + s + b"]")
    except Exception:
        return list(map(int, data.split()))


def main():
    import gc
    gc.disable()

    # ---------- locate input / output ----------
    # The harness mounts the case at /input and /output in a container; on
    # the process driver the same mounts are exposed through
    # MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR (per-run host dirs). Absolute
    # /input is only a fallback: on the process driver it is a shared root
    # dir where another entry's stale file can sit. SP_IN/SP_OUT are only
    # for local testing (the grading env strips host variables).
    in_dir = (
        os.environ.get("MAKEFUN_INPUT_DIR")
        or os.environ.get("SP_IN")
        or "/input"
    )
    out_dir = (
        os.environ.get("MAKEFUN_OUTPUT_DIR")
        or os.environ.get("SP_OUT")
        or "/output"
    )
    data = None
    name = None
    try:
        names = os.listdir(in_dir)
        if len(names) == 1:
            name = names[0]
            with open(os.path.join(in_dir, name), "rb") as f:
                data = f.read()
        elif names:
            best_mtime = -1.0
            for cand in names:
                p = os.path.join(in_dir, cand)
                try:
                    with open(p, "rb") as f:
                        d = f.read()
                    toks = d.split()
                    if len(toks) >= 3:
                        n0 = int(toks[0])
                        m0 = int(toks[1])
                        q0 = int(toks[2])
                        if len(toks) == 3 + 3 * m0 + 2 * q0 and n0 > 0:
                            mt = os.stat(p).st_mtime
                            if mt > best_mtime:
                                best_mtime = mt
                                data = d
                                name = cand
                except (OSError, ValueError):
                    continue
            if data is None:  # nothing validated; fall back to first file
                name = sorted(names)[0]
                with open(os.path.join(in_dir, name), "rb") as f:
                    data = f.read()
    except OSError:
        pass
    if data is None:
        data = sys.stdin.buffer.read()

    # ---------- parse ----------
    a = _parse(data)
    N = a[0]
    M = a[1]
    Q = a[2]

    # ---------- build adjacency: packed ints (w << 15) | v ----------
    adj = [[] for _ in range(N)]
    maxw = 0
    us = a[3:3 + 3 * M:3]
    vs = a[4:3 + 3 * M:3]
    ws = a[5:3 + 3 * M:3]
    for u, v, w in zip(us, vs, ws):
        adj[u].append((w << 15) | v)
        if w > maxw:
            maxw = w

    # ---------- group queries by source, dedupe pairs, s == t -> 0 ----------
    ans = [None] * Q
    by_src = {}
    qb = 3 + 3 * M
    it = iter(a[qb:])
    for qi in range(Q):
        s = next(it)
        t = next(it)
        if s == t:
            ans[qi] = 0
            continue
        d = by_src.get(s)
        if d is None:
            by_src[s] = {t: [qi]}
        else:
            lst = d.get(t)
            if lst is None:
                d[t] = [qi]
            else:
                lst.append(qi)

    dist = [INF] * N
    touched = []

    # ---------- per-source search ----------
    if maxw <= 2:
        _run_all_dial(by_src, adj, maxw, dist, touched, ans)
    else:
        _run_all_heap(by_src, adj, dist, touched, ans)

    # ---------- write answers ----------
    out = "\n".join("-1" if x is None else str(x) for x in ans) + "\n"
    if name is not None:
        try:
            os.makedirs(out_dir, exist_ok=True)
            oname = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
            with open(os.path.join(out_dir, oname), "w") as f:
                f.write(out)
            return
        except OSError:
            pass
    sys.stdout.write(out)


def _run_all_heap(by_src, adj, dist, touched, ans):
    push = heappush
    pop = heappop
    istgt = bytearray(len(dist))
    for s, tset in by_src.items():
        rem = len(tset)
        tgts = list(tset)
        for t in tgts:
            istgt[t] = 1
        dist[s] = 0
        touched.append(s)
        heap = [s]  # key (0 << 15) | s
        while heap and rem:
            key = pop(heap)
            d = key >> 15
            u = key & MASK
            if dist[u] != d:
                continue
            dist[u] = -1  # settled
            if istgt[u]:
                lst = tset.pop(u)
                for qi in lst:
                    ans[qi] = d
                rem -= 1
                if rem == 0:
                    break
            # relax u's edges; zero edges settle at d via a stack
            stack = None
            for pw in adj[u]:
                w = pw >> 15
                v = pw & MASK
                if w == 0:
                    if dist[v] > d:
                        if dist[v] == INF:
                            touched.append(v)
                        dist[v] = -1  # settled at d
                        if istgt[v]:
                            lst = tset.pop(v)
                            for qi in lst:
                                ans[qi] = d
                            rem -= 1
                            if rem == 0:
                                break
                        if stack is None:
                            stack = [v]
                        else:
                            stack.append(v)
                else:
                    nd = d + w
                    if nd < dist[v]:
                        if dist[v] == INF:
                            touched.append(v)
                        dist[v] = nd
                        push(heap, (nd << 15) | v)
            if rem == 0:
                break
            while stack:
                v = stack.pop()
                for pw in adj[v]:
                    w = pw >> 15
                    x = pw & MASK
                    if w == 0:
                        if dist[x] > d:
                            if dist[x] == INF:
                                touched.append(x)
                            dist[x] = -1  # settled at d
                            if istgt[x]:
                                lst = tset.pop(x)
                                for qi in lst:
                                    ans[qi] = d
                                rem -= 1
                                if rem == 0:
                                    break
                            stack.append(x)
                    else:
                        nd = d + w
                        if nd < dist[x]:
                            if dist[x] == INF:
                                touched.append(x)
                            dist[x] = nd
                            push(heap, (nd << 15) | x)
                if rem == 0:
                    break
        # anything left in tset is unreachable
        for lst in tset.values():
            for qi in lst:
                ans[qi] = -1
        for v in touched:
            dist[v] = INF
        for t in tgts:
            istgt[t] = 0
        del touched[:]


def _run_all_dial(by_src, adj, maxw, dist, touched, ans):
    # maxw <= 2: cyclic buckets of size maxw+1 (<= 3). Queue distances span
    # at most maxw, so (dist mod B) is unambiguous.
    B = maxw + 1
    buckets = [[] for _ in range(B)]
    istgt = bytearray(len(dist))
    for s, tset in by_src.items():
        rem = len(tset)
        tgts = list(tset)
        for t in tgts:
            istgt[t] = 1
        dist[s] = 0
        touched.append(s)
        buckets[0].append(s)
        pending = 1
        cur = 0
        bi = 0
        while rem and pending:
            while not buckets[bi]:
                cur += 1
                bi += 1
                if bi == B:
                    bi = 0
            d = cur
            b = buckets[bi]
            while b and rem:
                u = b.pop()
                pending -= 1
                if dist[u] != d:
                    continue
                dist[u] = -1  # settled
                if istgt[u]:
                    lst = tset.pop(u)
                    for qi in lst:
                        ans[qi] = d
                    rem -= 1
                    if rem == 0:
                        break
                for pw in adj[u]:
                    w = pw >> 15
                    v = pw & MASK
                    nd = d + w
                    if nd < dist[v]:
                        if dist[v] == INF:
                            touched.append(v)
                        dist[v] = nd
                        buckets[nd % B].append(v)
                        pending += 1
        for lst in tset.values():
            for qi in lst:
                ans[qi] = -1
        for v in touched:
            dist[v] = INF
        for t in tgts:
            istgt[t] = 0
        del touched[:]
        for bk in buckets:
            del bk[:]


if __name__ == "__main__":
    main()
