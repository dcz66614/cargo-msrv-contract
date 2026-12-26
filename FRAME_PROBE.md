# Frame Probe (Day0, 2026-12-26)
- static.crates.io/db-dump.tar.gz: 307 to cloudfront, last-modified
  2026-12-26 02:09 GMT, 2807488639 B, SHA-256 dbb5533b74804762ac88eaae83cdb0ff0ca2ce40106627bebc07142229026b58.
  Downloaded with resume after first 600s timeout; size exact.
- Extracted crates/versions/dependencies/version_downloads/crate_owners
  CSVs; sqlite3 CLI import (crates 424,800; versions 4,233,272;
  dependencies 49,691,615). In-memory python parse OOM-killed; sqlite
  route used. versions.csv has edition + rust_version columns.
- 90d downloads: version_downloads summed per crate, cutoff
  2026-09-27 (snapshot 2026-12-26 minus 90d); 424,763 crates
  with downloads in window.
- Eligible frame 6461 of top-15,000; buckets
  {'prerelease_only_or_all_yanked': 85, 'eligible': 6461, 'zero_unconditional_mandatory_deps': 875, 'no_rust_version_declared': 7664}.
