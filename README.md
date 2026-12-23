# Godot Asset Intake

[![CI](https://github.com/zhang1226578959-prog/godot-asset-intake/actions/workflows/ci.yml/badge.svg)](https://github.com/zhang1226578959-prog/godot-asset-intake/actions/workflows/ci.yml)

**An approval-gated pixel-art handoff CLI and Codex Skill for Godot projects.**

Stop renaming art deliveries by hand, silently resizing sprite sheets, or replacing placeholders before someone has reviewed the actual output. Define an asset registry, check submitted PNGs against its contract, generate review-ready previews, and only install reviewed assets with explicit authorization.

The checker never modifies a game or the input registry. The installer performs a separate preflight using the registry and checked file hashes. This project is a local handoff tool, not an art generator, Godot editor plugin or automatic scene rewriter.

| Original synthetic sprite | Side-by-side review: input / staged |
|---|---|
| ![Synthetic icon](examples/inbox/sample_icon.png) | ![Icon review](examples/review/sample_icon_preview.png) |
| ![Synthetic sheet](examples/inbox/sample_sheet.png) | ![Sheet review](examples/review/sample_sheet_preview.png) |

## Quick start

Requirements: Python 3.10+ and Pillow. Use a virtual environment if preferred; from the repository root:

```sh
python -m pip install -r requirements.txt
python scripts/intake.py check --registry examples/registry.csv --inbox examples/inbox --review-dir out/review
```

Expected console output:

```text
PASS sample_icon: 0 errors, 0 warnings
PASS sample_sheet: 0 errors, 0 warnings
```

Inspect `out/review/report.md`, `manifest.json` and each `*_preview.png`. Checked PNGs are staged only. The versioned [synthetic registry](examples/registry.csv) and [sample review](examples/review/report.md) demonstrate an icon and a two-frame sprite sheet with a removable magenta edge key.

To generate new copies of the synthetic inputs in a fresh directory:

```sh
python scripts/make_example.py --inbox out/generated-inbox
```

The project preserves original input canvases unless integer normalization is explicitly enabled with `--normalize-integer-scale`; palette snapping is also opt-in with `--snap-palette` and alters only the staged PNG. See [the CSV contract, filename rules and exit codes](references/intake-format.md).

## Safely try the installer

The following commands create an isolated, disposable Godot project marker and a copy of the registry. They do **not** require the Godot engine and do **not** touch an existing game.

Run the quick start above first (if using a different review folder, adjust subsequent commands). Copy the registry for the sandbox:

```sh
python -c "from pathlib import Path; import shutil; p=Path('out'); p.mkdir(exist_ok=True); shutil.copyfile('examples/registry.csv', p/'registry.csv'); q=p/'demo-project'; q.mkdir(exist_ok=True); (q/'project.godot').write_text('config_version=5\n', encoding='utf-8')"
```

After inspecting the synthetic icon preview, mark **only** its copied registry row approved:

```sh
python -c "import csv; from pathlib import Path; p=Path('out/registry.csv'); f=p.open(encoding='utf-8',newline=''); r=csv.DictReader(f); rows=list(r); fields=r.fieldnames; f.close(); [row.update(status='approved') for row in rows if row['id']=='sample_icon']; f=p.open('w',encoding='utf-8',newline=''); w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows); f.close()"
```

Check the installation plan without copying anything:

```sh
python scripts/intake.py install --registry out/registry.csv --inbox examples/inbox --review-dir out/review --project out/demo-project --ids sample_icon
```

Expected:

```text
DRY RUN (no files copied)
COPY sample_icon -> art/final/sample_icon.png
  separately review old reference: res://art/placeholder/sample.png
```

If the plan is as intended, apply it:

```sh
python scripts/intake.py install --registry out/registry.csv --inbox examples/inbox --review-dir out/review --project out/demo-project --ids sample_icon --apply
```

Inspect `out/demo-project/art/final/sample_icon.png`. Without explicit `--apply`, installation never copies files. If a different target already exists, it is refused unless you explicitly add `--replace-existing`. A changed source, staged file or registry contract requires a new check and review.

For a real game, use your existing Godot project path only after approving the actual review and installation plan. Install copies PNGs; it does not rewrite scenes, resources, scripts or gameplay code. Check old references separately and use Godot's normal headless import and focused verification if appropriate.

## Use with Codex

The repository root is itself a Codex Skill folder: it contains `SKILL.md`, `scripts/`, `references/` and `examples/`. Make a copy of the folder in your Codex skills directory. If a skill with this name already exists, stop and compare before replacing anything.

From the repository root, on macOS/Linux:

```sh
skills="${CODEX_HOME:-$HOME/.codex}/skills"
dest="$skills/godot-asset-intake"
mkdir -p "$skills"
test ! -e "$dest" && mkdir "$dest" && cp -R SKILL.md scripts references examples LICENSE requirements.txt "$dest/"
```

On Windows PowerShell:

```powershell
$homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$dest = Join-Path (Join-Path $homeDir 'skills') 'godot-asset-intake'
if (Test-Path -LiteralPath $dest) { throw 'Skill already exists' }
New-Item -ItemType Directory -Path (Split-Path $dest -Parent) -Force | Out-Null
New-Item -ItemType Directory -Path $dest | Out-Null
@('SKILL.md', 'scripts', 'references', 'examples', 'LICENSE', 'requirements.txt') | ForEach-Object {
  Copy-Item -LiteralPath (Join-Path (Get-Location).Path $_) -Destination $dest -Recurse
}
```

Install Pillow in the Python environment Codex will use if it is not already present (`python -m pip install -r requirements.txt`). Start a new Codex session if the skill is not visible. Invoke `$godot-asset-intake` in a prompt or describe the task and let Codex choose it. The skill does not grant extra permissions; Codex must still request approval for changes that require it.

Example prompt:

> Use `$godot-asset-intake` to inspect a delivery of twelve inventory icons against my registry. Report missing or invalid dimensions, palette errors and duplicate deliveries, stage previews and stop before installing until I explicitly approve the reviewed assets.

## Limits

- PNG only; this does not create the initial artwork, animate rigs or judge subjective quality.
- Nearest-neighbour downsampling and key-color removal are deliberate, constrained operations; inspect the comparison if the asset uses nonuniform enlarged pixels or legitimate glow.
- The checker detects empty sheet cells when a frame grid is declared, not the correctness or timing of animation.
- The installer is a safe staged file handoff, not a transaction across arbitrary project files. Do not edit target folders concurrently. Scene reference replacement, engine import, rendering and actual gameplay require separate verification.
- Target paths use portable path names (ASCII letters, numbers, periods, underscores, spaces and hyphens) inside an explicitly selected asset root.

## Development

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s scripts -p "test_*.py" -v
```

The six tests cover review/install approval flow, stale source or modified registry checks, path escapes, integer normalization and palette snap, empty frame detection/key-color removal, and stopping a batch before any file copying if a selected entry fails preflight.

See [CONTRIBUTING](CONTRIBUTING.md) and [CHANGELOG](CHANGELOG.md). Current version is `0.1.0`. GitHub Actions runs the tests on every push.

## License

MIT. See [LICENSE](LICENSE).
