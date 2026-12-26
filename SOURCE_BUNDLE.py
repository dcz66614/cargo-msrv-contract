"""P119 CargoMsrvContract core: Cargo SemVer req matching + MSRV resolver screen.

Single core shared by collect/analyze/cli/tests.
Estimand: declared-MSRV greedy-max metadata screen. Track A: under
greedy per-edge maximum-version selection (not Cargo's global resolver,
not resolver-3), the mandatory dependency tree contains a version whose
declared rust_version exceeds the root's declared MSRV.
A1 (local no-candidate edge): some traversed mandatory edge has no
candidate satisfying the req with declared rust_version <= root MSRV
(undeclared counts as satisfying). This is a LOCAL per-edge property of
the greedy traversal: another version choice upstream could avoid the
edge entirely (e.g. idna), so A1 is NOT global impossibility.
A2 = Track A minus A1: every exceeding edge locally has a satisfying
candidate; NOT a guarantee a globally consistent selection exists
(feature unification / shared deps can block it), so A2 is NOT
resolver-3-rescuable. Cap truncation and undeclared MSRVs mean the
screen is neither a lower nor an upper bound on true breakage.
"""
import re

VER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?$")

def parse_version(s):
    if s is None: return None
    s = str(s).strip()
    m = VER_RE.match(s)
    if not m: return None
    pre = m.group(4)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)),
            tuple(pre.split(".")) if pre else None)

def ver_key(v):
    # release > prerelease; numeric prerelease ids < alphanumeric
    if v[3] is None:
        pre_key = (1,)
    else:
        parts = []
        for p in v[3]:
            parts.append((0, int(p), "") if p.isdigit() else (1, 0, p))
        pre_key = (0, tuple(parts))
    return (v[0], v[1], v[2], pre_key)

def parse_msrv(s):
    if not s: return None
    s = str(s).strip()
    m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?$", s)
    if not m: return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))

def _cmp_clause(v, op, base):
    """base: (major, minor|None, patch|None, pre|None)"""
    maj, mnr, pat, pre = base
    if op == "*":
        return True
    if op == "wild":
        if mnr is None: return v[0] == maj
        return v[0] == maj and v[1] == mnr
    b = (maj, mnr or 0, pat or 0, pre)
    vk, bk = ver_key(v), ver_key(b)
    if op == "=":
        if pat is None:
            if mnr is None: return v[0] == maj
            return v[0] == maj and v[1] == mnr
        return vk == bk
    if op == ">": return vk > bk
    if op == ">=": return vk >= bk
    if op == "<": return vk < bk
    if op == "<=":
        if pat is None:
            if mnr is None: return v[0] <= maj
            return (v[0], v[1]) <= (maj, mnr)
        return vk <= bk
    if op == "~":
        if vk < bk: return False
        if mnr is None: return v[0] == maj
        return v[0] == maj and v[1] == mnr
    if op == "^":
        if vk < bk: return False
        if maj > 0: return v[0] == maj
        if mnr is None: return v[0] == 0
        if mnr > 0: return v[0] == 0 and v[1] == mnr
        if pat is None: return v[0] == 0 and v[1] == 0
        return v[0] == 0 and v[1] == 0 and v[2] == pat
    return False

def parse_req(req):
    """Return list of (op, base) or None if unparseable. Empty/* = any."""
    if req is None: return None
    req = str(req).strip()
    if req in ("", "*"):
        return [("*", (0, None, None, None))]
    clauses = []
    for part in req.split(","):
        part = part.strip()
        if not part: continue
        if part == "*":
            clauses.append(("*", (0, None, None, None))); continue
        m = re.match(r"^(>=|<=|>|<|=|~|\^)?\s*(\d+)(?:\.(\d+|x|X|\*))?(?:\.(\d+|x|X|\*))?(?:-([0-9A-Za-z.-]+))?(?:\+.*)?$", part)
        if not m: return None
        op, maj, mnr, pat, pre = m.groups()
        wild = mnr in ("x", "X", "*") or pat in ("x", "X", "*")
        mnr_i = None if mnr is None or mnr in ("x", "X", "*") else int(mnr)
        pat_i = None if pat is None or pat in ("x", "X", "*") else int(pat)
        if wild and op in (None, "="):
            clauses.append(("wild", (int(maj), mnr_i, pat_i, None)))
        else:
            clauses.append((op or "^", (int(maj), mnr_i, pat_i,
                                         tuple(pre.split(".")) if pre else None)))
    return clauses or None

def req_has_prerelease(clauses):
    return any(c[1][3] for c in clauses)

def req_matches(clauses, v):
    return all(_cmp_clause(v, op, base) for op, base in clauses)

def candidates(versions, clauses):
    """versions: list of dicts with parsed 'v', 'yanked', 'msrv'.
    Exclude yanked; exclude prerelease unless req mentions prerelease
    with same [major,minor,patch] (Cargo rule, simplified to any-pre)."""
    allow_pre = req_has_prerelease(clauses)
    out = []
    for ver in versions:
        if ver["yanked"]: continue
        if ver["v"][3] is not None and not allow_pre: continue
        if req_matches(clauses, ver["v"]):
            out.append(ver)
    out.sort(key=lambda x: ver_key(x["v"]))
    return out

