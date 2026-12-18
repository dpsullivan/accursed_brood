# Changelog

All notable changes to **Accursed Brood** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) (`MAJOR.MINOR.PATCH`).

- **Single source of truth:** `VERSION` in [`genepool/version.py`](genepool/version.py) (imported by [`randomizer.py`](randomizer.py)).
- **Release tags:** Use 3-part SemVer `vX.Y.Z` to stay distinct from inherited upstream *The Vast and the Violent* tags (`v1`–`v3.2`).
- **Bump rules:**
  - `PATCH` (`X.Y.Z`): Bug fixes, documentation updates, or Companion Wiki UI/polish changes that preserve randomized ROM seed determinism.
  - `MINOR` (`X.Y.0`): New features, wiki extractors, options, presets, or changes that can alter seed output.
  - `MAJOR` (`X.0.0`): Major architectural or balance-era shifts.
- **Dragon Form tracks:** Every entry is tagged with its capability track — `[Whelp]`, `[Dragon]`, `[Behemoth]`, `[Hybrid]`, or `[Kaiser]` — and cross-referenced in [`genealogy.md`](genealogy.md).

---

## [Unreleased]

---

## [1.3.0] - 2026-12-18

*(Phase 1: CI, Seed Determinism, Progression-Tiered Loot & First-Class QoL)*

### Added

- **`[Whelp]`** GitHub Actions zero-ROM CI workflow (`.github/workflows/test.yml`) running `unittest` across Python 3.8 and 3.12 on pushes and pull requests to `master`.
- **`[Whelp]`** Zero-ROM Golden Seed Determinism test harness (`tests/test_determinism.py`) verifying SHA-256 stability across class assignment, Lv 1–99 growth compilation, curated Master Kits, Dragon Genes, guardrails, tiered loot, options, Share Strings, and Run IDs.
- **`[Dragon]`** Progression-tiered shops, chests, and item/equipment loot (`genepool/loot.py`, `data/loot_tiers.json`, `--loot-mode flat|tiered|tiered_bleed`, `tests/test_loot.py`), running prior to `--weapon-guard` (`enforce_weapon_accessibility()`), preserving protected shop/chest entries and Faerie escalation, and clamping Zenny chests within `uint8` bounds (`40Z`–`10200Z`).
- **`[Dragon]`** First-class QoL flags and non-interactive `.option` patch control (`genepool/qol.py`, `tests/test_qol.py`): promoted `--fast-text`, `--fast-faeries`, `--blue-mage`, `--fountain-pen`, and `--equip-anything` (plus `fasttext`/`slowtext`/`fastfaeries`/`slowfaeries` codes) into `RunOptions`, Share Strings, Companion Wiki Run telemetry/Run IDs, and `randomizer.py` without modifying `randomtools/`.

### Changed

- **`[Dragon]`** Updated `data/presets.json` defaults (`standard`: `loot_mode="tiered"`, `fast_text=true`; `fiesta`: `loot_mode="tiered_bleed"`, `fast_text=true`, `fast_faeries=true`; `chaos`: `loot_mode="flat"`, `fast_text=false`), Companion Wiki Run Telemetry Strip (`wiki/render.js`), and `README.md` CLI/preset reference tables.

---

## [1.2.0] - 2026-12-17

