# CargoMsrvContract (P119)

Among eligible MSRV-declaring crates in the top-15,000 crates.io frame by trailing-90-day downloads, an estimated 22.9% (95% CI 20.2% to 25.6%) screen positive under a declared-MSRV greedy-max metadata screen: greedy per-edge maximum-version selection reaches a mandatory version declaring rust-version above the root MSRV; 12.8% have a local no-candidate edge (A1). A1/A2 are local per-edge labels, not global impossibility or resolver-3 rescuability.

Static declared-metadata screen over the official crates.io db-dump
(snapshot 2026-12-26, SHA-256 dbb5533b74804762...).
Eligible frame: 6461 crates (latest stable version
declares rust-version and has >=1 unconditional mandatory dependency)
out of top-15,000 by trailing-90-day downloads. Pilot n=400 stratified,
main n=1,000 disjoint. Headline is the fixed-pilot full-frame HT
estimate. Undeclared upstream rust-version counts as satisfying, so
the screen is neither a lower nor an upper bound on compile failure.

CLI: `python3 src/cli.py crate <name>[@version]` or `manifest <Cargo.toml>`
(manifest mode screens the local manifest itself: literal
package.rust-version + declared dependencies; exit 0/1/2).
Paper: paper/paper.pdf. Verify: scripts/verify.py.
