"""P119 analyze: stratified HT estimates, gates, summary.json single source."""
import json, os, math
from collections import Counter, defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")

def load(stage):
    p = os.path.join(DATA, f"{stage}_rows.jsonl")
    if not os.path.exists(p): return []
    return [json.loads(l) for l in open(p)]

def ht(rows, strata_sizes, pred, subset=None):
    """Stratified ratio HT estimate of pred among rows (all eligible).
    Taylor linearization with FPC per stratum. subset: optional filter
    applied to numerator and denominator (domain ratio)."""
    N = sum(strata_sizes.values())
    num = den = 0.0
    per = {}
    for s, Nh in strata_sizes.items():
        rs = [r for r in rows if r["stratum"] == s]
        if subset: rs_d = [r for r in rs if subset(r)]
        else: rs_d = rs
        nh = len(rs)
        if nh == 0: continue
        w = Nh / nh
        y = sum(w for r in rs_d if pred(r))
        d = sum(w for r in rs_d)
        per[s] = (rs, rs_d, w, Nh, nh)
        num += y; den += d
    if den == 0: return {"rate": None}
    R = num / den
    var = 0.0
    for s, (rs, rs_d, w, Nh, nh) in per.items():
        if nh < 2: continue
        # linearized residuals over full stratum sample
        e = []
        for r in rs:
            in_d = (subset is None or subset(r))
            e.append((1.0 if (in_d and pred(r)) else 0.0) - R * (1.0 if in_d else 0.0))
        mean_e = sum(e) / nh
        s2 = sum((x - mean_e) ** 2 for x in e) / (nh - 1)
        fpc = max(0.0, 1 - nh / Nh)
        var += (Nh ** 2) * fpc * s2 / nh
    se = math.sqrt(var) / den
    return {"rate": R, "se": se, "ci95": [R - 1.96 * se, R + 1.96 * se],
            "num_hat": num, "den_hat": den}

def dl_weighted(rows, pred, strata_sizes=None):
    """Full-frame download-weighted HT ratio: sum_h (N_h/n_h) sum_i dl_i y_i
    / sum_h (N_h/n_h) sum_i dl_i. Without strata, plain sample ratio."""
    if not strata_sizes:
        den = sum(r["dl90"] for r in rows)
        return sum(r["dl90"] for r in rows if pred(r)) / den if den else None
    num = den = 0.0
    for s, Nh in strata_sizes.items():
        rs = [r for r in rows if r["stratum"] == s]
        if not rs: continue
        w = Nh / len(rs)
        num += w * sum(r["dl90"] for r in rs if pred(r))
        den += w * sum(r["dl90"] for r in rs)
    return num / den if den else None

def dl_weighted_fixed_pilot(pilot, main_rows, strata_sizes, pred):
    """Pilot dl counts fixed; main expands remaining frame per stratum."""
    num = den = 0.0
    for s, Nh in strata_sizes.items():
        pr = [r for r in pilot if r["stratum"] == s]
        mr = [r for r in main_rows if r["stratum"] == s]
        num += sum(r["dl90"] for r in pr if pred(r)); den += sum(r["dl90"] for r in pr)
        rem = Nh - len(pr)
        if mr:
            w = rem / len(mr)
            num += w * sum(r["dl90"] for r in mr if pred(r))
            den += w * sum(r["dl90"] for r in mr)
    return num / den if den else None

def loo_min(rows, strata_sizes, pred):
    """Cluster-zeroing LOO: zero positives of each owner cluster in turn,
    retain all rows/denominator; report min HT rate."""
    owners = {r["owner"] for r in rows if pred(r)}
    best = None
    for o in owners:
        est = ht(rows, strata_sizes,
                 lambda r, o=o: pred(r) and r["owner"] != o)
        if best is None or est["rate"] < best[0]:
            best = (est["rate"], o)
    return best

