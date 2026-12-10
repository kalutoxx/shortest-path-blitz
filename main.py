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
_TR = bytes.maketrans(b" \n", b",,")
MASK = 32767  # N <= 25000 < 2**15, so node ids fit in 15 bits


class _Ctx:
    # minimal context for _json.make_scanner: avoids `import json`
    # (which costs ~10.8 ms CPU per fresh process: json/__init__ + re).
    object_hook = None
    object_pairs_hook = None
    parse_float = float
    parse_int = int
    parse_constant = None
    strict = True
    memo = {}


def _parse(data):
    try:
        from _json import make_scanner
        scan = make_scanner(_Ctx())
        obj, _ = scan((b"[" + data.translate(_TR).rstrip(b",") + b"]").decode(), 0)
        return obj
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
    ans = [-1] * Q
    by_src = {}
    _n_pairs = 0
    qb = 3 + 3 * M
    for qi, (s, t) in enumerate(zip(a[qb::2], a[qb + 1::2])):
        if s == t:
            ans[qi] = 0
            continue
        d = by_src.get(s)
        if d is None:
            by_src[s] = {t: [qi]}
            _n_pairs += 1
        else:
            lst = d.get(t)
            if lst is None:
                d[t] = [qi]
                _n_pairs += 1
            else:
                lst.append(qi)

    dist = [INF] * N
    touched = []

    # ---------- per-source search ----------
    if maxw <= 2:
        _run_all_dial(by_src, adj, maxw, dist, touched, ans)
    elif _n_pairs <= 64 and N >= 1000:
        # few distinct pairs, large graph: bidirectional per pair
        radj = [[] for _ in range(N)]
        for u, v, w in zip(us, vs, ws):
            radj[v].append((w << 15) | u)
        _run_all_bidir(by_src, adj, radj, dist, touched, ans)
    else:
        # inline chain walk only where it can pay: large mean reach per
        # source (gate 1, free) and enough degree-(1,1) nodes (gate 2).
        # indeg is computed only when gate 1 passes, so small-source
        # cases pay nothing.
        if N >= 500 * max(1, len(by_src)):
            indeg = [0] * N
            for v in vs:
                indeg[v] += 1
            n11 = 0
            for v in range(N):
                if indeg[v] == 1 and len(adj[v]) == 1:
                    n11 += 1
            if n11 * 10 >= N:
                _run_all_heap_walk(by_src, adj, indeg, dist, touched, ans)
            else:
                _run_all_heap(by_src, adj, dist, touched, ans)
        else:
            _run_all_heap(by_src, adj, dist, touched, ans)

    # ---------- write answers ----------
    out = "\n".join(map(str, ans)) + "\n"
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


def _run_all_heap_walk(by_src, adj, indeg, dist, touched, ans):
    push = heappush
    pop = heappop
    tgt = [None] * len(dist)
    for s, tset in by_src.items():
        rem = len(tset)
        tgts = list(tset)
        for t in tgts:
            tgt[t] = tset[t]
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
            lst = tgt[u]
            if lst is not None:
                tgt[u] = None
                for qi in lst:
                    ans[qi] = d
                rem -= 1
                if rem == 0:
                    break
            for pw in adj[u]:
                w = pw >> 15
                v = pw & MASK
                nd = d + w
                if indeg[v] == 1 and dist[v] == INF:
                    # Inline chain walk, zero allocation on linear chains.
                    # v's only path is via u, so nd is final; every node
                    # settled here has a final distance (indeg==1 chain),
                    # so targets are answered immediately and no heap push
                    # is needed. Branches push walk-roots (packed ints)
                    # onto a lazily-created stack; multi-predecessor
                    # successors go to the heap as usual.
                    stack = None
                    cur = v
                    cd = nd
                    while True:
                        if dist[cur] != INF:
                            if stack:
                                key = stack.pop()
                                cd = key >> 15
                                cur = key & MASK
                                continue
                            break
                        touched.append(cur)
                        dist[cur] = -1
                        lst2 = tgt[cur]
                        if lst2 is not None:
                            tgt[cur] = None
                            for qi in lst2:
                                ans[qi] = cd
                            rem -= 1
                            if rem == 0:
                                break
                        au = adj[cur]
                        if len(au) == 1:
                            pw2 = au[0]
                            nxt = pw2 & MASK
                            if indeg[nxt] == 1:
                                cd += pw2 >> 15
                                cur = nxt
                                continue
                            nd2 = cd + (pw2 >> 15)
                            if nd2 < dist[nxt]:
                                if dist[nxt] == INF:
                                    touched.append(nxt)
                                dist[nxt] = nd2
                                push(heap, (nd2 << 15) | nxt)
                            if stack:
                                key = stack.pop()
                                cd = key >> 15
                                cur = key & MASK
                                continue
                            break
                        if len(au) == 0:
                            if stack:
                                key = stack.pop()
                                cd = key >> 15
                                cur = key & MASK
                                continue
                            break
                        for pw2 in au:
                            w2 = pw2 >> 15
                            x = pw2 & MASK
                            nd2 = cd + w2
                            if indeg[x] == 1 and dist[x] == INF:
                                if stack is None:
                                    stack = [(nd2 << 15) | x]
                                else:
                                    stack.append((nd2 << 15) | x)
                            elif nd2 < dist[x]:
                                if dist[x] == INF:
                                    touched.append(x)
                                dist[x] = nd2
                                push(heap, (nd2 << 15) | x)
                        if stack:
                            key = stack.pop()
                            cd = key >> 15
                            cur = key & MASK
                            continue
                        break
                    if rem == 0:
                        break
                elif nd < dist[v]:
                    if dist[v] == INF:
                        touched.append(v)
                    dist[v] = nd
                    push(heap, (nd << 15) | v)
            if rem == 0:
                break
        # anything left in tset is unreachable (ans already -1)
        for v in touched:
            dist[v] = INF
        for t in tgts:
            tgt[t] = None
        del touched[:]




