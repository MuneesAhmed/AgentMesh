# Contributing

Propose changes against synthetic fixtures and cite the exact evidence that supports new compatibility or performance claims. Keep private source material, runtime configuration, private logs and backup artifacts outside this workspace. Update `publication-allowlist.txt` only after content, metadata and license review. Use the offline tests and both staged and historical secret checks before publication.

After installing Gitleaks and the optional CCR dependency, configure the local hook directory with `git config core.hooksPath .githooks`. The pre-commit hook checks staged files. The pre-push hook rechecks tracked content, history and the offline suite. Run `python -B scripts/publication_gate.py` to check the file inventory, ignored paths and secondary credential patterns. Treat any blocked gate as an investigation item.