def main():
    meta = json.load(open(os.path.join(DATA, "frame_meta.json")))
    strata = {int(k): v for k, v in meta["strata_sizes"].items()}
    pilot, main_rows = load("pilot"), load("main")
    A = lambda r: r["track_a"]
    A1 = lambda r: r["leaf"] == "A1"
    out = {"frame": meta, "pilot_n": len(pilot), "main_n": len(main_rows)}
    rem_strata_all = {s: strata[s] - sum(1 for r in pilot if r["stratum"] == s)
                      for s in strata}
    for label, rows in (("pilot", pilot), ("main", main_rows)):
        if not rows: continue
        # main is sampled from the remaining frame (pilot excluded):
        # its HT weights must expand to remaining strata, not full frame
        st = strata if label == "pilot" else rem_strata_all
        out[label] = {
            "leaf_counts": dict(Counter(r["leaf"] for r in rows)),
            "weights_frame": "full" if label == "pilot" else "remaining_after_pilot",
            "track_a_ht": ht(rows, st, A),
            "a1_ht": ht(rows, st, A1),
            "a2_ht": ht(rows, st, lambda r: r["leaf"] == "A2"),
            "dl_weighted_a": dl_weighted(rows, A, st),
            "recent_ht": ht(rows, st, A, subset=lambda r: r["recent"]),
            "recent_n": sum(1 for r in rows if r["recent"]),
            "owners_positive": len({r["owner"] for r in rows if A(r)}),
            "truncated": sum(1 for r in rows if r["truncated"]),
            "raw_a": sum(1 for r in rows if A(r)),
            "raw_a1": sum(1 for r in rows if A1(r)),
        }
    if pilot:
        p = out["pilot"]
        loo = loo_min(pilot, strata, A)
        # largest root-cause upstream removal
        up = Counter()
        for r in pilot:
            for e in r["evidence"]:
                up[e["dep"]] += 1
        top_up = up.most_common(1)[0] if up else (None, 0)
        def without_up(r):
            return A(r) and not any(e["dep"] == top_up[0] for e in r["evidence"])
        # note: crate may have other evidence; approximation disclosed
        up_rate = ht(pilot, strata, without_up)["rate"] if top_up[0] else None
        gates = {
            "frame_E>=2000": meta["eligible_frame"] >= 2000,
            "eligible>=360": len(pilot) >= 360,
            "track_a>=15": p["track_a_ht"]["rate"] >= 0.15,
            "ci_lower>=10": p["track_a_ht"]["ci95"][0] >= 0.10,
            "dl_weighted>=10": (p["dl_weighted_a"] or 0) >= 0.10,
            "a1>=3_or_12cases_10owners": p["a1_ht"]["rate"] >= 0.03 or
                (p["raw_a1"] >= 12 and len({r["owner"] for r in pilot if A1(r)}) >= 10),
            "owners>=40": p["owners_positive"] >= 40,
            "loo>=12": loo[0] >= 0.12,
            "remove_top_upstream>=10": (up_rate or 0) >= 0.10,
            "recent>=10": (p["recent_ht"]["rate"] or 0) >= 0.10,
        }
        out["pilot"]["loo_min"] = loo[0]
        out["pilot"]["top_upstream"] = {"name": top_up[0], "hits": top_up[1],
                                        "rate_without": up_rate}
        out["gates"] = gates
        out["pilot_pass"] = all(gates.values())
    if pilot and main_rows:
        # fixed-pilot full-frame: pilot counts fixed per stratum,
        # main expands remaining frame N_h - n_pilot_h
        def fixed_pilot(pred):
            num = den = 0.0; var = 0.0
            for s, Nh in strata.items():
                pr = [r for r in pilot if r["stratum"] == s]
                mr = [r for r in main_rows if r["stratum"] == s]
                rem = Nh - len(pr)
                num += sum(1 for r in pr if pred(r))
                den += len(pr)
                if mr:
                    w = rem / len(mr)
                    num += w * sum(1 for r in mr if pred(r))
                    den += rem
                    ph = sum(1 for r in mr if pred(r)) / len(mr)
                    fpc = max(0.0, 1 - len(mr) / rem) if rem else 0
                    var += (rem ** 2) * fpc * ph * (1 - ph) / max(1, len(mr) - 1)
            R = num / den
            se = math.sqrt(var) / den
            return {"rate": R, "se": se, "ci95": [R - 1.96*se, R + 1.96*se]}
        rem_strata = {s: strata[s] - sum(1 for r in pilot if r["stratum"] == s)
                      for s in strata}
        out["headline_fixed_pilot"] = fixed_pilot(A)
        out["headline_a1_fixed_pilot"] = fixed_pilot(A1)
        out["conditional_remaining"] = ht(main_rows, rem_strata, A)
        out["pooled_raw"] = {
            "n": len(pilot) + len(main_rows),
            "a": sum(1 for r in pilot + main_rows if A(r)),
            "a1": sum(1 for r in pilot + main_rows if A1(r))}
        out["dl_weighted_pooled"] = dl_weighted_fixed_pilot(pilot, main_rows, strata, A)
        def manski(pred, unknown_pred):
            # fixed-pilot: pilot fixed, main expands remaining; unknowns
            # (truncated / unparseable / no-candidate edges that could flip
            # the label) set 0 for lower, 1 for upper
            lo = hi = den = 0.0
            for s, Nh in strata.items():
                pr = [r for r in pilot if r["stratum"] == s]
                mr = [r for r in main_rows if r["stratum"] == s]
                rem = Nh - len(pr)
                lo += sum(1 for r in pr if pred(r))
                hi += sum(1 for r in pr if pred(r) or unknown_pred(r))
                den += len(pr)
                if mr:
                    w = rem / len(mr)
                    lo += w * sum(1 for r in mr if pred(r))
                    hi += w * sum(1 for r in mr if pred(r) or unknown_pred(r))
                    den += rem
            return [lo / den, hi / den]
        unk_a = lambda r: (not r["track_a"]) and (r["truncated"] or r.get("unknown_edges", 0) > 0)
        unk_a1 = lambda r: r["leaf"] != "A1" and (r["truncated"] or r.get("unknown_edges", 0) > 0)
        out["manski_track_a"] = manski(A, unk_a)
        out["manski_a1"] = manski(A1, unk_a1)
        out["unknown_counts"] = {
            "pilot_truncated": sum(1 for r in pilot if r["truncated"]),
            "main_truncated": sum(1 for r in main_rows if r["truncated"]),
            "pilot_unknown_edges_rows": sum(1 for r in pilot if r.get("unknown_edges", 0) > 0),
            "main_unknown_edges_rows": sum(1 for r in main_rows if r.get("unknown_edges", 0) > 0)}
        out["estimand"] = "declared-MSRV greedy-max metadata screen (local per-edge A1/A2; not global impossibility/rescuability, not a lower bound)"
        up = Counter()
        for r in pilot + main_rows:
            for e in r["evidence"]:
                up[e["dep"]] += 1
        out["top_upstreams"] = up.most_common(20)
        out["edition2024_share"] = {
            "pilot": sum(1 for r in pilot if r.get("edition") == "2024") / len(pilot),
            "main": sum(1 for r in main_rows if r.get("edition") == "2024") / len(main_rows)}
    with open(os.path.join(ROOT, "summary.json"), "w") as f:
        json.dump(out, f, indent=1, default=str)
    print(json.dumps(out, indent=1, default=str)[:4000])

if __name__ == "__main__":
    main()
