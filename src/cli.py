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
