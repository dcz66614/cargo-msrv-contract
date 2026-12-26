"""P119 collect: crates.io db-dump -> sqlite (memory-light), frame/sample/classify.
Usage: collect.py frame|pilot|main
"""
import csv, glob, json, os, random, sqlite3, sys
from collections import Counter, defaultdict
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from core import parse_version, parse_msrv, ver_key, classify, activated_optional

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")
DB = os.path.join(DATA, "dump.sqlite")
csv.field_size_limit(10**9)

def csv_path(suffix):
    hits = glob.glob(os.path.join(DATA, "dump", "*", "data", suffix))
    if not hits: raise FileNotFoundError(suffix)
    return hits[0]

def build_db():
    if os.path.exists(DB):
        con = sqlite3.connect(DB)
        n = con.execute("select count(*) from versions").fetchone()[0]
        if n > 1000000:
            print("sqlite cache", n, flush=True); return con
        con.close(); os.remove(DB)
    con = sqlite3.connect(DB)
    con.executescript("""
    create table crates(id integer primary key, name text);
    create table versions(id integer primary key, crate_id int, num text,
      yanked int, rust_version text, edition text, created_at text, features text);
    create table deps(version_id int, crate_id int, req text, optional int,
      target text, kind int, explicit_name text);
    """)
    with open(csv_path("crates.csv"), newline="", encoding="utf-8") as f:
        rows = [(int(r["id"]), r["name"]) for r in csv.DictReader(f)]
    con.executemany("insert into crates values (?,?)", rows); con.commit()
    print("crates", len(rows), flush=True); del rows
    batch = []
    with open(csv_path("versions.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            batch.append((int(r["id"]), int(r["crate_id"]), r["num"],
                          1 if r["yanked"] in ("t", "true") else 0,
                          r["rust_version"] or None, r["edition"] or None,
                          r["created_at"], r["features"]))
            if len(batch) >= 50000:
                con.executemany("insert into versions values (?,?,?,?,?,?,?,?)", batch)
                batch = []
    con.executemany("insert into versions values (?,?,?,?,?,?,?,?)", batch)
    con.commit(); print("versions done", flush=True); del batch
    batch = []
    with open(csv_path("dependencies.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            batch.append((int(r["version_id"]), int(r["crate_id"]), r["req"],
                          1 if r["optional"] in ("t", "true") else 0,
                          (r["target"] or "").strip(), int(r["kind"] or 0),
                          (r["explicit_name"] or "").strip() or None))
            if len(batch) >= 50000:
                con.executemany("insert into deps values (?,?,?,?,?,?,?)", batch)
                batch = []
    con.executemany("insert into deps values (?,?,?,?,?,?,?)", batch)
    con.commit(); print("deps done", flush=True)
    con.executescript("""
    create index idx_v_crate on versions(crate_id);
    create index idx_d_version on deps(version_id);
    """)
    con.commit()
    return con

