# P119 Novelty Review (2026-12-26)

Claim: first stratified ecosystem measurement (that we found) of how
often popular MSRV-declaring crates' default-feature mandatory dependency trees contain
a declared rust-version above the root MSRV under greedy per-edge max
selection, split into local-no-candidate (A1) vs other screen-positive (A2),
with download-weighted exposure. Not a global-first claim.

## Near neighbours (read 2026-12-26)
1. foresterre/cargo-msrv — per-project tool: bisects toolchains with
   rustup to find/verify one project's MSRV; `list` shows dependency
   MSRVs for one resolved graph. No ecosystem sampling, no A1/A2 split,
   requires executing builds. https://github.com/foresterre/cargo-msrv
   (search-result text read; README outline via search, 2026-12-26).
2. Cargo resolver 3 / MSRV-aware resolver (Cargo Book; mehdi.cz
   explainer read via search 2026-12-26): fallback preference for
   MSRV-compatible dependency versions, default with edition 2024.
   Qualitative mechanism, no prevalence measurement. No claim is
   made here about A1/A2 under resolver 3: A1/A2 are local greedy-max
   labels, not global impossibility/rescuability (r2/r3 revision).
   https://www.mehdi.cz/blog/cargo-resolver-3-how-msrv-changes-dependency-selection
3. Todorov (TU Delft, 2026) reproducible Cargo dependency-update
   empirics and Rahman et al. CHRONO-RESOLUTION (arXiv:2607.15315),
   cited by Gemini ideation from search snippets only — NOT read in
   full here; historical-build/CVE-propagation units, not declared
   MSRV metadata conflicts in the current top-downloads frame.
   Marked snippet-level, unverified in full.
4. Lib.rs stats: aggregate registry statistics, no MSRV-conflict rate.

## Orthogonality
P073-P118 contain no Rust/crates.io study. P117 (RSC boundary) and
P116R (Trusted Types) are JS lexical screens; P118 Ruby stdlib.
Mechanism here is declared-metadata version arithmetic, not lexical.
