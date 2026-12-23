---
name: godot-asset-intake
description: Check pixel-art PNG deliveries against an asset registry, produce review previews, enforce explicit asset approval, and batch-stage approved images into a Godot game's asset directory. Use for controlled art handoffs and placeholder replacement plans; does not generate artwork or rewrite scenes automatically.
---

# Godot asset intake

Use the game's existing art contract and target dimensions first. Do not crop or proportionally distort tile/sprite-sheet canvases, change frames, or infer a new pixel scale from an enlarged reference. Keep approved originals untouched.

Maintain a CSV registry with one row per delivery, including ID, type, exact pixel bounds, target path, optional frame grid / palette, and status. See [format and commands](references/intake-format.md). Request one proof-of-style sample for a new family before batching. Submit delivery files named `<id>.png` or `<id>@<width>x<height>.png`.

Run the check CLI with Python 3.10+ and Pillow:

```sh
python scripts/intake.py check --registry examples/registry.csv --inbox examples/inbox --review-dir out
```

Paths can be absolute; these commands assume the skill folder as cwd. Check writes a staged PNG, side-by-side image preview and review manifest/report, never the game asset or registry. A deliberate integer-scale reduction requires `--normalize-integer-scale`; a palette snap requires `--snap-palette`. These change only staged output. Inspect previews and correct failed specifications before review. If the artwork uses legitimate transparency (e.g. glow), let its row permit fractional alpha.

Only after the user approves the exact preview, set that row's `status` to `approved`. Then run `install` first without `--apply` to see the complete plan. On explicit installation approval run it with `--apply` (and `--replace-existing` only if replacing an existing, different file was approved). The installer verifies hashes of the reviewed source and staged PNG and the registry's non-status fields, rejects failed checks, unsafe paths and duplicate destinations, and copies only checked PNGs. Rechecking alone never approves a row.

Keep source files, moved paths and scene references separate. The optional `replaces` column appears in the plan; the helper never globally rewrites .tscn/.tres/.gd references. Inspect exact references separately with the project's engine conventions and only modify them if in scope. If installing into a real Godot project, use headless import and a focused in-engine verification after approval. Do not assume static PNG checks certify artwork quality or animation feel.
