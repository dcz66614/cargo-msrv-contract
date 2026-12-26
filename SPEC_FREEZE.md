# P119 CargoMsrvContract — Spec Freeze (2026-12-26, before pilot outcomes)

Ideation: Gemini, 2026-12-26 13:14 GMT (conversation 10617260e1cf45c4).
Question: among popular crates.io crates that declare `package.rust-version`
(MSRV), how often does the mandatory dependency tree, resolved
resolver-2 style (highest SemVer-compatible versions), contain a version
whose declared rust-version exceeds the root crate's declared MSRV —
green on latest Rust and at `cargo publish`, deterministically rejected
for downstream users who compile at the promised MSRV?

## Frame (Day0)
Source: official crates.io db-dump `https://static.crates.io/db-dump.tar.gz`
(last-modified 2026-12-26 02:09 GMT, 2,807,488,639 B; SHA-256 recorded in
FRAME_PROBE.md). No ecosyste.ms (P118 429 lesson). Rank crates by
trailing-90-day downloads (version_downloads summed per crate; cutoff =
max versions.created_at date minus 90 days), take top-15,000 crates with
a non-yanked stable version (F_top15k). Eligible frame E: latest stable
non-yanked version (max SemVer) declares parseable rust_version AND has
>=1 unconditional mandatory dependency (kind normal/build, no target,
non-optional or activated by default-feature closure). Buckets close
100% over F_top15k: eligible / no_rust_version_declared /
zero_unconditional_mandatory_deps (+ prerelease-only-or-all-yanked
skipped before top-15k cut, counted).
Strata on E by download rank: S1 1-200, S2 201-1000, S3 1001-3000,
S4 rest. Pilot n=400 (100/stratum, seed 119202601). Main n=1,000
(100/300/300/300, seed 119202699, disjoint from pilot; S1 main capped
because |S1|=200 and pilot uses 100), only if pilot gates pass.
Deviation from ideation: no per-crate .crate fetch; dump metadata is the
single source (edition/rust_version from versions.csv). Audit refetches
sparse index to cross-check rust_version. GET only, no code execution,
HTTP 429 = hard stop.

## Classification (single core, src/core.py)
Cargo SemVer req matching (caret incl. 0.x, tilde, wildcard, compound,
exact; prerelease candidates excluded unless req mentions prerelease;
yanked excluded). Mandatory tree expansion following resolver-2 max
choices, cap 300 version nodes (truncation flagged).
- Track A: some mandatory edge's chosen (max) version declares
  rust_version > root MSRV. A1 impossible: some edge has NO candidate
  satisfying req with declared rust_version <= root MSRV (undeclared
  rust_version counts as satisfying — conservative). A2 = A minus A1
  (resolver-3 rescuable in principle).
- Negative: rest. Undeclared-MS RV upstreams never counted: measured
  rate is a declared-metadata lower bound on true MSRV breakage.
Claim boundary: static declared-metadata conflict, not a measured
compile-failure rate; feature unification, target-specific deps,
lockfiles, and resolver=3 (edition 2024) can change real outcomes.

## Calibration
25 synthetic cases (A1/A2/negative, yanked, prerelease, 0.x caret,
tilde, wildcard, compound, multi-hop, undeclared) must pass pre-pilot.

## Pilot gates (all must pass, else honest NO-GO)
|E| >= 2,000; pilot eligible >= 360/400 (by construction; unknowns =
truncated/unparseable <= 5%); stratified HT Track A >= 15.0% with
Taylor/FPC 95% CI lower >= 10.0%; 90d-download-weighted Track A
>= 10.0%; A1 >= 3.0% HT (or >=12 cases and >=10 owners); Track A
positives cover >= 40 owner clusters; cluster-zeroing LOO min
>= 12.0% and removing largest root-cause upstream >= 10.0%;
recent subset (latest version created >= 2025-01-01) HT Track A
>= 10.0%; audit 20/20 (script-assisted sparse-index refetch,
non-blind, disclosed).

## Main / deliverables
Headline = fixed-pilot full-frame HT estimate (pilot counts fixed,
main expands remaining frame per stratum); conditional remaining-frame
and main-only as sensitivities; pooled descriptive. Manski bounds over
unknowns. Audits pilot20/pooled80/excluded32. CLI cargo-msrv-contract
(crate name / Cargo.toml manifest / dump; exit 0/1/2), paper pdflatex
visual check, verify fail-closed vs summary.json, release zip +
SHA256SUMS, Drive folder, FACTORY_INDEX pull-diff-merge, handoff
exactly 10 flat files. No GitHub push, no review send.
Paper pipeline afterwards (parent): dot 6.2 Astra -> Gemini polish ->
humanizer.

## R2 revision (2026-12-26, dot GPT-6.2 Astra logic review REVISE)
Frozen gates/frame/seeds unchanged. Estimand renamed: declared-MSRV
greedy-max metadata screen. A1 = local no-candidate edge, A2 = Track A
minus A1; global impossibility, resolver-3 rescuability, and
lower-bound claims WITHDRAWN (greedy traversal is local; idna-type
avoidance and feature unification break both directions; 300-node cap
and undeclared MSRVs invalidate bound claims). Weak dep?/feature
entries no longer activate dependencies (url false positive); pilot
and main recollected with same seeds/allocations. Download-weighted
recomputed as full-frame HT ratio (fixed-pilot pooled).

## R3 revision (2026-12-26, Gemini final review REVISE)
Frozen gates/seeds/allocations unchanged; frame rebuilt from the same
dump snapshot (SHA re-verified) because the feature-closure fix can
change eligibility. Fixes: strong dep/feat activates the dependency
(r2 weak-fix had killed it), weak dep?/feat does not, plain entries
resolve in the feature namespace before the dependency namespace
(same-named feature wins; dep:NAME required), renamed dependencies
match by Cargo.toml name only; one shared activated_optional() in
core used by collect and CLI. Main-sample HT weights expand to the
remaining frame after pilot exclusion (not the full frame). Manski
bounds over unknowns (truncated trees, unparseable/no-candidate
edges) reported for Track A and A1. CLI manifest mode screens the
local manifest itself (literal package.rust-version + declared deps),
never the published crate of the same name. NOVELTY residual
resolver-3/A1 claim withdrawn. Audits and release zip rebuilt at r3.

## R4 revision (2026-12-26, Gemini r3 final review REVISE)
No data, gates, seeds, or estimates changed. Discussion "about one
in six" (16.7%, outside the A1 CI) corrected to "about one in
eight" for A1 12.8% in build_docs.py and paper.tex, PDF recompiled.
Duplicated abstract disclaimer (A1/A2 local per-edge sentence stated
twice) removed. RECORDS_DIGEST calibration clarified: 25/25
pre-pilot, 31/31 after the r3 feature-closure cases. Paper source
supplied in the handoff as paper.tex.txt (byte-identical to
paper/paper.tex) because the reviewer could not open the .tex
attachment. verify.py gains fail-closed checks for all three text
fixes. Handoff and release zip rebuilt at r4.
