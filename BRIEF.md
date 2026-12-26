# P119 CargoMsrvContract — Brief

Among eligible MSRV-declaring crates in the top-15,000 crates.io frame by trailing-90-day downloads, an estimated 22.9% (95% CI 20.2% to 25.6%) screen positive under a declared-MSRV greedy-max metadata screen: greedy per-edge maximum-version selection reaches a mandatory version declaring rust-version above the root MSRV; 12.8% have a local no-candidate edge (A1). A1/A2 are local per-edge labels, not global impossibility or resolver-3 rescuability.

- Frame: crates.io db-dump 2026-12-26, top-15,000 by 90d
  downloads; eligible 6461 (strata
  {'1': 200, '2': 800, '3': 2000, '4': 3461}); buckets {'prerelease_only_or_all_yanked': 85, 'eligible': 6461, 'zero_unconditional_mandatory_deps': 875, 'no_rust_version_declared': 7664}.
- Pilot n=400: Track A HT 25.3% CI
  [19.9%, 30.6%],
  A1 15.5%, download-weighted
  19.4%, owners 73, LOO min
  23.8%, top upstream proc-macro2
  (rate without 23.3%), recent
  22.9%. Gates all pass: {'frame_E>=2000': True, 'eligible>=360': True, 'track_a>=15': True, 'ci_lower>=10': True, 'dl_weighted>=10': True, 'a1>=3_or_12cases_10owners': True, 'owners>=40': True, 'loo>=12': True, 'remove_top_upstream>=10': True, 'recent>=10': True}.
- Main n=1,000 (remaining-frame weights): raw A 223 (A1 118), HT
  22.9%, download-weighted
  20.2%, recent 21.2%,
  truncated trees 11.
- Headline fixed-pilot 22.9% CI
  [20.2%, 25.6%]; A1 12.8%;
  conditional remaining-frame 22.9%; pooled raw
  314/1400, download-weighted
  pooled 19.4%.
- Top evidence-edge upstreams: [['proc-macro2', 130], ['quote', 80], ['unicode-ident', 68], ['syn', 48], ['tokio', 37], ['zeroize', 30], ['uuid', 30], ['thiserror', 29]].
- Audits (script-assisted sparse-index refetch, non-blind):
  pilot20 20/20, pooled80 80/80,
  excluded32 32/32.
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
  Track A [22.9%, 24.6%],
  A1 [12.8%, 14.7%];
  unknowns {'pilot_truncated': 3, 'main_truncated': 11, 'pilot_unknown_edges_rows': 0, 'main_unknown_edges_rows': 0}.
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
