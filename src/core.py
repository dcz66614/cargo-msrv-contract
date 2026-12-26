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
