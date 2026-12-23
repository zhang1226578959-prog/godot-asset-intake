# Asset registry and review workflow

Requirements: Python 3.10+ and Pillow (install into your environment with `python -m pip install Pillow` if absent; not bundled). UTF-8 CSV headers:

- Required: `id,kind,w,h,target,status`. IDs consist of lowercase ASCII letters, digits, underscore and hyphen (no slashes); unique. kinds: prop, icon, sheet, tile, fx, ui, backdrop. Exact integer true-pixel width and height; target should be a relative PNG path (or Godot `res://` path) under chosen asset root; default root `art`. status may be any string at check; only `approved` permits installation.
- Optional: `frame_w,frame_h` must appear together and divide canvas. Every frame must have pixels unless `allow_empty_frames=true`.
- `alpha`: `binary` (default), `any`, or `opaque`. Binary = alpha 0/255; allow any explicitly for intentional glow. Backdrops are always opaque and exact-size.
- `key_color`: hex color `#RRGGBB`, optional; removes matching, four-neighbor edge-connected pixels only, never matching islands inside an object.
- `palette`: semicolon-separated hex colors, e.g. `#182030;#ACB264`. For nonempty palette, reject nonmatching visible colors unless `--snap-palette`. Snap measures OKLab distance; if over 25% of pixels are far (>0.06), fail and request repaint; >8% is a warning.
- `replaces`: optional old Godot resource path, for human integration plan only. Other registry fields are preserved in the review fingerprint; the tool never edits the CSV.
- `allow_empty_frames`: true/false, defaults false.

File names must be `id.png` or `id@WxH.png`, with dimensions matching the declared target. Exactly one candidate per row; duplicate or unknown deliveries fail the batch (use `--ids id1 id2` to restrict a check to specific rows). A file may be larger than target only when both axes use an equal integer multiplier and `--normalize-integer-scale` was explicitly chosen. Larger images with non-uniform source blocks receive a warning; preview before approval. Staged images retain canvas and use nearest neighbour.

See the synthetic [registry](../examples/registry.csv). Generate example inputs with `python scripts/make_example.py` (refuses to overwrite).
```sh
python scripts/intake.py check --registry registry.csv --inbox inbox --review-dir review
python scripts/intake.py install --registry registry.csv --inbox inbox --review-dir review --project /path/to/godot-project --ids demo_icon
# after separate explicit approval and setting row status=approved:
python scripts/intake.py install --registry registry.csv --inbox inbox --review-dir review --project /path/to/godot-project --ids demo_icon --apply
```

`check` exit 1 means an asset failed or unknown files were found; 2 means invalid invocation / I/O or malformed registry. Use a fresh review folder or `--replace-review` when rechecking. The manifest must match both the current source SHA256 and staged SHA256. Re-approval is required if an approved asset changes. Install exits 2 on any preflight error and does not begin copying until every selected row passes preflight. An approved target that is already byte-identical is a no-op. An existing different target requires `--replace-existing`; the installer won't follow targets outside project/asset-root boundaries. This is a local staged handoff, not a transaction across project files or a complete engine import tool. Do not edit the project concurrently with an install.