def dl90_map(con):
    snap = con.execute("select max(created_at) from versions").fetchone()[0][:10]
    cutoff = (date.fromisoformat(snap) - timedelta(days=90)).isoformat()
    vid2cid = dict(con.execute("select id, crate_id from versions"))
    dl = defaultdict(int)
    with open(csv_path("version_downloads.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"][:10] >= cutoff:
                cid = vid2cid.get(int(r["version_id"]))
                if cid: dl[cid] += int(r["downloads"])
    print("dl90", len(dl), "snap", snap, "cutoff", cutoff, flush=True)
    return dl, snap

def owners_map(con):
    owners = {}
    with open(csv_path("crate_owners.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            owners.setdefault(int(r["crate_id"]),
                              f"{r['owner_kind']}:{r['owner_id']}")
    return owners

def versions_of(con, cid):
    out = []
    for vid, num, yanked, rv in con.execute(
            "select id,num,yanked,rust_version from versions where crate_id=?", (cid,)):
        v = parse_version(num)
        if v is None: continue
        out.append({"id": vid, "num": num, "v": v, "yanked": bool(yanked),
                    "msrv": parse_msrv(rv)})
    return out

def latest_stable(con, cid):
    best = None
    for vid, num, yanked, rv, ed, created, feats in con.execute(
            "select id,num,yanked,rust_version,edition,created_at,features "
            "from versions where crate_id=?", (cid,)):
        if yanked: continue
        v = parse_version(num)
        if v is None or v[3] is not None: continue
        if best is None or ver_key(v) > ver_key(best["v"]):
            best = {"id": vid, "num": num, "v": v, "rust_version": rv,
                    "msrv": parse_msrv(rv), "edition": ed,
                    "created_at": created, "features": feats}
    return best

def mandatory_deps(con, vid, features_json, crates):
    try: feats = json.loads(features_json or "{}")
    except Exception: feats = {}
    rows = list(con.execute(
        "select crate_id,req,optional,target,kind,explicit_name "
        "from deps where version_id=?", (vid,)))
    # dependency name in Cargo.toml = explicit_name if renamed else package
    opt_names = {(explicit or crates.get(cid, ""))
                 for cid, req, optional, target, kind, explicit in rows
                 if optional and kind in (0, 1) and not target}
    activated = activated_optional(feats, opt_names)
    out = []
    for cid, req, optional, target, kind, explicit in rows:
        if kind not in (0, 1) or target: continue
        if optional and (explicit or crates.get(cid, "")) not in activated:
            continue
        out.append({"crate_id": cid, "name": crates.get(cid, str(cid)), "req": req})
    return out

def build_frame(con):
    crates = dict(con.execute("select id,name from crates"))
    dl, snap = dl90_map(con)
    owners = owners_map(con)
    ranked = sorted(crates, key=lambda c: (-dl.get(c, 0), crates[c]))
    buckets = Counter(); frame = []; top = 0
    for cid in ranked:
        if top >= 15000: break
        lat = latest_stable(con, cid)
        if lat is None:
            buckets["prerelease_only_or_all_yanked"] += 1; continue
        top += 1
        if lat["msrv"] is None:
            buckets["no_rust_version_declared"] += 1; continue
        if not mandatory_deps(con, lat["id"], lat["features"], crates):
            buckets["zero_unconditional_mandatory_deps"] += 1; continue
        buckets["eligible"] += 1
        frame.append({"crate_id": cid, "name": crates[cid],
                      "dl90": dl.get(cid, 0), "version": lat["num"],
                      "version_id": lat["id"],
                      "rust_version": lat["rust_version"],
                      "edition": lat["edition"],
                      "created_at": lat["created_at"],
                      "owner": owners.get(cid, f"name:{crates[cid]}")})
    for i, r in enumerate(frame):
        r["rank"] = i + 1
        r["stratum"] = 1 if i < 200 else 2 if i < 1000 else 3 if i < 3000 else 4
    meta = {"snapshot_date": snap, "top15k": top,
            "eligible_frame": len(frame), "buckets": dict(buckets),
            "strata_sizes": {str(s): sum(1 for r in frame if r["stratum"] == s)
                             for s in (1, 2, 3, 4)},
            "dump_sha256": "dbb5533b74804762ac88eaae83cdb0ff0ca2ce40106627bebc07142229026b58",
            "dump_bytes": 2807488639}
    json.dump(frame, open(os.path.join(DATA, "frame.json"), "w"))
    json.dump(meta, open(os.path.join(DATA, "frame_meta.json"), "w"), indent=1)
    print(json.dumps(meta, indent=1), flush=True)

def classify_sample(con, stage, seed, alloc, exclude):
    crates = dict(con.execute("select id,name from crates"))
    frame = json.load(open(os.path.join(DATA, "frame.json")))
    rng = random.Random(seed); sample = []
    for s in (1, 2, 3, 4):
        pool = [r for r in frame if r["stratum"] == s and r["name"] not in exclude]
        rng.shuffle(pool); sample.extend(pool[:alloc[s]])
    vcache, dcache = {}, {}
    class DV(dict):
        def get(self, cid, default=None):
            if cid not in vcache: vcache[cid] = versions_of(con, cid)
            return vcache[cid]
    class DD(dict):
        def get(self, vid, default=None):
            if vid not in dcache:
                row = con.execute("select features from versions where id=?",
                                  (vid,)).fetchone()
                dcache[vid] = mandatory_deps(con, vid, row[0] if row else "{}", crates)
            return dcache[vid]
    rows = []
    for i, r in enumerate(sample):
        lat = latest_stable(con, r["crate_id"])
        assert lat["id"] == r["version_id"]
        res = classify(lat["msrv"],
                       mandatory_deps(con, lat["id"], lat["features"], crates),
                       DV(), DD())
        rows.append({**r, "leaf": res["leaf"], "track_a": res["track_a"],
                     "evidence": res["evidence"], "impossible": res["impossible"],
                     "nodes": res["nodes"], "truncated": res["truncated"], "unknown_edges": res.get("unknown_edges", 0),
                     "max_depth_hit": res["max_depth_hit"],
                     "recent": r["created_at"][:10] >= "2025-01-01"})
        if i % 100 == 0: print(stage, i, flush=True)
    with open(os.path.join(DATA, f"{stage}_rows.jsonl"), "w") as f:
        for row in rows: f.write(json.dumps(row) + "\n")
    print(stage, len(rows), Counter(r["leaf"] for r in rows), flush=True)

if __name__ == "__main__":
    con = build_db()
    cmd = sys.argv[1]
    if cmd == "frame": build_frame(con)
    elif cmd == "pilot":
        classify_sample(con, "pilot", 119202601, {1:100,2:100,3:100,4:100}, set())
    elif cmd == "main":
        pilot = [json.loads(l) for l in open(os.path.join(DATA, "pilot_rows.jsonl"))]
        classify_sample(con, "main", 119202699, {1:100,2:300,3:300,4:300},
                        {r["name"] for r in pilot})