def activated_optional(features, optional_names, initial=("default",)):
    """Cargo default-feature closure -> activated optional dependency names.
    Semantics (Cargo Book, features): plain entry naming a local feature
    expands that feature (feature namespace wins over a same-named optional
    dependency; the dependency then needs dep:NAME); plain entry naming no
    local feature but an optional dependency activates it (implicit
    feature); dep:NAME activates NAME; NAME/feat is STRONG and activates
    NAME (feat is the dependency's feature, never a local feature);
    NAME?/feat is WEAK and never activates NAME."""
    feats = features or {}
    optional = set(optional_names or ())
    enabled, activated, stack = set(), set(), list(initial)
    while stack:
        f = stack.pop()
        if f in enabled:
            continue
        enabled.add(f)
        for e in feats.get(f, []):
            if e.startswith("dep:"):
                activated.add(e[4:])
            elif "/" in e:
                base = e.split("/", 1)[0]
                if not base.endswith("?"):
                    activated.add(base)  # strong dep/feat
                # weak dep?/feat: no activation
            elif e in feats:
                if e not in enabled:
                    stack.append(e)
            elif e in optional:
                activated.add(e)
    return activated

def classify(root_msrv, root_deps, dep_versions, dep_deps, max_nodes=300):
    """root_deps: list of dep dicts {crate_id, name, req}
    dep_versions: crate_id -> [version dicts {v, yanked, msrv, id}]
    dep_deps: version_id -> [dep dicts] mandatory only.
    Returns dict with leaf, evidence, truncated, nodes."""
    evidence = []
    impossible = []
    visited_versions = set()
    queue = [(d, 1) for d in root_deps]
    nodes = 0
    truncated = False
    seen_edges = set()
    unknown = 0
    while queue:
        dep, depth = queue.pop(0)
        key = (dep["crate_id"], dep["req"])
        if key in seen_edges: continue
        seen_edges.add(key)
        clauses = parse_req(dep["req"])
        if clauses is None:
            evidence.append({"dep": dep["name"], "req": dep["req"],
                             "kind": "unparseable_req", "depth": depth}); unknown += 1
            continue
        cands = candidates(dep_versions.get(dep["crate_id"], []), clauses)
        if not cands:
            evidence.append({"dep": dep["name"], "req": dep["req"],
                             "kind": "no_candidates", "depth": depth}); unknown += 1
            continue
        chosen = cands[-1]  # greedy per-edge max
        satisfying = [c for c in cands
                      if c["msrv"] is None or c["msrv"] <= root_msrv]
        if chosen["msrv"] is not None and chosen["msrv"] > root_msrv:
            ev = {"dep": dep["name"], "req": dep["req"], "depth": depth,
                  "chosen": chosen["num"], "chosen_msrv": ".".join(map(str, chosen["msrv"])),
                  "kind": "msrv_exceeds"}
            evidence.append(ev)
            if not satisfying:
                impossible.append(ev)
        if chosen["id"] not in visited_versions:
            visited_versions.add(chosen["id"])
            nodes += 1
            if nodes > max_nodes:
                truncated = True
                break
            for sub in dep_deps.get(chosen["id"], []):
                queue.append((sub, depth + 1))
    hits = [e for e in evidence if e["kind"] == "msrv_exceeds"]
    if impossible:
        leaf = "A1"
    elif hits:
        leaf = "A2"
    else:
        leaf = "negative"
    return {"leaf": leaf, "track_a": leaf in ("A1", "A2"),
            "evidence": hits[:10], "impossible": impossible[:10],
            "nodes": nodes, "truncated": truncated, "unknown_edges": unknown,
            "max_depth_hit": max([e["depth"] for e in hits], default=0)}
"""cargo-msrv-contract CLI: screen a crate / Cargo.toml against crates.io
sparse index metadata. Exit 0 = no Track A, 1 = Track A, 2 = error.
Static only; no Rust execution."""
import json, os, sys, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(__file__))
from core import parse_version, parse_msrv, ver_key, classify, activated_optional

def index_path(name):
    n = name.lower()
    if len(n) == 1: return f"1/{n}"
    if len(n) == 2: return f"2/{n}"
    if len(n) == 3: return f"3/{n[0]}/{n}"
    return f"{n[:2]}/{n[2:4]}/{n}"

