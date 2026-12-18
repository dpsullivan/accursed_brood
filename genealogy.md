# Genealogy — Dragon Form Capability Tracks

This document is the living capability ledger for **Accursed Brood**, organized by five Breath of Fire III **Dragon Form tracks**.

- **Baseline:** Forked from abyssonym's *Breath of Fire 3 "The Vast and the Violent"* (`v3.0`).
- **Active version:** [`genepool/version.py`](genepool/version.py) (`VERSION`).
- **Chronological release history:** [`CHANGELOG.md`](CHANGELOG.md).

| Track | Scope |
| --- | --- |
| **Whelp** | Infrastructure, ROM bug fixes, table reverse-engineering, tooling, docs, and tests |
| **Dragon** | Core randomizer systems (`genepool`, classes, masters, genes, guardrails, presets, rewards) |
| **Behemoth** | Companion Wiki (`wiki.html`, `wiki/`) and PS1 data/sprite extraction |
| **Hybrid** | New mutation modes and experimental mechanics beyond core table shuffles |
| **Kaiser** | Prepackaged multi-system overhaul presets and fundamental game rebalances |

---

## Whelp

*Basic infrastructure, PS1 ROM correctness fixes, reverse-engineering documentation, tooling, and automated testing.*

- **Upstream PS1 ROM Bug Fixes (`v1.0.0`):** Fixed upstream `LevelObject` stat-growth nibble packing, join-level `relevel_stats()` off-by-two math, `BaseStatsObject` cleanup, prologue character (`Teepo`/`Whelp`) protection, and Redump Track 2 `.cue` preservation.
- **ROM Table & Domain Documentation (`v1.0.0`, `v1.1.0`):** Documented verified US PS1 ROM table layouts, offsets, and bitmasks (`docs/rom-tables.md`), updated `tables/struct_ability.txt` and `genepool/inspect_rom.py`, established canonical terminology (`GLOSSARY.md`), and recorded Companion Wiki architecture decisions (`docs/companion-wiki.md`, `docs/adr/`).
- **Zero-ROM Stdlib Test Suite (`v1.0.0`–`v1.2.0`):** Built a pure-stdlib `unittest` suite under `tests/` covering growth compilation, join normalization, curated master kits, dragon genes, presets, options, guardrails, Companion Wiki exports, ability text decoding, sprite decoding, and version/doc sync.
- **Versioning & Contributor Workflow (`v1.2.0`):** Established `genepool/version.py` as the single source of truth for 3-part SemVer `VERSION`, introduced `CHANGELOG.md` and Dragon Form track tagging, and documented architecture invariants and PR checklists in `AGENTS.md`.
- **GitHub Actions CI & Golden Seed Determinism (`v1.3.0`):** Added `.github/workflows/test.yml` (Python 3.8 & 3.12 zero-ROM CI) and `tests/test_determinism.py` SHA-256 golden snapshots for `genepool` pipelines to verify seed compatibility across patch releases.

---

## Dragon

*Core randomizer engines, structured options, progression pacing, and safety guardrails.*

- **Structured Randomness, Presets & Share Strings (`v1.0.0`):** Added curated `standard`, `fiesta`, and `chaos` presets (`data/presets.json`), a `--flag` CLI option layer (`defaults < preset < code < CLI`), and copyable Share Strings for exact seed reproduction.
- **Curated Class Modes & Lv 1–99 Growth Compiler (`v1.0.0`):** Built the `genepool` class engine supporting 12 handcrafted **Archetypes** (`--class-mode archetypes`) and intact **Vanilla Role Swap** (`--class-mode roleswap`), with Lv 1–99 stat/spell compilation, join-level stat normalization, and aligned equipment permissions.
- **Curated Master Kits (`v1.0.0`):** Replaced scattershot Master rolls with thematically coherent Master Kits (`--master-kits`, `data/masters.json`) that respect PS1 menu text byte budgets (no `???` truncation), guarantee `Backhand` access, and avoid collisions with character level-up skills.
- **Progression-Tiered Dragon Genes (`v1.0.0`):** Added Early/Mid/Late tiered gene shuffling (`tiered`), controlled cross-tier surprises (`tiered_bleed`, keeping core early elements available and `Failure` out of Early), and unrestricted shuffling (`flat`).
- **Anti-Softlock Guardrails (`v1.0.0`):** Enabled three data-driven safety pillars by default — **Crash Blacklist** (`--crash-guard`), **Encounter Tier Clamping** (`--tier-clamp`), and **Weapon Accessibility** (`--weapon-guard`) — with full intervention reporting in spoiler logs and Seed Manifests.
- **Pacing & Reward Multipliers (`v1.0.0`):** Added safe uint16-clamped battle EXP (`--exp-mult`), Zenny (`--zenny-mult`), and item drop-rate exponent (`--drop-mult`) scaling, plus flag-string shortcuts (`exp2x`, `zenny2x`, `turbo10x`, etc.).
- **Progression-Tiered Shops, Chests & Loot (`v1.3.0`):** Added data-driven Early/Mid/Late shop and chest tiering (`genepool/loot.py`, `data/loot_tiers.json`, `--loot-mode flat|tiered|tiered_bleed`) running before `--weapon-guard`, preserving Faerie Village escalation, `Flame Chrysm`, and `uint8`-clamped Zenny chests.
- **First-Class QoL Flags & Non-Interactive Patch Control (`v1.3.0`):** Promoted `--fast-text`, `--fast-faeries`, `--blue-mage`, `--fountain-pen`, and `--equip-anything` into `RunOptions`, presets, Share Strings, and Companion Wiki Run telemetry, with non-interactive `.option` patch filtering in `genepool/qol.py` keeping `randomtools/` unmodified.

