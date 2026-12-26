"""Audit: sparse-index refetch cross-check of sampled rows.
Script-assisted, non-blind, disclosed. Checks root version exists in
index, rust_version matches dump, and CLI leaf agrees with dump leaf.
Usage: audit.py pilot20|pooled80|excluded32
"""
import json, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cli import audit_crate, fetch_index

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")

def load(stage):
    p = os.path.join(DATA, f"{stage}_rows.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []

def audit_one(r):
    rec = {"name": r["name"], "version": r["version"],
           "dump_rust_version": r["rust_version"], "dump_leaf": r["leaf"]}
    try:
        vers = fetch_index(r["name"])
        match = next((v for v in vers if v["num"] == r["version"]), None)
        rec["index_found"] = match is not None
        rec["index_msrv"] = ".".join(map(str, match["msrv"])) if match and match["msrv"] else None
        dump_msrv = r["rust_version"]
        if dump_msrv and len(dump_msrv.split(".")) == 2:
            dump_msrv += ".0"
        rec["msrv_agree"] = (rec["index_msrv"] == dump_msrv)
        cli = audit_crate(r["name"], r["version"])
        rec["cli_leaf"] = cli.get("leaf")
        rec["leaf_agree"] = (r["leaf"] is None or cli.get("leaf") == r["leaf"])
        rec["agree"] = bool(rec["index_found"] and rec["msrv_agree"] and rec["leaf_agree"])
        rec["note"] = (f"index refetch {r['name']}@{r['version']}: "
                       f"msrv index={rec['index_msrv']} dump={dump_msrv}; "
                       f"cli leaf={rec['cli_leaf']} dump leaf={r['leaf']}")
    except Exception as e:
        rec["agree"] = False
        rec["note"] = f"refetch error: {e}"
    return rec

def main():
    kind = sys.argv[1]
    pilot, main_rows = load("pilot"), load("main")
    rng = random.Random(11920261226)
    if kind == "pilot20":
        pool = pilot[:]; rng.shuffle(pool); sample = pool[:20]
    elif kind == "pooled80":
        pool = pilot + main_rows; rng.shuffle(pool); sample = pool[:80]
    elif kind == "excluded32":
        frame = json.load(open(os.path.join(DATA, "frame.json")))
        sampled = {r["name"] for r in pilot + main_rows}
        pool = [r for r in frame if r["name"] not in sampled]
        rng.shuffle(pool)
        sample = [{**r, "leaf": None} for r in pool[:32]]
    else:
        raise SystemExit(kind)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as ex:
        out = list(ex.map(audit_one, sample))
    os.makedirs(os.path.join(ROOT, "manual_audit"), exist_ok=True)
    with open(os.path.join(ROOT, "manual_audit", f"audit_{kind}.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(kind, sum(1 for r in out if r["agree"]), "/", len(out))

if __name__ == "__main__":
    main()
