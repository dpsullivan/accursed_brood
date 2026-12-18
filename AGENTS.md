## Agent skills

### Issue tracker

Local markdown files under `.scratch/<feature-slug>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context (`GLOSSARY.md` and `docs/adr/` at the repo root). See `docs/agents/domain.md`.

## Architecture & Hard Constraints

- **Module boundaries:** Put modular, ROM-independent logic and data helpers in `genepool/` with zero-ROM tests in `tests/`. Keep `randomizer.py` as the thin orchestration and legacy `randomtools` layer, and leave the `randomtools/` git submodule untouched unless explicitly tasked.
- **Zero external dependencies:** Use Python 3.8+ standard library only; keep the Companion Wiki free of Node.js, npm, bundlers, frameworks, and external CDN assets.
- **Zero-server `file://` Companion Wiki:** Load scripts with classic `<script>` tags only (browser `file://` CORS blocks ES modules and local `fetch()`/`XHR`), route with `#/` hashes, and expose auto-discovered runs via `output/seeds/registry.js`. Source wiki payloads from structured `TableObject` / ROM extractors rather than parsing plain-text spoiler logs.
- **PS1 ROM & gitignore hygiene:** Preserve Redump Track 2 `.cue` generation, enforce PS1 menu text byte budgets (`data/masters.json`, `ability_names.txt`), and keep `data/ability_mechanics.json` free of mutable ROM fields. Keep ROMs, saves, spoilers, and ROM-derived caches (`output/`) out of git.

## Context Pointers

- `GLOSSARY.md` — Read before writing docs, UI copy, or identifiers for Run or Companion Wiki concepts.
- `docs/rom-tables.md` — Read before editing PS1 ROM offsets, struct bitmasks, or `tables/`.
- `docs/companion-wiki.md` and `docs/adr/` — Read before changing `wiki.html`, `wiki/*`, `genepool/companion_wiki.py`, `genepool/bof3_sprites.py`, or `--open-wiki`.
- `CHANGELOG.md` and `genealogy.md` — Read and update on every feature, bugfix, or PR per the checklist below.

## Versioning & PR Checklist

- **Single source of truth:** `VERSION` in `genepool/version.py` (3-part SemVer `MAJOR.MINOR.PATCH`, imported by `randomizer.py`; keep the string free of a leading `v`). Tag releases as `vX.Y.Z` so they stay distinct from inherited upstream `v1`–`v3.2` tags.
- **Bump rules:**
  - `PATCH` (`X.Y.Z`): Bugfixes, docs, or wiki-only polish that preserve randomized ROM seed determinism.
  - `MINOR` (`X.Y.0`): New features, wiki extractors, presets, options, or changes that can alter seed output.
  - `MAJOR` (`X.0.0`): Major architectural or balance-era shifts.
- **Dragon Form tracks:** Tag every changelog entry and organize capabilities under `[Whelp]` (infra, ROM fixes, tooling, tests), `[Dragon]` (core randomizer systems), `[Behemoth]` (Companion Wiki & ROM extraction), `[Hybrid]` (new mutation modes), or `[Kaiser]` (overhaul presets & rebalances).
- **Required before completing a PR or release:**
  1. Update `VERSION` in `genepool/version.py` when cutting a release (or stage notes under `## [Unreleased]` in `CHANGELOG.md` if deferring the bump).
  2. Record `[Track]`-tagged entries in `CHANGELOG.md` under the matching version or `[Unreleased]`.
  3. Update the relevant Dragon Form track(s) in `genealogy.md` when capabilities, infrastructure milestones, or modes change.
  4. Run `python -m unittest discover -s tests` and verify every test passes (including `tests/test_version.py`). When Companion Wiki files change, also run the verification checks in `docs/companion-wiki.md`.