_cache = {}
def fetch_index(name):
    if name in _cache: return _cache[name]
    url = f"https://index.crates.io/{index_path(name)}"
    req = urllib.request.Request(url, headers={"User-Agent": "cargo-msrv-contract/0.1 (research)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        lines = r.read().decode().splitlines()
    vers = []
    for line in lines:
        d = json.loads(line)
        v = parse_version(d["vers"])
        if v is None: continue
        vers.append({"id": hash((name, d["vers"])) & 0x7fffffff,
                     "num": d["vers"], "v": v, "yanked": bool(d.get("yanked")),
                     "msrv": parse_msrv(d.get("rust_version")),
                     "deps": d.get("deps", []),
                     "features": {**d.get("features", {}), **d.get("features2", {})}})
    _cache[name] = vers
    return vers

def mandatory_from_index(ver):
    feats = ver.get("features", {})
    deps = [d for d in ver["deps"]
            if d.get("kind") in ("normal", "build", None) and not d.get("target")]
    opt_names = {d.get("name") for d in deps if d.get("optional")}
    activated = activated_optional(feats, opt_names)
    out = []
    for d in deps:
        if d.get("optional") and d.get("name") not in activated:
            continue
        out.append({"crate_id": d.get("package") or d.get("name"),
                    "name": d.get("package") or d.get("name"), "req": d["req"]})
    return out

def audit_manifest(path):
    """Screen the LOCAL manifest itself: package.rust-version + its own
    declared dependencies (normal/build, no target), default-feature
    closure over [features]; dependency versions/MSRVs from sparse index.
    Workspace-inherited rust-version/deps are an error (exit 2), never
    silently substituted with the published crate."""
    import tomllib
    with open(path, "rb") as f:
        doc = tomllib.load(f)
    pkg = doc.get("package", {})
    rv = pkg.get("rust-version")
    if isinstance(rv, dict) or rv is None:
        raise ValueError("manifest has no literal package.rust-version")
    root_msrv = parse_msrv(rv)
    if root_msrv is None:
        raise ValueError(f"unparseable rust-version {rv!r}")
    feats = doc.get("features", {})
    raw = []
    for section, kind in (("dependencies", "normal"), ("build-dependencies", "build")):
        for name, spec in doc.get(section, {}).items():
            if isinstance(spec, str):
                spec = {"version": spec}
            if not isinstance(spec, dict) or spec.get("workspace"):
                raise ValueError(f"dependency {name}: workspace/path-only spec unsupported")
            if "version" not in spec:
                continue  # path/git-only: no registry metadata to screen
            raw.append({"name": name, "package": spec.get("package", name),
                        "req": spec["version"],
                        "optional": bool(spec.get("optional"))})
    # target-specific deps excluded, matching the study screen
    activated = activated_optional(feats, {d["name"] for d in raw if d["optional"]})
    root_deps = [{"crate_id": d["package"], "name": d["package"], "req": d["req"]}
                 for d in raw if not d["optional"] or d["name"] in activated]
    by_name, deps_by_vid = {}, {}
    def ensure(nm):
        if nm not in by_name:
            try: vs = fetch_index(nm)
            except Exception: vs = []
            by_name[nm] = vs
            for v in vs:
                deps_by_vid[v["id"]] = mandatory_from_index(v)
    class DV(dict):
        def get(self, cid, default=None):
            ensure(cid); return by_name[cid]
    class DD(dict):
        def get(self, vid, default=None):
            return deps_by_vid.get(vid, [])
    res = classify(root_msrv, root_deps, DV(), DD())
    return {"crate": pkg.get("name"), "version": pkg.get("version"),
            "rust_version": rv, "manifest": path, **res}

def audit_crate(name, version=None):
    vers = fetch_index(name)
    stable = [v for v in vers if not v["yanked"] and v["v"][3] is None]
    if version:
        root = next((v for v in vers if v["num"] == version), None)
    else:
        root = max(stable, key=lambda x: ver_key(x["v"])) if stable else None
    if root is None: raise ValueError("no such version")
    if root["msrv"] is None:
        return {"crate": name, "version": root["num"], "leaf": "no_msrv_declared"}
    # register versions/deps by name for core
    by_name = {}
    deps_by_vid = {}
    def ensure(nm):
        if nm not in by_name:
            try:
                vs = fetch_index(nm)
            except Exception:
                vs = []
            by_name[nm] = vs
            for v in vs:
                deps_by_vid[v["id"]] = mandatory_from_index(v)
    ensure(name)
    class DV(dict):
        def get(self, cid, default=None):
            ensure(cid); return by_name[cid]
    class DD(dict):
        def get(self, vid, default=None):
            return deps_by_vid.get(vid, [])
    res = classify(root["msrv"], mandatory_from_index(root), DV(), DD())
    return {"crate": name, "version": root["num"],
            "rust_version": ".".join(map(str, root["msrv"])), **res}

def main(argv):
    if len(argv) < 3 or argv[1] not in ("crate", "manifest"):
        print("usage: cargo-msrv-contract crate <name>[@version] | manifest <Cargo.toml>")
        return 2
    try:
        if argv[1] == "crate":
            spec = argv[2]
            name, _, ver = spec.partition("@")
            out = audit_crate(name, ver or None)
        else:
            out = audit_manifest(argv[2])
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(out, indent=1, default=str))
    return 1 if out.get("leaf") in ("A1", "A2") else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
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
"""Generate README/BRIEF/RESULTS/RECORDS/AUDIT/FRAME docs + paper.tex from summary.json."""
import json, os
ROOT = os.path.join(os.path.dirname(__file__), "..")
s = json.load(open(os.path.join(ROOT, "summary.json")))
def pct(x, d=1): return f"{100*x:.{d}f}\\%"
def pctt(x, d=1): return f"{100*x:.{d}f}%"
h = s["headline_fixed_pilot"]; a1 = s["headline_a1_fixed_pilot"]
cond = s["conditional_remaining"]; p = s["pilot"]; m = s["main"]
fr = s["frame"]
def audit_counts(kind):
    pth = os.path.join(ROOT, "manual_audit", f"audit_{kind}.json")
    if not os.path.exists(pth): return "pending"
    a = json.load(open(pth))
    return f"{sum(1 for r in a if r['agree'])}/{len(a)}"
aud = {k: audit_counts(k) for k in ("pilot20", "pooled80", "excluded32")}
s["audits"] = aud
json.dump(s, open(os.path.join(ROOT, "summary.json"), "w"), indent=1)

finding = (f"Among eligible MSRV-declaring crates in the top-15,000 "
           f"crates.io frame by trailing-90-day downloads, an estimated "
           f"{pctt(h['rate'])} (95% CI {pctt(h['ci95'][0])} to {pctt(h['ci95'][1])}) "
           f"screen positive under a declared-MSRV greedy-max metadata "
           f"screen: greedy per-edge maximum-version selection reaches a "
           f"mandatory version declaring rust-version above the root MSRV; "
           f"{pctt(a1['rate'])} have a local no-candidate edge (A1). A1/A2 "
           f"are local per-edge labels, not global impossibility or "
           f"resolver-3 rescuability.")

readme = f"""# CargoMsrvContract (P119)

{finding}

Static declared-metadata screen over the official crates.io db-dump
(snapshot {fr['snapshot_date']}, SHA-256 {fr['dump_sha256'][:16]}...).
Eligible frame: {fr['eligible_frame']} crates (latest stable version
declares rust-version and has >=1 unconditional mandatory dependency)
out of top-15,000 by trailing-90-day downloads. Pilot n=400 stratified,
main n=1,000 disjoint. Headline is the fixed-pilot full-frame HT
estimate. Undeclared upstream rust-version counts as satisfying, so
the screen is neither a lower nor an upper bound on compile failure.

CLI: `python3 src/cli.py crate <name>[@version]` or `manifest <Cargo.toml>`
(manifest mode screens the local manifest itself: literal
package.rust-version + declared dependencies; exit 0/1/2).
Paper: paper/paper.pdf. Verify: scripts/verify.py.
"""
open(os.path.join(ROOT, "README.md"), "w").write(readme)

brief = f"""# P119 CargoMsrvContract — Brief

{finding}

- Frame: crates.io db-dump {fr['snapshot_date']}, top-15,000 by 90d
  downloads; eligible {fr['eligible_frame']} (strata
  {fr['strata_sizes']}); buckets {fr['buckets']}.
- Pilot n=400: Track A HT {pctt(p['track_a_ht']['rate'])} CI
  [{pctt(p['track_a_ht']['ci95'][0])}, {pctt(p['track_a_ht']['ci95'][1])}],
  A1 {pctt(p['a1_ht']['rate'])}, download-weighted
  {pctt(p['dl_weighted_a'])}, owners {p['owners_positive']}, LOO min
  {pctt(p['loo_min'])}, top upstream {p['top_upstream']['name']}
  (rate without {pctt(p['top_upstream']['rate_without'])}), recent
  {pctt(p['recent_ht']['rate'])}. Gates all pass: {s['gates']}.
- Main n=1,000 (remaining-frame weights): raw A {m['raw_a']} (A1 {m['raw_a1']}), HT
  {pctt(m['track_a_ht']['rate'])}, download-weighted
  {pctt(m['dl_weighted_a'])}, recent {pctt(m['recent_ht']['rate'])},
  truncated trees {m['truncated']}.
- Headline fixed-pilot {pctt(h['rate'])} CI
  [{pctt(h['ci95'][0])}, {pctt(h['ci95'][1])}]; A1 {pctt(a1['rate'])};
  conditional remaining-frame {pctt(cond['rate'])}; pooled raw
  {s['pooled_raw']['a']}/{s['pooled_raw']['n']}, download-weighted
  pooled {pctt(s['dl_weighted_pooled'])}.
- Top evidence-edge upstreams: {s['top_upstreams'][:8]}.
- Audits (script-assisted sparse-index refetch, non-blind):
  pilot20 {aud['pilot20']}, pooled80 {aud['pooled80']},
  excluded32 {aud['excluded32']}.
- Boundary: declared-MSRV greedy-max metadata screen (local per-edge
  A1/A2); not global impossibility/rescuability, not resolver-3, not a
  lower/upper bound, not a compile-failure rate. Undeclared upstream
  MSRV counts as satisfying; 300-node cap truncates some trees (misses
  possible); feature closure follows Cargo semantics (strong dep/feat
  activates, weak dep?/feat does not, feature namespace wins over a
  same-named optional dependency, renamed deps match by Cargo.toml
  name; r3 fix, frame rebuilt + samples recollected). Target/dev
  deps excluded; default-feature closure only.
- Manski bounds over unknowns (truncated/unparseable/no-candidate):
  Track A [{pctt(s['manski_track_a'][0])}, {pctt(s['manski_track_a'][1])}],
  A1 [{pctt(s['manski_a1'][0])}, {pctt(s['manski_a1'][1])}];
  unknowns {s['unknown_counts']}.
- Reviews: dot GPT-6.2 Astra REVISE addressed in r2 (estimand renamed,
  global/resolver-3/lower-bound claims withdrawn); Gemini REVISE
  addressed in r3 (feature-closure semantics, remaining-frame main
  weights, Manski bounds, CLI manifest screens local manifest,
  NOVELTY residual claim withdrawn, audits/zip rebuilt); Gemini r3
  REVISE addressed in r4 (Discussion "one in six" corrected to "one
  in eight" for A1 12.8%, duplicated abstract disclaimer removed,
  RECORDS_DIGEST calibration 25/25 pre-pilot vs 31/31 r3 clarified,
  paper source supplied as paper.tex.txt, byte-identical to
  paper/paper.tex, because the reviewer could not open .tex).
- Status: build PASS r4, awaiting Gemini re-review. Not pushed.
"""
open(os.path.join(ROOT, "BRIEF.md"), "w").write(brief)
open(os.path.join(ROOT, "RESULTS_SUMMARY.md"), "w").write(
    "# Results Summary\n\n" + brief.split("\n", 2)[2])
open(os.path.join(ROOT, "RECORDS_DIGEST.md"), "w").write(f"""# Records Digest

- Dump: db-dump.tar.gz {fr['dump_bytes']} B SHA-256 {fr['dump_sha256']},
  snapshot {fr['snapshot_date']}; crates 424,800; versions 4,233,272;
  dependencies 49,691,615 (sqlite import counts).
- Frame buckets over top-15,000: {fr['buckets']} (+85 prerelease-only/
  all-yanked skipped before cut). Eligible {fr['eligible_frame']},
  strata {fr['strata_sizes']}.
- Pilot seed 119202601 alloc 100/stratum; main seed 119202699 alloc
  100/300/300/300 disjoint. Pilot leaves {p['leaf_counts']}; main
  leaves {m['leaf_counts']}. Pooled raw {s['pooled_raw']}.
- Edition 2024 share pilot {pctt(s['edition2024_share']['pilot'])},
  main {pctt(s['edition2024_share']['main'])} (descriptive only; no
  resolver-3 claim is made for A1/A2).
- Truncated trees (300-node cap): pilot {p['truncated']}, main
  {m['truncated']}; classification on seen nodes, disclosed.
- Calibration 25/25 synthetic cases pre-pilot; r3 feature-closure
  extension (strong/weak dep/feat, feature namespace, dep:NAME,
  implicit feature, renamed dep) brings the suite to 31/31
  (tests/test_core.py; verify.py calibration check requires 31/31).
""")
open(os.path.join(ROOT, "AUDIT_EVIDENCE.md"), "w").write(f"""# Audit Evidence

Script-assisted, non-blind sparse-index refetch (scripts/audit.py):
for each sampled crate, fetch index.crates.io entry, check root version
exists and rust_version matches dump, rerun CLI classifier (same core,
index data incl. features2 merge) and compare leaf.
pilot20 {aud['pilot20']}, pooled80 {aud['pooled80']},
excluded32 {aud['excluded32']} (excluded = eligible-frame crates not
sampled; leaf comparison vacuous, msrv/index check only).
Agreement validates dump-vs-index consistency and reproducibility,
not construct validity. Per-case notes in manual_audit/audit_*.json.
Initial pilot20 run was 18/20: CLI lacked features2 merge (openvino-sys
A2 vs dump A1) and crashed on a 404 dependency index entry
(smithy-transport-reqwest); both fixed in CLI, rerun recorded above.
""")
open(os.path.join(ROOT, "FRAME_PROBE.md"), "w").write(f"""# Frame Probe (Day0, 2026-12-26)
- static.crates.io/db-dump.tar.gz: 307 to cloudfront, last-modified
  2026-12-26 02:09 GMT, {fr['dump_bytes']} B, SHA-256 {fr['dump_sha256']}.
  Downloaded with resume after first 600s timeout; size exact.
- Extracted crates/versions/dependencies/version_downloads/crate_owners
  CSVs; sqlite3 CLI import (crates 424,800; versions 4,233,272;
  dependencies 49,691,615). In-memory python parse OOM-killed; sqlite
  route used. versions.csv has edition + rust_version columns.
- 90d downloads: version_downloads summed per crate, cutoff
  2026-09-27 (snapshot {fr['snapshot_date']} minus 90d); 424,763 crates
  with downloads in window.
- Eligible frame {fr['eligible_frame']} of top-15,000; buckets
  {fr['buckets']}.
""")

tex = r"""\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage{booktabs}
\usepackage{hyperref}
\title{CargoMsrvContract: Declared MSRV Conflicts in Popular Crates}
\author{P119}
\date{2026-12-26}
\begin{document}
\maketitle
\begin{abstract}
""" + finding.replace("%", r"\%") + r"""
The screen is static and metadata-only; undeclared upstream
\texttt{rust-version} counts as satisfying and a 300-node cap
truncates some trees, so
the estimate is neither a lower nor an upper bound on breakage,
and not a compile-failure rate.
\end{abstract}
\section{Introduction}
A crate author declares \texttt{package.rust-version} as the minimum
supported Rust version (MSRV). Development and publishing happen on a
recent toolchain, where everything is green. When an upstream
raises its declared \texttt{rust-version} in a SemVer-compatible
release, a downstream user at the promised MSRV may be rejected
before compilation, depending on the globally resolved set, feature
unification, and lockfiles \cite{cargo-resolver}. Per-project tools
such as cargo-msrv \cite{cargo-msrv} verify one project by building
with real toolchains. We do not solve global resolution. We measure
a cheaper declared-MSRV greedy-max metadata screen across the
popular crate ecosystem: how often greedy per-edge maximum-version
selection reaches a version declaring \texttt{rust-version} above
the root MSRV, split by a local per-edge label (A1/A2).
\section{Method}
We use the official crates.io database dump (snapshot """ + fr['snapshot_date'] + r""",
SHA-256 \texttt{""" + fr['dump_sha256'][:16] + r"""...}). Crates are ranked by
trailing-90-day downloads; the frame is the top 15{,}000 with a
non-yanked stable version. Eligible crates (""" + str(fr['eligible_frame']) + r""") declare a
parseable \texttt{rust-version} on their latest stable version and
have at least one unconditional mandatory dependency (normal or build
kind, no target restriction, non-optional or activated by the
default-feature closure). Of the top 15{,}000, """ + str(fr['buckets']['no_rust_version_declared']) + r""" declare no
\texttt{rust-version} and """ + str(fr['buckets']['zero_unconditional_mandatory_deps']) + r""" have no unconditional mandatory
dependency. Eligible crates are stratified by download rank
(200/800/2000/""" + str(fr['strata_sizes']['4']) + r"""); pilot $n=400$ (100 per stratum) and a
disjoint main $n=1000$ (100/300/300/300) are sampled with frozen seeds.
Classification expands the mandatory dependency tree following
greedy per-edge maximum-version choices (Cargo SemVer requirement
matching; yanked/prerelease excluded unless the requirement mentions
a prerelease; weak \texttt{dep?/feature} entries do not activate
dependencies; tree cap 300 version nodes). This is not Cargo's
global resolver: each edge independently takes its maximum candidate,
so shared dependencies and feature unification are not jointly
solved. Track A means some greedily chosen version declares
\texttt{rust-version} above the root MSRV. A1 means some traversed
edge locally has no candidate satisfying the requirement with
declared \texttt{rust-version} at or below the root MSRV, counting
undeclared as satisfying; a different upstream version choice could
avoid that edge entirely (the idna pattern), so A1 is not global
impossibility. A2 is Track A minus A1; a locally satisfying candidate
on each edge does not guarantee a globally consistent selection, so
A2 is not resolver-3 rescuability.
Estimates are stratified Horvitz--Thompson with Taylor-linearized
standard errors and finite-population correction; the headline treats
pilot counts as fixed and expands the main sample over the remaining
frame.
\section{Results}
Pilot Track A was """ + pct(p['track_a_ht']['rate']) + r""" (95\% CI """ + pct(p['track_a_ht']['ci95'][0]) + "--" + pct(p['track_a_ht']['ci95'][1]) + r"""),
with A1 """ + pct(p['a1_ht']['rate']) + r""", download-weighted """ + pct(p['dl_weighted_a']) + r""", """ + str(p['owners_positive']) + r""" positive owner
clusters, cluster-zeroing leave-one-out minimum """ + pct(p['loo_min']) + r""", and recent-subset
""" + pct(p['recent_ht']['rate']) + r"""; all frozen gates passed. In the main sample,
""" + str(m['raw_a']) + r""" of 1000 crates were Track A (A1 """ + str(m['raw_a1']) + r"""), HT """ + pct(m['track_a_ht']['rate']) + r""".
The fixed-pilot headline is """ + pct(h['rate']) + r""" (95\% CI """ + pct(h['ci95'][0]) + "--" + pct(h['ci95'][1]) + r"""), of which
local-no-candidate A1 is """ + pct(a1['rate']) + r""" (95\% CI """ + pct(a1['ci95'][0]) + "--" + pct(a1['ci95'][1]) + r"""). Manski bounds over unknowns (truncated trees and
unparseable/no-candidate edges) are [""" + pct(s['manski_track_a'][0]) + "--" + pct(s['manski_track_a'][1]) + r"""] for Track A and
[""" + pct(s['manski_a1'][0]) + "--" + pct(s['manski_a1'][1]) + r"""] for A1. The conditional
remaining-frame estimate is """ + pct(cond['rate']) + r"""; pooled raw is
""" + str(s['pooled_raw']['a']) + "/" + str(s['pooled_raw']['n']) + r""" and full-frame fixed-pilot download-weighted (HT ratio) exposure is
""" + pct(s['dl_weighted_pooled']) + r""". The most frequent evidence-edge upstreams are
\texttt{proc-macro2}, \texttt{quote}, \texttt{unicode-ident}, and
\texttt{syn}: the proc-macro stack's MSRV raises propagate widely.
Edition 2024 roots are """ + pct(s['edition2024_share']['main']) + r""" of the main sample
(descriptive only; no resolver-3 claim follows for A1/A2).
\begin{table}[htbp]\centering
\begin{tabular}{lccc}\toprule
 & Pilot & Main & Headline\\\midrule
Track A & """ + pct(p['track_a_ht']['rate']) + " & " + pct(m['track_a_ht']['rate']) + " & " + pct(h['rate']) + r"""\\
A1 local-no-candidate & """ + pct(p['a1_ht']['rate']) + " & " + pct(m['a1_ht']['rate']) + " & " + pct(a1['rate']) + r"""\\
Download-weighted A & """ + pct(p['dl_weighted_a']) + " & " + pct(m['dl_weighted_a']) + " & " + pct(s['dl_weighted_pooled']) + r""" (pooled)\\
\bottomrule\end{tabular}
\caption{Stratified HT rates; headline is fixed-pilot full-frame.}
\end{table}
\section{Discussion}
About one in four eligible popular crates screens positive: greedy
maximum-version traversal of its mandatory tree reaches declared
metadata above its promised MSRV, and about one in eight has a local
no-candidate edge. Neither number is a global-resolution result.
False positives arise when another upstream version avoids the
offending edge (idna pattern) or when feature activation differs
from the default closure; false negatives arise from undeclared
upstream \texttt{rust-version}, target/dev dependencies, non-default
features, and the 300-node cap. Hence the screen is neither a lower
nor an upper bound on true MSRV breakage, and a positive screen
does not prove a downstream build fails (lockfiles, global
resolution, and resolver-3 preference can all change outcomes).
Its use is triage: flagging promises worth a real toolchain check. Tree truncation at 300 nodes affected
""" + str(p['truncated'] + m['truncated']) + r""" sampled crates; classification used seen nodes.
Audits refetched the sparse index for sampled crates (script-assisted,
non-blind): pilot20 """ + aud['pilot20'] + ", pooled80 " + aud['pooled80'] + ", excluded32 " + aud['excluded32'] + r""".
Agreement checks dump-versus-index consistency, not construct validity.
\section{Conclusion}
Declared MSRV promises in popular crates are frequently inconsistent
with the declared requirements of their own dependency trees:
""" + pct(h['rate']) + r""" Track A, """ + pct(a1['rate']) + r""" A1 local-no-candidate. The accompanying CLI
(\texttt{cargo-msrv-contract}) screens a crate against sparse-index
metadata and exits non-zero on Track A, so maintainers can check the
promise before publishing.
\begin{thebibliography}{9}
\bibitem{cargo-resolver} Cargo Book, Dependency Resolution and
MSRV-aware resolver. \url{https://doc.rust-lang.org/cargo/reference/resolver.html}
\bibitem{cargo-msrv} foresterre, cargo-msrv: find the minimum
supported Rust version. \url{https://github.com/foresterre/cargo-msrv}
\bibitem{crates-data} crates.io, Data Access / database dump.
\url{https://crates.io/data-access}
\end{thebibliography}
\end{document}
"""
os.makedirs(os.path.join(ROOT, "paper"), exist_ok=True)
open(os.path.join(ROOT, "paper", "paper.tex"), "w").write(tex)
print("docs written", aud)
"""Fail-closed verify vs summary.json."""
import json, os, sys, subprocess
ROOT = os.path.join(os.path.dirname(__file__), "..")
s = json.load(open(os.path.join(ROOT, "summary.json")))
fails = []
def check(name, cond):
    print(("PASS" if cond else "FAIL"), name)
    if not cond: fails.append(name)

check("pilot_pass", s.get("pilot_pass") is True)
check("gates_all", all(s["gates"].values()))
check("frame_E", s["frame"]["eligible_frame"] >= 6000)
b=s["frame"]["buckets"]; check("buckets_close", b["eligible"]+b["no_rust_version_declared"]+b["zero_unconditional_mandatory_deps"] == 15000)
check("pilot_n", s["pilot_n"] == 400)
check("main_n", s["main_n"] == 1000)
h = s["headline_fixed_pilot"]["rate"]
check("headline_range", 0.20 < h < 0.30)
check("a1_lt_a", s["headline_a1_fixed_pilot"]["rate"] < h)
for kind in ("pilot20", "pooled80", "excluded32"):
    a = json.load(open(os.path.join(ROOT, "manual_audit", f"audit_{kind}.json")))
    check(f"audit_{kind}_all_agree", all(r["agree"] for r in a))
    check(f"audit_{kind}_notes", all(r.get("note") for r in a))
tex = open(os.path.join(ROOT, "paper", "paper.tex")).read()
check("paper_headline_pct", f"{100*h:.1f}" in tex)
check("paper_no_bare_dict", "{'" not in tex)
check("paper_cites", tex.count(r"\cite{") >= 2)
brief = open(os.path.join(ROOT, "BRIEF.md")).read()
check("brief_headline", f"{100*h:.1f}%" in brief)
check("no_impossible_claim", "impossible" not in tex.lower())
check("no_lower_bound_claim", "lower bound" not in tex.lower())
check("estimand_named", "greedy-max" in tex)
check("dl_weighted_range", 0.10 < s["dl_weighted_pooled"] < 0.30)
r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_core.py")],
                   capture_output=True, text=True)
