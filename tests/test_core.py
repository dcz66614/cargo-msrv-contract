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
