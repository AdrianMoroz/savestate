# Contributing to the Game Preservation Observatory

We welcome reproducible data-quality fixes, accessibility improvements, preservation
metadata reports and code contributions. Keep code (MIT) separate from source-adapted
data (CC BY-SA 4.0); cite original source URLs and dates. Never contribute copyrighted
game files, copied artwork, secrets, or private data.

- Run the Python, Rust and frontend checks in README.md before opening a PR.
- Use small, focused changes and include regression tests.
- A candidate identity is not a verified match; source state is not current playability.
- Keep local staging SQLite and unconfirmed review exports out of Git.
- Use the curated public dataset in dataset/ for demo/testing; live refresh is an
  operator job with review. Do not silently drop prior reviewed decisions.
- Report security issues through a private maintainer contact once configured;
  avoid public exploit details or credentials.

The repository initially contains a fixed data snapshot. Updates to the snapshot
require updating tests that assert its revision/count/checksum, along with attribution.