check("calibration", r.returncode == 0 and "31/31" in r.stdout)
# disjoint pilot/main
def names(stage):
    return {json.loads(l)["name"] for l in
            open(os.path.join(ROOT, "data", f"{stage}_rows.jsonl"))}
check("disjoint", not (names("pilot") & names("main")))

check("manski_a", s["manski_track_a"][0] <= h <= s["manski_track_a"][1])
check("manski_a1", s["manski_a1"][0] <= s["headline_a1_fixed_pilot"]["rate"] <= s["manski_a1"][1])
check("main_weights_remaining", s["main"].get("weights_frame") == "remaining_after_pilot")
nov = open(os.path.join(ROOT, "NOVELTY_REVIEW.md")).read()
check("novelty_no_rescue_claim", "does not\n   rescue" not in nov and "no compatible candidate exists" not in nov)
cli = open(os.path.join(ROOT, "src", "cli.py")).read()
check("cli_manifest_local", "audit_manifest" in cli and "published crate of same" not in cli)
check("paper_one_in_eight", "one in eight" in tex and "one in six" not in tex)
check("abstract_disclaimer_once", tex.count("A1/A2 are local per-edge") == 1)
rec = open(os.path.join(ROOT, "RECORDS_DIGEST.md")).read()
check("records_calibration_31", "25/25" in rec and "31/31" in rec)
print(f"{'FAILURES: ' + str(fails) if fails else '0 failures'}")
sys.exit(1 if fails else 0)
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from core import parse_version, parse_req, req_matches, parse_msrv, classify, activated_optional

