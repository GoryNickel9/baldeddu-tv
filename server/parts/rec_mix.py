# TubeHaus server part, loaded by tubehaus_server.py into its shared namespace.
# Account-local Home composition. 5% is exactly one video in each group of 20.
HOME_MIX_DEFAULT = {"interests": 35, "subscriptions": 25, "related": 20, "discovery": 15, "explore": 5}
HOME_MIX_SIZE = 20
HOME_MIX_STEP = 100 // HOME_MIX_SIZE
HOME_MIX_REPEAT = 2


def _mix_valid(value):
    return (
        isinstance(value, dict)
        and value.keys() == HOME_MIX_DEFAULT.keys()
        and all(type(v) is int and 0 <= v <= 100 and v % HOME_MIX_STEP == 0 for v in value.values())
        and sum(value.values()) == 100
    )


def _mix_read(d):
    weights = d.get("homeMix")
    return {k: weights[k] for k in HOME_MIX_DEFAULT} if _mix_valid(weights) else dict(HOME_MIX_DEFAULT)


def _mix_filter(lib, libv, pools, *, shorts=False):
    # Resume positions control the Continue row, never membership in history.
    # Keep the 90% cutoff for legacy video positions without metadata.
    # Shorts retain their own rule: a partial position overrides history.
    pos = lib.get("pos", {})
    ids = {v["id"] for pool in pools for v in pool if v}

    seen = {v.get("id") for v in lib.get("hist", []) if isinstance(v, dict)}
    check = []
    for vid in ids - libv["skip"]:
        p = pos.get(vid)
        if (isinstance(p, list) and len(p) >= 2 and all(type(x) in (int, float) for x in p[:2]) and p[1] > 0):
            if p[0] / p[1] >= (0.93 if shorts else 0.90):
                libv["skip"].add(vid)
                continue
            if shorts:
                continue
        if vid in seen:
            libv["skip"].add(vid)
        else:
            check.append(vid)
    with yt_lock:
        for i in range(0, len(check), 400):
            libv["skip"].update(_takeout_index(check=check[i:i+400]))


def _mix_rank(d, libv, ranked, order, n, fresh, rnd, affinity):
    """Use a single pool per ID and smooth weighted round robin per 20 results.
    Exhausted sources immediately yield their slots. Zero always means off.
    Prefer fresh subscriptions and keep their tail, as in the original Home.
    """
    weights = libv["mix"]
    groups = {k: [] for k in HOME_MIX_DEFAULT if weights[k]}
    for _, v in ranked:
        cid, src = v.get("authorId"), v.get("src")
        known = d["ch"].get(cid, 0)
        if cid in libv["subs"]:
            lane = "subscriptions"
        elif src == "rel":
            lane = "related"
        elif known > 0 or src in ("chan", "kw"):
            lane = "interests"
        elif cid and cid not in d["ch"] and affinity.get(v["id"], 0) > 0:
            lane = "discovery"
        else:
            lane = "explore"
        if lane in groups:
            groups[lane].append(v)
    subs = groups.get("subscriptions", [])
    subs.sort(
        key=lambda v: (
            not v.get("live"),
            order[v["id"]] if v.get("live") else 0,
            not fresh(v),
            d["ch"].get(v.get("authorId"), 0) <= -3,
        )
    )
    rnd.shuffle(groups.get("explore", []))
    if "misses" in d.get("_personal", {}) and "explore" in groups:
        groups["explore"].sort(key=lambda v: v["recReason"]["ignored"] >= 2)
    out, previous, italian = [], None, 0
    while len(out) < n:
        active = [k for k, pool in groups.items() if pool]
        if not active:
            break
        if len(out) % HOME_MIX_SIZE == 0:
            credit = dict.fromkeys(groups, 0)
            counts = {}
        for lane in active:
            credit[lane] += weights[lane]
        lane = max(active, key=credit.get)
        if not out and subs and subs[0].get("live"):
            lane = "subscriptions"
        credit[lane] -= sum(weights[k] for k in active)
        pool = groups[lane]
        # Avoid repeats within the block when there is another channel available.
        # Don't bury live streams or push a stale upload ahead of a fresh one.
        best, penalty = 0, None
        wanted = _personal_wants_it(d, out, italian)
        for i, v in enumerate(pool):
            if lane == "subscriptions" and (bool(v.get("live")), fresh(v)) != (
                bool(pool[0].get("live")),
                fresh(pool[0]),
            ):
                break
            cid = v.get("authorId") or v["id"]
            count = counts.get(cid, 0)
            mismatch = wanted is not None and _personal_italian(v.get("recReason", {}).get("lang")) != wanted
            cost = (count >= HOME_MIX_REPEAT, cid == previous, count, mismatch)
            if penalty is None or cost < penalty:
                best, penalty = i, cost
            if count == 0 and cid != previous and not mismatch:
                break
        v = pool.pop(best)
        italian += int(_personal_italian(v.get("recReason", {}).get("lang")))
        previous = v.get("authorId") or v["id"]
        counts[previous] = counts.get(previous, 0) + 1
        out.append(dict(v, why=v.get("src"), mixSource=lane))
    out.extend(dict(v, why=v.get("src"), mixSource="subscriptions") for v in subs if fresh(v))
    return out