---

## Behemoth

*Companion Wiki frontend, Seed Manifest / Vanilla Baseline contracts, and direct PS1 ROM asset extraction.*

- **Zero-Server `file://` Companion Wiki (`v1.0.0`):** Added automatic per-run **Seed Manifest** export and per-ROM **Vanilla Baseline** caching (`genepool/companion_wiki.py`, `SCHEMA_VERSION = 1`) powering a zero-dependency `file://` SPA (`wiki.html`, `wiki/`) with multi-run switching, Spoiler Overview, 10 compendium categories with vanilla diffs, Slide-Over Inspector Drawer & Full-Page dossiers, `Ctrl+K` Command Palette, per-Run Checklist (`localStorage` + JSON backup), Ryu/Teepo themes, and `--open-wiki`.
- **Three-Layer Ability Decoding & Diff UI (`v1.1.0`):** Upgraded Companion Wiki abilities (`ABILITIES_SCHEMA_VERSION = 3`) with **Layer 1** verbatim in-game help text from `BIN/ETC/FIRST.EMI` (`genepool/bof3_text.py`), **Layer 2** full 20-byte `AbilityObject` field decoding (`power`, all 9 elements including `Death`, targeting, usability, learn tier, flags), and **Layer 3** validated PS1 MIPS battle-code mechanics (`data/ability_mechanics.json`) rendered in upgraded Ability cards, Inspector Drawers, and side-by-side diffs.
- **PSX Monster Battle Sprites & Animations (`v1.2.0`):** Added pure-stdlib extraction of PSX enemy battle sprites and multi-frame animations (`genepool/bof3_sprites.py`, `SPRITES_SCHEMA_VERSION = 1`) with per-ROM PNG sprite-sheet caching under `output/sprites/<rom_version>/` and animated sprite playback in the Companion Wiki Bestiary, Inspector Drawer, and Full-Page dossiers.
- **Interactive Dragon Form Matrix, Item Help Text & Party Sprites (`v1.4.0`):** Added the `#/genes` Form Matrix (`#/dragon-forms` alias, `data/dragon_forms.json`) wired live to `#/checklist` with `Infinity` and craftability filters; extracted `FIRST.EMI` item/equipment help text (`ITEMS_SCHEMA_VERSION = 2`); and added PS1 party battle sprite extraction across all 6 party members / 9 Child & Adult forms (`SPRITES_SCHEMA_VERSION = 2`) from `BIN/BPLCHAR/BPLD*.EMI`.

---

## Hybrid

*New mutation modes and experimental mechanics beyond core table shuffles.*

- **Dual-Class / Spliced Archetypes (`v1.4.0`):** Added `--class-mode hybrid` (`hybridclasses` / `dualclass`) splicing unique Primary (65%) and distinct Secondary (35%) archetypes per character with equipment union, interleaved `<= 10`-per-bucket spellbooks, caster AP/INT viability floors, nibble-bounded growth compilation, and Companion Wiki `Primary / Secondary` dual-class badges.
- **VRAM-Safe Guarded Enemy Formations (`v1.4.0`):** Added `--formation-mode vanilla|remix|wild` (`genepool/formations.py`) shuffling non-boss encounter packs and appearance weights strictly inside each `AREAxxx.EMI`'s local `available_enemies` VRAM roster with Early/Mid/Late pack-size caps and prologue/boss/rate-0 protections.

---

## Kaiser

*Prepackaged sets of mutations representing cohesive modes or fundamental game rebalances.*

- *Planned track — no releases yet.* Reserved for curated, multi-system overhaul modes and full-game rebalances built atop `genepool` presets and mutation primitives.
