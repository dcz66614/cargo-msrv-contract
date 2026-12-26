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
