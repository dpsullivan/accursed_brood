"""Zero-ROM Golden Seed Determinism regression tests for ``genepool``.

Golden Hash Maintenance Policy
==============================
- **NEVER** update ``GOLDEN_HASHES`` during a ``PATCH`` (``X.Y.Z``) bugfix or
  Companion Wiki-only PR unless fixing a genuine broken output. Keeping hashes
  stable proves seed compatibility across patch releases.
- **EXPECTED** to update (with explanation in the PR summary) when a ``MINOR``
  (``X.Y.0``) or ``MAJOR`` (``X.0.0``) feature intentionally alters option
  schemas, presets, or RNG draws.
- Regenerate hashes cleanly after intentional changes with:

      python tests/test_determinism.py --update-golden
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from genepool.class_assigner import (
    VanillaCharacterSnapshot,
    assign_archetypes,
    assign_hybrid_archetypes,
    assign_vanilla_role_swap,
)
from genepool.companion_wiki import compute_run_id
from genepool.formations import apply_guarded_formations
from genepool.genes import assign_dragon_genes, load_dragon_genes_config
from genepool.growth_compiler import LevelRow
from genepool.guardrails import (
    apply_monster_tier_clamps,
    enforce_weapon_accessibility,
    load_encounter_tiers,
    load_weapon_accessibility_config,
)
from genepool.loot import (
    assign_tiered_chests,
    assign_tiered_shops,
    build_item_catalog,
    load_loot_tiers,
)
from genepool.masters import assign_master_kits, load_master_kits
from genepool.options import extract_cli_options, resolve_options
from genepool.presets import format_share_string, load_presets
from genepool.schema import (
    CHARACTER_INDEX,
    PLAYABLE_CHARACTERS,
    STATS,
    VANILLA_JOIN_LEVELS,
    load_classes,
    load_equipment_categories,
)

# Pinned synthetic version for Run ID determinism so routine PATCH version bumps
# in genepool/version.py do not cause false-positive hash drift.
FIXTURE_VERSION = "1.3.0"
FIXTURE_ROM_VERSION = "BOF3_1.1"

GOLDEN_HASHES: Dict[str, str] = {
    "archetypes": "4ff061d3d70229ca8fb7b0ea340ef2a9bc474c53c403af36688bde295785da13",
    "roleswap": "f5d9d9ed2998645ae8640322c9eba681befcf9b9febedea41a64883abf1ab2a8",
    "hybrid_classes": "f5816ba782fa8bdf4f736cc1817b801ea7b4cd9e842c0513a2a52e91a4692f70",
    "master_kits": "285a45a7d03b8fc0c8cb0fb887dcbc0ffa57c1ce8c167279197895e7b472ea00",
    "dragon_genes": "39d12b022996d6ef5038b07667d7d15cac1d4f8f37bdafced8c00bf83a506d14",
    "guardrails": "57f7d4e2f20ba5531846bf0562db9e782e1447886cc4180af7b134b0cbdde2d3",
    "tiered_loot": "eae552386a945b1a118ab8edf3a28ab96d801df6cb9987131aa3cd73fc6baf60",
    "formations": "4a8316ab67cbc6b196fd734508b649ecd8c43b485503a772251c1d97acf36cc5",
    "options_share_run_id": "0f2f2e07e4101ce64556dc1607253d1dd24484d99029e6e06f6c545b7bce8cf9",
}


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _sha256_canonical(payload: Any) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Deterministic payload builders (pure stdlib, zero ROM, isolated RNG)
# ---------------------------------------------------------------------------


def _build_archetypes_payload() -> Dict[str, Any]:
    equip_catalog = load_equipment_categories()
    classes = load_classes(equipment_catalog=equip_catalog)
    out: Dict[str, Any] = {}
    for seed in (424242, 1337):
        assignments = assign_archetypes(classes, equip_catalog, random.Random(seed))
        seed_data: Dict[str, Any] = {}
        for char_key in PLAYABLE_CHARACTERS:
            a = assignments[char_key]
            seed_data[char_key] = {
                "class_id": a.compiled.definition.id,
                "join_level": a.join_level,
                "normalized_start": {
                    "stats": dict(a.normalized_start.stats),
                    "spells": {
                        cat: list(ids)
                        for cat, ids in sorted(a.normalized_start.starting_spells.items())
                    },
                },
                "totals_lv40": dict(a.compiled.totals_lv40),
                "totals_lv99": dict(a.compiled.totals_lv99),
                "rows": [
                    [r.level, r.hp, r.ap, r.pwr, r.dfn, r.agi, r.intel, r.ability]
                    for r in a.compiled.rows
                ],
            }
        out[str(seed)] = seed_data
    return out


def _build_roleswap_payload() -> Dict[str, Any]:
    snapshots: Dict[str, VanillaCharacterSnapshot] = {}
    for idx, char_key in enumerate(PLAYABLE_CHARACTERS):
        rows: List[LevelRow] = [
            LevelRow(level=1, hp=0, ap=0, pwr=0, dfn=0, agi=0, intel=0, ability=0x46 + idx)
        ]
        for lv in range(2, 100):
            ab = (0x5B + idx) if lv in (4, 12, 24) else 0
            rows.append(
                LevelRow(
                    level=lv,
                    hp=3 + (idx % 3),
                    ap=2 + ((idx + lv) % 2),
                    pwr=1 + ((idx + lv) % 3),
                    dfn=1 + (idx % 2),
                    agi=1 + (lv % 2),
                    intel=1 + ((idx * 2 + lv) % 3),
                    ability=ab,
                )
            )
        base_lv1 = {stat: 10 + idx * 2 for stat in STATS}
        snapshots[char_key] = VanillaCharacterSnapshot(
            char_key=char_key,
            join_level=VANILLA_JOIN_LEVELS[char_key],
            base_lv1=base_lv1,
            rows=tuple(rows),
            resistances=tuple([2] * 8 + [5]),
            combat_rates={
                "surprise_chance": 10 + idx,
                "reprisal_chance": 12 + idx,
                "critical_chance": 8 + idx,
                "evasion": 15 + idx,
                "accuracy": 90 + idx,
            },
            spell_categories={
                0x46 + idx: "healing",
                0x5B + idx: "attack",
            },
        )

    assignments = assign_vanilla_role_swap(snapshots, random.Random(424242))
    return {
        char_key: {
            "donor_key": a.donor_key,
            "join_level": a.join_level,
            "normalized_start": {
                "stats": dict(a.normalized_start.stats),
                "spells": {
                    cat: list(ids)
                    for cat, ids in sorted(a.normalized_start.starting_spells.items())
                },
            },
            "totals_lv40": dict(a.totals_lv40),
            "totals_lv99": dict(a.totals_lv99),
        }
        for char_key, a in assignments.items()
    }


def _build_master_kits_payload() -> List[Dict[str, Any]]:
    cfg = load_master_kits()
    assignments = assign_master_kits(
        cfg,
        random.Random(424242),
        banned_skill_ids=frozenset({0x5B, 0x5E, 0x61}),
    )
    return [
        {
            "master_index": a.master.index,
            "master_name": a.master.name,
            "kit_id": a.kit.id if a.kit is not None else None,
            "stats": dict(a.stats),
            "skills": [[s.level, s.skill_id, s.name] for s in a.skills],
        }
        for a in assignments
    ]


def _build_dragon_genes_payload() -> Dict[str, List[List[int]]]:
    cfg = load_dragon_genes_config()
    return {
        mode: [
            [a.location.index, a.assigned_gene.id]
            for a in assign_dragon_genes(cfg, random.Random(424242), mode=mode)
        ]
        for mode in ("tiered", "tiered_bleed", "flat")
    }


@dataclass
class _DetMonster:
    index: int
    name: str
    filename: str
    is_boss: bool
    hp: int
    ap: int
    pwr: int
    dfn: int
    agi: int
    intel: int
    resistances: List[int]
    old_data: Dict[str, Any] = field(default_factory=dict)

    @property
    def int(self) -> int:
        return self.intel

    @int.setter
    def int(self, val: int) -> None:
        self.intel = val


@dataclass
class _DetItem:
    index: int
    name: str
    item_type: int
    price: int
    power: int = 0
    equipability: int = 0
    old_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.old_data:
            self.old_data = {
                "price": self.price,
                "power": self.power,
                "equipability": self.equipability,
            }

    def get_bit(self, char_key: str) -> bool:
        return bool(self.equipability & (1 << CHARACTER_INDEX[char_key]))


class _DetShop:
    def __init__(self, index: int, name: str, items: List[_DetItem]) -> None:
        self.index = index
        self.name = name
        self._items = list(items)

    @property
    def items(self) -> List[_DetItem]:
        return list(self._items)

    def set_items(self, items: List[_DetItem]) -> None:
        self._items = list(items)


def _build_guardrails_payload() -> Dict[str, Any]:
    tiers_cfg = load_encounter_tiers()
    weapon_cfg = load_weapon_accessibility_config()

    nue = _DetMonster(
        index=10,
        name="Nue",
        filename="BIN/WORLD00/AREA022.EMI",
        is_boss=True,
        hp=900,
        ap=200,
        pwr=120,
        dfn=80,
        agi=60,
        intel=45,
        resistances=[6, 6, 6, 6, 6, 6, 6, 6, 7],
        old_data={
            "hp": 140,
            "ap": 30,
            "pwr": 24,
            "dfn": 18,
            "agi": 14,
            "int": 2,
            "resistances": [2, 2, 2, 2, 2, 2, 2, 2, 7],
        },
    )
    tier_iv = apply_monster_tier_clamps(nue, area_codes=[22], config=tiers_cfg)

    equip_map = {
        "ryu": ["spears"],
        "nina": ["cannons"],
        "garr": ["claws"],
        "rei": ["staves"],
        "momo": ["daggers"],
        "peco": ["swords"],
    }
    raw_weapons = [
        (1, "Dagger", "daggers", 4, 50),
        (2, "BallockKnife", "daggers", 6, 100),
        (65, "ThievesKnife", "daggers", 36, 3200),
        (3, "Bronze Sword", "swords", 8, 240),
        (4, "Broad Sword", "swords", 15, 600),
        (9, "Flare Sword", "swords", 38, 3200),
        (31, "Mace", "staves", 12, 400),
        (32, "Magician Rod", "staves", 20, 780),
        (33, "QuarterStaff", "staves", 28, 1100),
        (41, "Spear", "spears", 16, 750),
        (42, "Long Spear", "spears", 24, 1000),
        (43, "Halberd", "spears", 33, 2100),
        (55, "Claws", "claws", 6, 200),
        (56, "Rippers", "claws", 10, 600),
        (58, "Flame Talons", "claws", 25, 3300),
        (70, "Ammo", "cannons", 58, 500),
        (71, "Flame Chrysm", "cannons", 50, 500),
        (73, "ShotgunShell", "cannons", 78, 2200),
    ]
    weapons = [_DetItem(0, "Nothing", 1, 0)]
    for wid, name, cat, pwr, price in raw_weapons:
        mask = 0
        for char_key, cats in equip_map.items():
            if cat in cats:
                mask |= 1 << CHARACTER_INDEX[char_key]
        weapons.append(_DetItem(wid, name, 1, price, power=pwr, equipability=mask))
    w_by_id = {w.index: w for w in weapons}
    herb = _DetItem(1, "Healing Herb", 0, 10)
    shops = [
        _DetShop(0, "MCNEIL WEAPON", [herb]),
        _DetShop(2, "WYNDIA WEAPON", []),
        _DetShop(6, "GENMEL WEAPON", [herb]),
        _DetShop(10, "ARENA WEAPON", []),
        _DetShop(13, "RHAPALA WEAPON", [w_by_id[71]]),
        _DetShop(15, "URKAN TAPA WEAPON", [herb]),
        _DetShop(23, "SYN CITY WEAPON", []),
        _DetShop(25, "JUNK TOWN WEAPON", []),
        _DetShop(35, "PARCH WEAPON", []),
    ]
    weapon_ivs = enforce_weapon_accessibility(shops, weapons, config=weapon_cfg)

    return {
        "monster": {
            "hp": nue.hp,
            "ap": nue.ap,
            "pwr": nue.pwr,
            "dfn": nue.dfn,
            "agi": nue.agi,
            "int": nue.intel,
            "resistances": list(nue.resistances),
        },
        "tier_iv": (
            [tier_iv.pillar, tier_iv.subject, tier_iv.detail] if tier_iv else None
        ),
        "shops": [
            {
                "index": s.index,
                "items": [[it.item_type, it.index, it.price] for it in s.items],
            }
            for s in shops
        ],
        "weapon_ivs": [[iv.pillar, iv.subject, iv.detail] for iv in weapon_ivs],
    }


def _build_options_share_run_id_payload() -> Dict[str, Any]:
    presets = load_presets()
    out: Dict[str, Any] = {}
    for preset_id in ("standard", "fiesta", "chaos"):
        cli_opts, _ = extract_cli_options(
            ["randomizer.py", "rom.bin", "--preset", preset_id, "--seed", "424242"],
            presets=presets,
        )
        opts = resolve_options(cli_opts, [], presets=presets)
        spec = presets[preset_id]
        share = format_share_string(
            opts,
            flags=spec.flags,
            seed=424242,
            random_degree=spec.random_degree,
            difficulty=spec.difficulty,
            presets=presets,
        )
        run_id = compute_run_id(
            seed=424242,
            version=FIXTURE_VERSION,
            rom_version=FIXTURE_ROM_VERSION,
            flags=spec.flags,
            options=opts,
            random_degree=spec.random_degree,
            difficulty=spec.difficulty,
            activated_codes=[],
        )
        out[preset_id] = {
            "share": share,
            "run_id": run_id,
            "class_mode": opts.class_mode,
            "master_kits": opts.master_kits,
            "gene_mode": opts.gene_mode,
            "loot_mode": opts.loot_mode,
            "formation_mode": opts.formation_mode,
            "exp_mult": opts.exp_mult,
            "zenny_mult": opts.zenny_mult,
            "drop_mult": opts.drop_mult,
            "crash_guard": opts.crash_guard,
            "tier_clamp": opts.tier_clamp,
            "weapon_guard": opts.weapon_guard,
            "fast_text": opts.fast_text,
            "fast_faeries": opts.fast_faeries,
            "blue_mage": opts.blue_mage,
            "fountain_pen": opts.fountain_pen,
            "equip_anything": opts.equip_anything,
        }
    return out


@dataclass
class _DetChest:
    index: int
    filename: str
    memory: int
    item_type: int
    item_index: int
    is_canonical: bool = True
    old_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.old_data:
            self.old_data = {
                "memory": self.memory,
                "item_type": self.item_type,
                "item_index": self.item_index,
            }


def _build_tiered_loot_payload() -> Dict[str, Any]:
    cfg = load_loot_tiers()
    et = load_encounter_tiers()
    items = [
        _DetItem(0, "Nothing", 0, 0),
        _DetItem(1, "Healing Herb", 0, 10),
        _DetItem(5, "Panacea", 0, 100),
        _DetItem(6, "Skill Ink", 0, 100),
        _DetItem(9, "Life Shard", 0, 200),
        _DetItem(11, "Wisdom Fruit", 0, 1000),
    ]
    weapons = [
        _DetItem(0, "Nothing", 1, 0),
        _DetItem(1, "Dagger", 1, 50, power=4, equipability=0x11),
        _DetItem(3, "Bronze Sword", 1, 240, power=8, equipability=0x01),
        _DetItem(9, "Flare Sword", 1, 3200, power=38, equipability=0x01),
        _DetItem(44, "Rood Spear", 1, 2900, power=41, equipability=0x04),
        _DetItem(19, "Holy Avenger", 1, 40000, power=110, equipability=0x01),
    ]
    armors = [
        _DetItem(0, "Nothing", 2, 0),
        _DetItem(2, "LeatherArmor", 2, 180, power=8, equipability=0x77),
        _DetItem(12, "Silver Mail", 2, 3900, power=30, equipability=0x77),
        _DetItem(28, "Royal Armor", 2, 18000, power=70, equipability=0x77),
    ]
    accessories = [
        _DetItem(0, "Nothing", 3, 0),
        _DetItem(1, "Bandana", 3, 30, equipability=0x77),
        _DetItem(20, "Wisdom Ring", 3, 3000, equipability=0x77),
        _DetItem(35, "Spirit Ring", 3, 50000, equipability=0x77),
    ]
    catalog = build_item_catalog(items, weapons, armors, accessories, cfg)
    out: Dict[str, Any] = {}
    for mode in ("tiered", "tiered_bleed"):
        rng = random.Random(424242)
        shops = [
            _DetShop(0, "MCNEIL WEAPON", [weapons[1], armors[1], accessories[1]]),
            _DetShop(13, "RHAPALA WEAPON", [weapons[3], weapons[4], armors[2]]),
            _DetShop(29, "KOMBINAT WEAPON", [weapons[5], armors[3]]),
        ]
        for s in shops:
            s.old_items = list(s.items)
        chests = [
            _DetChest(0, "BIN/WORLD00/AREA022.EMI", 1, 1, 1),
            _DetChest(1, "BIN/WORLD00/AREA022.EMI", 2, 0xFF, 5),
            _DetChest(2, "BIN/WORLD02/AREA103.EMI", 3, 0xFF, 20),
            _DetChest(3, "BIN/WORLD04/AREA170.EMI", 4, 2, 28),
        ]
        s_rep = assign_tiered_shops(shops, catalog, rng, mode=mode, config=cfg)
        c_rep = assign_tiered_chests(
            chests,
            catalog,
            rng,
            mode=mode,
            config=cfg,
            encounter_tiers=et,
            protected_memories=frozenset({2}),
        )
        out[mode] = {
            "shops": [
                {"index": s.index, "items": [[it.item_type, it.index] for it in s.items]}
                for s in shops
            ],
            "chests": [
                {"index": c.index, "item_type": c.item_type, "item_index": c.item_index}
                for c in chests
            ],
            "bleed_events": [
                [ev.kind, ev.location, ev.rolled_tier, ev.item_name, ev.item_tier]
                for ev in (s_rep.bleed_events + c_rep.bleed_events)
            ],
        }
    return out


@dataclass
class _DetFormation:
    filename: str
    monster_indexes: List[int]
    appearance_rate: int
    available_enemies: List[_DetMonster]
    old_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.monster_indexes = list(self.monster_indexes)
        self.old_data = {
            "monster_indexes": list(self.monster_indexes),
            "appearance_rate": self.appearance_rate,
        }


def _build_hybrid_classes_payload() -> Dict[str, Any]:
    equip_catalog = load_equipment_categories()
    classes = load_classes(equipment_catalog=equip_catalog)
    out: Dict[str, Any] = {}
    for seed in (424242, 1337):
        assignments = assign_hybrid_archetypes(classes, equip_catalog, random.Random(seed))
        seed_data: Dict[str, Any] = {}
        for char_key in PLAYABLE_CHARACTERS:
            a = assignments[char_key]
            seed_data[char_key] = {
                "class_id": a.compiled.definition.id,
                "primary_id": a.primary_id,
                "secondary_id": a.secondary_id,
                "join_level": a.join_level,
                "normalized_start": {
                    "stats": dict(a.normalized_start.stats),
                    "starting_spells": {
                        k: list(v)
                        for k, v in a.normalized_start.starting_spells.items()
                    },
                },
                "totals_lv40": dict(a.compiled.totals_lv40),
                "totals_lv99": dict(a.compiled.totals_lv99),
                "grades_lv40": dict(a.compiled.grades_lv40),
                "lv40_rows": [
                    [r.level, r.hp, r.ap, r.pwr, r.dfn, r.agi, r.intel, r.ability]
                    for r in a.compiled.rows[:40]
                ],
            }
        out[str(seed)] = seed_data
    return out


def _build_formations_payload() -> Dict[str, Any]:
    tiers = load_encounter_tiers()

    def _m(idx: int, fn: str, name: str, hp: int, is_boss: bool = False) -> _DetMonster:
        return _DetMonster(
            index=idx,
            name=name,
            filename=fn,
            is_boss=is_boss,
            hp=hp,
            ap=10,
            pwr=10,
            dfn=8,
            agi=8,
            intel=6,
            resistances=[3] * 9,
            old_data={"hp": hp},
        )

    early_pool = [
        _m(0, "AREA022.EMI", "Eye Goo", 18),
        _m(1, "AREA022.EMI", "Magician", 26),
        _m(2, "AREA022.EMI", "Puff", 32),
        _m(3, "AREA022.EMI", "Nue", 350, is_boss=True),
    ]
    mid_pool = [
        _m(0, "AREA086.EMI", "Lizard", 180),
        _m(1, "AREA086.EMI", "Bolt", 210),
        _m(2, "AREA086.EMI", "Reaper", 260),
        _m(3, "AREA086.EMI", "Balio", 1500),
    ]
    out: Dict[str, Any] = {}
    for mode in ("remix", "wild"):
        forms = [
            _DetFormation("AREA022.EMI", [0, 1, 255, 255, 255, 255, 255, 255], 40, early_pool),
            _DetFormation("AREA022.EMI", [3, 255, 255, 255, 255, 255, 255, 255], 0, early_pool),
            _DetFormation("AREA086.EMI", [0, 1, 2, 255, 255, 255, 255, 255], 32, mid_pool),
            _DetFormation("AREA086.EMI", [3, 0, 255, 255, 255, 255, 255, 255], 20, mid_pool),
        ]
        rep = apply_guarded_formations(
            forms, mode=mode, rng=random.Random(424242), tiers_config=tiers
        )
        out[mode] = {
            "report": rep.to_dict(),
            "formations": [
                {
                    "filename": f.filename,
                    "rate": f.appearance_rate,
                    "indexes": list(f.monster_indexes),
                }
                for f in forms
            ],
        }
    return out


BUILDERS = {
    "archetypes": _build_archetypes_payload,
    "roleswap": _build_roleswap_payload,
    "hybrid_classes": _build_hybrid_classes_payload,
    "master_kits": _build_master_kits_payload,
    "dragon_genes": _build_dragon_genes_payload,
    "guardrails": _build_guardrails_payload,
    "tiered_loot": _build_tiered_loot_payload,
    "formations": _build_formations_payload,
    "options_share_run_id": _build_options_share_run_id_payload,
}


class TestGoldenSeedDeterminism(unittest.TestCase):
    def _assert_golden(self, key: str) -> None:
        payload = BUILDERS[key]()
        actual_hash = _sha256_canonical(payload)
        expected_hash = GOLDEN_HASHES[key]
        if actual_hash != expected_hash:
            snippet = _canonical_json(payload)[:600]
            self.fail(
                f"Golden seed determinism mismatch for '{key}':\n"
                f"  expected: {expected_hash}\n"
                f"  actual:   {actual_hash}\n"
                f"  payload:  {snippet}..."
            )

    def test_archetypes_determinism(self) -> None:
        self._assert_golden("archetypes")

    def test_roleswap_determinism(self) -> None:
        self._assert_golden("roleswap")

    def test_hybrid_classes_determinism(self) -> None:
        self._assert_golden("hybrid_classes")

    def test_master_kits_determinism(self) -> None:
        self._assert_golden("master_kits")

    def test_dragon_genes_determinism(self) -> None:
        self._assert_golden("dragon_genes")

    def test_guardrails_determinism(self) -> None:
        self._assert_golden("guardrails")

    def test_tiered_loot_determinism(self) -> None:
        self._assert_golden("tiered_loot")

    def test_formations_determinism(self) -> None:
        self._assert_golden("formations")

    def test_options_share_strings_and_run_ids_determinism(self) -> None:
        self._assert_golden("options_share_run_id")


def _print_golden_hashes() -> None:
    computed = {key: _sha256_canonical(builder()) for key, builder in BUILDERS.items()}
    print("GOLDEN_HASHES = {")
    for key, digest in computed.items():
        print(f'    "{key}": "{digest}",')
    print("}")


if __name__ == "__main__":
    if "--update-golden" in sys.argv:
        _print_golden_hashes()
    else:
        unittest.main()
