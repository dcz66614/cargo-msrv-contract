# Records Digest

- Dump: db-dump.tar.gz 2807488639 B SHA-256 dbb5533b74804762ac88eaae83cdb0ff0ca2ce40106627bebc07142229026b58,
  snapshot 2026-12-26; crates 424,800; versions 4,233,272;
  dependencies 49,691,615 (sqlite import counts).
- Frame buckets over top-15,000: {'prerelease_only_or_all_yanked': 85, 'eligible': 6461, 'zero_unconditional_mandatory_deps': 875, 'no_rust_version_declared': 7664} (+85 prerelease-only/
  all-yanked skipped before cut). Eligible 6461,
  strata {'1': 200, '2': 800, '3': 2000, '4': 3461}.
- Pilot seed 119202601 alloc 100/stratum; main seed 119202699 alloc
  100/300/300/300 disjoint. Pilot leaves {'negative': 309, 'A2': 43, 'A1': 48}; main
  leaves {'negative': 777, 'A2': 105, 'A1': 118}. Pooled raw {'n': 1400, 'a': 314, 'a1': 166}.
- Edition 2024 share pilot 48.2%,
  main 48.3% (descriptive only; no
  resolver-3 claim is made for A1/A2).
- Truncated trees (300-node cap): pilot 3, main
  11; classification on seen nodes, disclosed.
- Calibration 25/25 synthetic cases pre-pilot; r3 feature-closure
  extension (strong/weak dep/feat, feature namespace, dep:NAME,
  implicit feature, renamed dep) brings the suite to 31/31
  (tests/test_core.py; verify.py calibration check requires 31/31).