*(PR #4 `dev-monster-sprites` + versioning & agent housekeeping)*

### Added

- **`[Behemoth]`** Pure-stdlib PSX monster sprite and multi-frame battle animation extraction (`genepool/bof3_sprites.py`), reading Mode 2/2352 `.bin` disc images, decoding PSX VRAM/CLUT palettes and setup streams, and caching horizontal PNG sprite sheets and manifests (`SPRITES_SCHEMA_VERSION = 1`) under gitignored `output/sprites/<rom_version>/`.
- **`[Behemoth]`** Animated monster sprites in the Companion Wiki Bestiary, Inspector Drawer, and Full-Page dossiers (`wiki/app.js`, `wiki/render.js`, `wiki/styles.css`), degrading gracefully when no local sprite cache is present.
- **`[Whelp]`** Single-source-of-truth version module (`genepool/version.py`), Keep a Changelog `CHANGELOG.md`, Dragon Form capability ledger `genealogy.md`, and zero-ROM unit tests for sprites (`tests/test_bof3_sprites.py`) and version/changelog sync (`tests/test_version.py`).

### Changed

- **`[Whelp]`** Expanded `AGENTS.md` with project architecture boundaries, hard constraints, context pointers, and a PR versioning/genealogy checklist; updated `README.md` documentation links.

---

## [1.1.0] - 2026-12-16

*(PR #3 `dev-abilities`)*

### Added

- **`[Behemoth]`** Three-layer Ability decoding in the Companion Wiki (`ABILITIES_SCHEMA_VERSION = 3`): Layer 1 verbatim in-game help text extracted defensively from `BIN/ETC/FIRST.EMI` (`genepool/bof3_text.py`), Layer 2 complete 20-byte `AbilityObject` decoding (`power`, all 9 elements including `Death`, targeting, usability, learn tier, and flags), and Layer 3 validated PS1 MIPS battle-code mechanics (`data/ability_mechanics.json`).
- **`[Behemoth]`** Upgraded Companion Wiki Ability cards, Inspector Drawer, and side-by-side diff UI (`wiki/data.js`, `wiki/render.js`, `wiki/styles.css`).
- **`[Whelp]`** Updated `tables/struct_ability.txt`, `genepool/inspect_rom.py`, `docs/rom-tables.md`, and zero-ROM unit tests (`tests/test_bof3_text.py`, `tests/test_companion_wiki.py`).

---

## [1.0.0] - 2026-11-25

*(Initial Accursed Brood release — PR #1 `initial-mapping`, PR #2 `internal-wiki`, and README/versioning setup; forked from abyssonym's *The Vast and the Violent* `v3.0`, originally recorded as `v1.0` / `Whelp`)*

### Added

- **`[Dragon]`** Structured Randomness & Named Presets (`standard`, `fiesta`, `chaos` in `data/presets.json`), full `--flag` CLI option layer (`defaults < preset < code < CLI`), and copyable Share Strings.
- **`[Dragon]`** Curated Class Modes & Lv 1–99 Growth Compiler (`genepool/`): 12 handcrafted Archetypes (`--class-mode archetypes`) and Vanilla Role Swap (`--class-mode roleswap`), join-level stat normalization, and aligned equipment permissions.
- **`[Dragon]`** Curated Master Kits (`--master-kits`, `data/masters.json`) respecting PS1 menu text byte budgets, guaranteeing `Backhand` access, and preventing character level-up skill collisions.
- **`[Dragon]`** Progression-Tiered Dragon Genes (`tiered`, `tiered_bleed`, `flat`) and battle EXP/Zenny/Drop multipliers (`--exp-mult`, `--zenny-mult`, `--drop-mult`).
- **`[Dragon]`** Three-pillar Anti-Softlock Guardrails enabled by default: Crash Blacklist (`--crash-guard`), Encounter Tier Clamping (`--tier-clamp`), and Weapon Accessibility (`--weapon-guard`), with spoiler intervention reporting.
- **`[Behemoth]`** Zero-server `file://` Companion Wiki (`wiki.html`, `wiki/`, `genepool/companion_wiki.py`): per-Run Seed Manifests, per-ROM Vanilla Baseline caching, auto-healing local registry, Spoiler Overview, 10 compendium categories with vanilla diffs, Slide-Over Inspector Drawer & Full-Page dossiers, `Ctrl+K` Command Palette, per-Run Checklist (`localStorage` + JSON backup), Ryu/Teepo themes, and `--open-wiki`.
- **`[Whelp]`** Domain glossary (`GLOSSARY.md`), Companion Wiki & ROM table docs (`docs/companion-wiki.md`, `docs/rom-tables.md`), ADRs (`docs/adr/0001-*`, `docs/adr/0002-*`), modernized `README.md`, and zero-ROM `unittest` suite.

### Fixed

- **`[Whelp]`** Upstream PS1 ROM fixes: `LevelObject` stat-growth nibble packing, join-level `relevel_stats()` off-by-two math, `BaseStatsObject` cleanup, prologue character (`Teepo`/`Whelp`) protection, and Redump Track 2 `.cue` preservation.

[Unreleased]: https://github.com/dpsullivan/accursed_brood/compare/v1.3.0...HEAD
[1.3.0]: https://github.com/dpsullivan/accursed_brood/releases/tag/v1.3.0
[1.2.0]: https://github.com/dpsullivan/accursed_brood/releases/tag/v1.2.0
[1.1.0]: https://github.com/dpsullivan/accursed_brood/releases/tag/v1.1.0
[1.0.0]: https://github.com/dpsullivan/accursed_brood/releases/tag/v1.0.0
