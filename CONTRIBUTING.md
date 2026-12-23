# Contributing

Please use a minimal, original or clearly redistributable PNG/CSV fixture for bug reports. Never attach client art, licensed game assets, private paths, project saves, tokens or real user registries without permission.

1. Install development/runtime dependencies with `python -m pip install -r requirements.txt`.
2. Run `python -m unittest discover -s scripts -p "test_*.py" -v`.
3. Run the review example in a fresh output directory. Inspect the generated report and image comparisons.
4. For changes to approvals, path handling, overwrites or batch install behavior, add a targeted test using a disposable project directory. Preserve the default dry-run boundary and the original input bytes.
5. Update the CSV and command contract in `references/intake-format.md` as needed.

Do not turn a review/diagnostic into an implicit install or globally rewrite Godot resources. Keep game-specific import logic separate. Generated cache files and local review/project directories should not be committed; the checked-in example outputs are synthetic regression examples.
