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
