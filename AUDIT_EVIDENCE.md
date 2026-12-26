# Audit Evidence

Script-assisted, non-blind sparse-index refetch (scripts/audit.py):
for each sampled crate, fetch index.crates.io entry, check root version
exists and rust_version matches dump, rerun CLI classifier (same core,
index data incl. features2 merge) and compare leaf.
pilot20 20/20, pooled80 80/80,
excluded32 32/32 (excluded = eligible-frame crates not
sampled; leaf comparison vacuous, msrv/index check only).
Agreement validates dump-vs-index consistency and reproducibility,
not construct validity. Per-case notes in manual_audit/audit_*.json.
Initial pilot20 run was 18/20: CLI lacked features2 merge (openvino-sys
A2 vs dump A1) and crashed on a 404 dependency index entry
(smithy-transport-reqwest); both fixed in CLI, rerun recorded above.