def V(num, msrv=None, yanked=False, vid=0):
    return {"num": num, "v": parse_version(num), "msrv": parse_msrv(msrv),
            "yanked": yanked, "id": vid}

def run(root_msrv, deps, versions, subdeps=None):
    return classify(parse_msrv(root_msrv), deps, versions, subdeps or {})

CASES = []
def case(name, got, want):
    CASES.append((name, got, want))

# 1 A2: max candidate exceeds, older satisfies
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.0.0","1.60",vid=1), V("1.5.0","1.85",vid=2)]})
case("A2 basic", r["leaf"], "A2")
# 2 A1: all candidates exceed
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.0.0","1.80",vid=1), V("1.5.0","1.85",vid=2)]})
case("A1 basic", r["leaf"], "A1")
# 3 negative: max within msrv
r = run("1.85", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.5.0","1.85",vid=2)]})
case("negative equal", r["leaf"], "negative")
# 4 undeclared msrv counts satisfying -> A2 not A1
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.0.0",None,vid=1), V("1.5.0","1.85",vid=2)]})
case("undeclared rescues A1", r["leaf"], "A2")
# 5 undeclared max -> negative (lower bound)
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.5.0",None,vid=2)]})
case("undeclared max negative", r["leaf"], "negative")
# 6 yanked max excluded
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.0.0","1.60",vid=1), V("1.5.0","1.85",yanked=True,vid=2)]})
case("yanked excluded", r["leaf"], "negative")
# 7 prerelease excluded
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.0.0","1.60",vid=1), V("1.5.0-beta.1","1.85",vid=2)]})
case("prerelease excluded", r["leaf"], "negative")
# 8 0.x caret: ^0.2 allows <0.3
case("caret 0.2 match 0.2.9", req_matches(parse_req("^0.2"), parse_version("0.2.9")), True)
case("caret 0.2 reject 0.3.0", req_matches(parse_req("^0.2"), parse_version("0.3.0")), False)
# 9 0.0.x caret exact patch
case("caret 0.0.3 reject 0.0.4", req_matches(parse_req("^0.0.3"), parse_version("0.0.4")), False)
# 10 tilde
case("tilde ~1.2 reject 1.3", req_matches(parse_req("~1.2"), parse_version("1.3.0")), False)
case("tilde ~1 reject 2.0", req_matches(parse_req("~1"), parse_version("2.0.0")), False)
# 11 wildcard
case("wild 1.* match", req_matches(parse_req("1.*"), parse_version("1.9.0")), True)
case("wild 1.2.* reject", req_matches(parse_req("1.2.*"), parse_version("1.3.0")), False)
# 12 compound >=,< 
case("compound", req_matches(parse_req(">=1.2, <1.5"), parse_version("1.4.0")), True)
case("compound reject", req_matches(parse_req(">=1.2, <1.5"), parse_version("1.5.0")), False)
# 13 exact =
case("exact", req_matches(parse_req("=1.2.3"), parse_version("1.2.3")), True)
# 14 bare = caret
case("bare caret", req_matches(parse_req("1.2"), parse_version("1.9.0")), True)
case("bare caret reject 2", req_matches(parse_req("1.2"), parse_version("2.0.0")), False)
# 15 multi-hop: root->a ok, a->b exceeds all -> A1 depth2
r = run("1.70", [{"crate_id":1,"name":"a","req":"^1"}],
        {1:[V("1.0.0","1.60",vid=10)], 2:[V("2.0.0","1.85",vid=20)]},
        {10:[{"crate_id":2,"name":"b","req":"^2"}]})
case("multihop A1", (r["leaf"], r["max_depth_hit"]), ("A1", 2))
# 16 msrv parse patch
case("msrv patch", parse_msrv("1.70.0"), (1,70,0))
# 17 star req
r = run("1.70", [{"crate_id":1,"name":"a","req":"*"}],
        {1:[V("3.0.0","1.85",vid=1)]})
case("star A1", r["leaf"], "A1")
# 18 <= partial
case("<=1.2 match 1.2.9", req_matches(parse_req("<=1.2"), parse_version("1.2.9")), True)
# 19 no candidates -> negative with evidence kind
r = run("1.70", [{"crate_id":1,"name":"a","req":"^9"}],
        {1:[V("1.0.0","1.60",vid=1)]})
case("no candidates negative", r["leaf"], "negative")
# 20 prerelease req allows prerelease candidate
r = run("1.70", [{"crate_id":1,"name":"a","req":">=1.5.0-beta.1"}],
        {1:[V("1.5.0-beta.1","1.85",vid=1)]})
case("pre req A1", r["leaf"], "A1")

# 21 strong dep/feat activates dep; feat part is not a local feature
case("strong dep/feat", activated_optional(
    {"default": ["foo/bar"], "bar": ["dep:baz"]}, {"foo", "baz"}), {"foo"})
# 22 weak dep?/feat never activates
case("weak dep?/feat", activated_optional(
    {"default": ["foo?/bar"]}, {"foo"}), set())
# 23 plain feature wins over same-named optional dep
case("feature namespace", activated_optional(
    {"default": ["foo"], "foo": []}, {"foo"}), set())
case("feature dep: inside", activated_optional(
    {"default": ["foo"], "foo": ["dep:foo"]}, {"foo"}), {"foo"})
# 24 implicit feature: plain name, no local feature
case("implicit feature", activated_optional(
    {"default": ["foo"]}, {"foo"}), {"foo"})
# 25 renamed dep: dep: uses Cargo.toml name only
case("renamed dep", activated_optional(
    {"default": ["dep:myfoo"]}, {"myfoo"}), {"myfoo"})

if __name__ == "__main__":
    fails = [(n,g,w) for n,g,w in CASES if g != w]
    for n,g,w in CASES:
        print(("PASS" if g==w else "FAIL"), n, g, "" if g==w else f"!= {w}")
    print(f"{len(CASES)-len(fails)}/{len(CASES)} calibration")
    sys.exit(1 if fails else 0)