def _bidir_pair(s, t, adj, radj, distf, distb, touched):
    N = len(distf)
    donef = bytearray(N)
    doneb = bytearray(N)
    hf = [s]
    hb = [t]
    distf[s] = 0
    distb[t] = 0
    touched.append(s)
    touched.append(t)
    mu = INF
    while hf and hb:
        while hf:
            k = hf[0]
            if distf[k & MASK] == (k >> 15) and not donef[k & MASK]:
                break
            heappop(hf)
        while hb:
            k = hb[0]
            if distb[k & MASK] == (k >> 15) and not doneb[k & MASK]:
                break
            heappop(hb)
        if not hf or not hb:
            break
        if (hf[0] >> 15) + (hb[0] >> 15) >= mu:
            break
        if (hf[0] >> 15) <= (hb[0] >> 15):
            key = heappop(hf)
            d = key >> 15
            u = key & MASK
            if donef[u] or distf[u] != d:
                continue
            donef[u] = 1
            if distb[u] < INF:
                nd = d + distb[u]
                if nd < mu:
                    mu = nd
            for pw in adj[u]:
                w = pw >> 15
                v = pw & MASK
                nd = d + w
                if nd < distf[v]:
                    if distf[v] == INF:
                        touched.append(v)
                    distf[v] = nd
                    heappush(hf, (nd << 15) | v)
                    if distb[v] < INF and nd + distb[v] < mu:
                        mu = nd + distb[v]
        else:
            key = heappop(hb)
            d = key >> 15
            u = key & MASK
            if doneb[u] or distb[u] != d:
                continue
            doneb[u] = 1
            if distf[u] < INF:
                nd = d + distf[u]
                if nd < mu:
                    mu = nd
            for pw in radj[u]:
                w = pw >> 15
                v = pw & MASK
                nd = d + w
                if nd < distb[v]:
                    if distb[v] == INF:
                        touched.append(v)
                    distb[v] = nd
                    heappush(hb, (nd << 15) | v)
                    if distf[v] < INF and nd + distf[v] < mu:
                        mu = nd + distf[v]
    return -1 if mu == INF else mu


def _run_all_bidir(by_src, adj, radj, dist, touched, ans):
    distb = [INF] * len(dist)
    for s, tset in by_src.items():
        for t, lst in tset.items():
            d = _bidir_pair(s, t, adj, radj, dist, distb, touched)
            for v in touched:
                dist[v] = INF
                distb[v] = INF
            del touched[:]
            for qi in lst:
                ans[qi] = d


def _run_all_heap(by_src, adj, dist, touched, ans):
    push = heappush
    pop = heappop
    tgt = [None] * len(dist)
    for s, tset in by_src.items():
        rem = len(tset)
        tgts = list(tset)
        for t in tgts:
            tgt[t] = tset[t]
        dist[s] = 0
        touched.append(s)
        heap = [s]
        while heap and rem:
            key = pop(heap)
            d = key >> 15
            u = key & MASK
            if dist[u] != d:
                continue
            dist[u] = -1
            lst = tgt[u]
            if lst is not None:
                tgt[u] = None
                for qi in lst:
                    ans[qi] = d
                rem -= 1
                if rem == 0:
                    break
            stack = None
            for pw in adj[u]:
                w = pw >> 15
                v = pw & MASK
                if w == 0:
                    if dist[v] > d:
                        if dist[v] == INF:
                            touched.append(v)
                        dist[v] = -1
                        lst = tgt[v]
                        if lst is not None:
                            tgt[v] = None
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
                            dist[x] = -1
                            lst = tgt[x]
                            if lst is not None:
                                tgt[x] = None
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
        for v in touched:
            dist[v] = INF
        for t in tgts:
            tgt[t] = None
        del touched[:]

def _run_all_dial(by_src, adj, maxw, dist, touched, ans):
    # maxw <= 2: cyclic buckets of size maxw+1 (<= 3). Queue distances span
    # at most maxw, so (dist mod B) is unambiguous.
    B = maxw + 1
    buckets = [[] for _ in range(B)]
    tgt = [None] * len(dist)
    for s, tset in by_src.items():
        rem = len(tset)
        tgts = list(tset)
        for t in tgts:
            tgt[t] = tset[t]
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
                lst = tgt[u]
                if lst is not None:
                    tgt[u] = None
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
        for v in touched:
            dist[v] = INF
        for t in tgts:
            tgt[t] = None
        del touched[:]
        for bk in buckets:
            del bk[:]


if __name__ == "__main__":
    main()
