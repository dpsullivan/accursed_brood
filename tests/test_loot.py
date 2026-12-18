"""Zero-ROM unit tests for progression-tiered shops, chests, and loot (--loot-mode)."""

from __future__ import annotations

import random
import unittest
from dataclasses import dataclass, field
from typing import Any, Dict, List

from genepool.guardrails import (
    enforce_weapon_accessibility,
    load_encounter_tiers,
    load_weapon_accessibility_config,
)
from genepool.loot import (
    LootItemEntry,
    assign_tiered_chests,
    assign_tiered_shops,
    build_item_catalog,
    clamp_zenny_index,
    classify_item_tier,
    format_loot_spoiler,
    known_chest_area_codes,
    load_loot_tiers,
    resolve_area_tier,
)
from genepool.schema import CHARACTER_INDEX


@dataclass
class _StubItem:
    index: int
    name: str
    item_type: int
    price: int
    power: int = 0
    equipability: int = 0
    intershuffle_valid: bool = True
    old_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.old_data:
            self.old_data = {
                "price": self.price,
                "power": self.power,
                "equipability": self.equipability,
            }

    @property
    def old_name(self) -> str:
        return self.name

    def get_bit(self, char_key: str) -> bool:
        return bool(self.equipability & (1 << CHARACTER_INDEX[char_key]))


class _StubShop:
    def __init__(self, index: int, name: str, items: List[_StubItem]) -> None:
        self.index = index
        self.name = name
        self._old_items = list(items)
        self._items = list(items)

    @property
    def old_items(self) -> List[_StubItem]:
        return list(self._old_items)

    @property
    def items(self) -> List[_StubItem]:
        return list(self._items)

    def set_items(self, items: List[_StubItem]) -> None:
        self._items = list(items)


@dataclass
class _StubChest:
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


def _build_synthetic_loot_world() -> Dict[str, Any]:
    items = [
        _StubItem(0, "Nothing", 0, 0),
        _StubItem(1, "Healing Herb", 0, 10),
        _StubItem(2, "Antidote", 0, 12),
        _StubItem(3, "Eye Drops", 0, 20),
        _StubItem(4, "Vitamin", 0, 50),
        _StubItem(5, "Panacea", 0, 100),
        _StubItem(6, "Skill Ink", 0, 100),
        _StubItem(7, "Ammonia", 0, 200),
        _StubItem(8, "MultiVitamin", 0, 300),
        _StubItem(9, "Life Shard", 0, 200),
        _StubItem(10, "Protein", 0, 200),
        _StubItem(11, "Wisdom Fruit", 0, 1000),
        _StubItem(12, "Moon Tears", 0, 1000),
        _StubItem(13, "Flower Jewel", 0, 10000),
        _StubItem(78, "Part A", 0, 4000, intershuffle_valid=False),
    ]
    weapons = [
        _StubItem(0, "Nothing", 1, 0),
        _StubItem(1, "Dagger", 1, 50, power=4, equipability=0x11),
        _StubItem(2, "BallockKnife", 1, 100, power=6, equipability=0x11),
        _StubItem(3, "Bronze Sword", 1, 240, power=8, equipability=0x01),
        _StubItem(4, "Broad Sword", 1, 600, power=15, equipability=0x01),
        _StubItem(31, "Mace", 1, 400, power=12, equipability=0x02),
        _StubItem(32, "Magician Rod", 1, 780, power=20, equipability=0x02),
        _StubItem(41, "Spear", 1, 750, power=16, equipability=0x04),
        _StubItem(55, "Claws", 1, 200, power=6, equipability=0x40),
        _StubItem(70, "Ammo", 1, 500, power=58, equipability=0x20),
        # Mid weapons
        _StubItem(9, "Flare Sword", 1, 3200, power=38, equipability=0x01),
        _StubItem(10, "FeatherSword", 1, 5200, power=48, equipability=0x01),
        _StubItem(35, "Ruby Scepter", 1, 3200, power=43, equipability=0x02),
        _StubItem(44, "Rood Spear", 1, 2900, power=41, equipability=0x04),
        _StubItem(58, "Flame Talons", 1, 3300, power=25, equipability=0x40),
        _StubItem(65, "ThievesKnife", 1, 3200, power=36, equipability=0x11),
        _StubItem(71, "Flame Chrysm", 1, 500, power=50, equipability=0x20),
        _StubItem(73, "ShotgunShell", 1, 2200, power=78, equipability=0x20),
        _StubItem(76, "Flash Shells", 1, 5300, power=96, equipability=0x20),
        # Late weapons
        _StubItem(19, "Holy Avenger", 1, 40000, power=110, equipability=0x01),
        _StubItem(20, "Royal Sword", 1, 55000, power=125, equipability=0x01),
        _StubItem(25, "GooKingSword", 1, 65000, power=160, equipability=0x01),
        _StubItem(40, "Ouroboros", 1, 22000, power=95, equipability=0x02),
        _StubItem(64, "Dragonfang", 1, 22000, power=100, equipability=0x40),
    ]
    armors = [
        _StubItem(0, "Nothing", 2, 0),
        _StubItem(2, "LeatherArmor", 2, 180, power=8, equipability=0x77),
        _StubItem(4, "Ranger Garb", 2, 520, power=14, equipability=0x77),
        _StubItem(12, "Silver Mail", 2, 3900, power=30, equipability=0x77),
        _StubItem(16, "BlizzardMail", 2, 6800, power=42, equipability=0x77),
        _StubItem(28, "Royal Armor", 2, 18000, power=70, equipability=0x77),
        _StubItem(32, "Dragon Armor", 2, 42000, power=90, equipability=0x77),
    ]
    accessories = [
        _StubItem(0, "Nothing", 3, 0),
        _StubItem(1, "Bandana", 3, 30, equipability=0x77),
        _StubItem(10, "Talisman", 3, 500, equipability=0x77),
        _StubItem(20, "Wisdom Ring", 3, 3000, equipability=0x77),
        _StubItem(25, "Ring of Fire", 3, 5000, equipability=0x77),
        _StubItem(35, "Spirit Ring", 3, 50000, equipability=0x77),
        _StubItem(36, "Ivory Charm", 3, 50000, equipability=0x77),
    ]
    return {
        "items": items,
        "weapons": weapons,
        "armors": armors,
        "accessories": accessories,
    }


class TestLootConfigAndClassification(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_loot_tiers()
        self.et = load_encounter_tiers()

    def test_all_40_shops_and_all_chest_areas_are_mapped(self) -> None:
        self.assertEqual(set(self.cfg.shop_tiers.keys()), set(range(40)))
        for idx, spec in self.cfg.shop_tiers.items():
            self.assertIn(spec.tier, ("early", "mid", "late", "special"), f"Shop {idx}")

        chest_areas = known_chest_area_codes()
        self.assertGreater(len(chest_areas), 70)
        for area in sorted(chest_areas):
            tier = resolve_area_tier(area, self.cfg, self.et)
            self.assertIn(tier, ("early", "mid", "late"), f"Area {area:03d}")

    def test_item_classification_rules_and_overrides(self) -> None:
        # Excluded cases
        self.assertEqual(classify_item_tier(0, 0, "Nothing", 0, self.cfg), "excluded")
        self.assertEqual(classify_item_tier(4, 15, "Fountain Pen", 0, self.cfg), "excluded")
        self.assertEqual(classify_item_tier(0, 78, "Part A", 4000, self.cfg), "excluded")
        self.assertEqual(
            classify_item_tier(0, 10, "Shaly Seed", 0, self.cfg), "excluded"
        )
        # Early / Mid / Late explicit overrides & thresholds
        self.assertEqual(classify_item_tier(0, 6, "Skill Ink", 100, self.cfg), "early")
        self.assertEqual(classify_item_tier(0, 9, "Life Shard", 200, self.cfg), "mid")
        self.assertEqual(classify_item_tier(0, 11, "Wisdom Fruit", 1000, self.cfg), "late")
        self.assertEqual(classify_item_tier(1, 25, "GooKingSword", 65000, self.cfg), "late")
        self.assertEqual(classify_item_tier(3, 35, "Spirit Ring", 50000, self.cfg), "late")
        self.assertEqual(classify_item_tier(1, 3, "Bronze Sword", 240, self.cfg), "early")
        self.assertEqual(classify_item_tier(1, 9, "Flare Sword", 3200, self.cfg), "mid")
        self.assertEqual(classify_item_tier(2, 12, "Silver Mail", 3900, self.cfg), "mid")
        self.assertEqual(classify_item_tier(3, 20, "Wisdom Ring", 3000, self.cfg), "mid")

    def test_zenny_index_clamping_stays_within_uint8(self) -> None:
        self.assertEqual(clamp_zenny_index(0, min_zenny=40, max_zenny=1200), 1)
        self.assertEqual(clamp_zenny_index(10200, min_zenny=2400, max_zenny=10200), 255)
        self.assertEqual(clamp_zenny_index(99999, min_zenny=2400, max_zenny=10200), 255)


class TestTieredShopsAndChests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_loot_tiers()
        self.et = load_encounter_tiers()
        self.world = _build_synthetic_loot_world()
        self.catalog = build_item_catalog(
            self.world["items"],
            self.world["weapons"],
            self.world["armors"],
            self.world["accessories"],
            self.cfg,
        )
        self.tier_by_key = {e.key: e.tier for e in self.catalog}

    def _make_sample_shops(self) -> List[_StubShop]:
        w_by_id = {w.index: w for w in self.world["weapons"]}
        a_by_id = {a.index: a for a in self.world["armors"]}
        c_by_id = {c.index: c for c in self.world["accessories"]}
        i_by_id = {i.index: i for i in self.world["items"]}

        bread = _StubItem(99, "Bread", 0, 20)
        return [
            _StubShop(0, "MCNEIL WEAPON", [w_by_id[1], w_by_id[3], a_by_id[2], c_by_id[1]]),
            _StubShop(1, "MCNEIL ITEM", [i_by_id[1], i_by_id[2], i_by_id[3], i_by_id[4]]),
            _StubShop(2, "WYNDIA WEAPON", [w_by_id[3], w_by_id[4], w_by_id[31]]),
            _StubShop(6, "GENMEL WEAPON", [w_by_id[1], w_by_id[41], w_by_id[55]]),
            _StubShop(10, "ARENA WEAPON", [w_by_id[3], w_by_id[4]]),
            _StubShop(13, "RHAPALA WEAPON", [w_by_id[71], w_by_id[9], w_by_id[44], a_by_id[12]]),
            _StubShop(15, "URKAN TAPA WEAPON", [w_by_id[10], w_by_id[35], w_by_id[58]]),
            _StubShop(
                17,
                "FAERIE WEAPON SPEED",
                [w_by_id[1], w_by_id[3], w_by_id[4], w_by_id[31], w_by_id[9], w_by_id[10], w_by_id[35], w_by_id[44], w_by_id[19], w_by_id[20], w_by_id[25]],
            ),
            _StubShop(23, "SYN CITY WEAPON", [w_by_id[65], w_by_id[73], w_by_id[76]]),
            _StubShop(25, "JUNK TOWN WEAPON", [w_by_id[9], w_by_id[58], a_by_id[16]]),
            _StubShop(29, "KOMBINAT WEAPON", [w_by_id[19], w_by_id[20], w_by_id[40], a_by_id[28]]),
            _StubShop(35, "PARCH WEAPON", [w_by_id[44], c_by_id[20]]),
            _StubShop(38, "WYNDIA BREAD", [bread, bread, bread]),
        ]

    def _make_sample_chests(self) -> List[_StubChest]:
        return [
            _StubChest(0, "BIN/WORLD00/AREA005.EMI", 1, 0, 6),  # Early Skill Ink
            _StubChest(1, "BIN/WORLD00/AREA005.EMI", 2, 0xFF, 5),  # memory=2 (Thinkwell/Fountain Pen slot)
            _StubChest(2, "BIN/WORLD00/AREA022.EMI", 3, 1, 2),  # Early weapon chest
            _StubChest(3, "BIN/WORLD00/AREA022.EMI", 4, 0xFF, 5),  # Early zenny chest
            _StubChest(4, "BIN/WORLD02/AREA103.EMI", 5, 1, 58),  # Mid weapon chest
            _StubChest(5, "BIN/WORLD02/AREA103.EMI", 6, 0xFF, 20),  # Mid zenny chest
            _StubChest(6, "BIN/WORLD04/AREA170.EMI", 7, 2, 32),  # Late armor chest
            _StubChest(7, "BIN/WORLD04/AREA170.EMI", 8, 0xFF, 200),  # Late zenny chest
            _StubChest(8, "BIN/WORLD00/AREA022.EMI", 9, 4, 1),  # Key Item chest (always protected)
            _StubChest(9, "BIN/WORLD00/AREA022.EMI", 3, 1, 2, is_canonical=False),  # Dupe chest
        ]

    def test_strict_tiered_mode_zero_late_in_early_across_60_seeds(self) -> None:
        for seed in range(60):
            rng = random.Random(1000 + seed)
            shops = self._make_sample_shops()
            chests = self._make_sample_chests()

            s_rep = assign_tiered_shops(shops, self.catalog, rng, mode="tiered", config=self.cfg)
            c_rep = assign_tiered_chests(
                chests,
                self.catalog,
                rng,
                mode="tiered",
                config=self.cfg,
                encounter_tiers=self.et,
                protected_memories=frozenset({2}),
            )
            self.assertEqual(s_rep.bleed_events, [])
            self.assertEqual(c_rep.bleed_events, [])

            by_shop = {s.index: s for s in shops}
            # Early shops contain ONLY early-tier items and no duplicates
            for sidx in (0, 1, 2, 6, 10):
                keys = [(it.item_type, it.index) for it in by_shop[sidx].items]
                self.assertEqual(len(keys), len(set(keys)), f"Duplicate in shop {sidx}")
                for k in keys:
                    self.assertEqual(self.tier_by_key[k], "early", f"Shop {sidx} leaked {k}")

            # Protected Flame Chrysm preserved in Rhapala (13), Wyndia Bread (38) untouched
            self.assertIn((1, 71), [(it.item_type, it.index) for it in by_shop[13].items])
            self.assertEqual([it.name for it in by_shop[38].items], ["Bread", "Bread", "Bread"])

            # Faerie shop slots 0..3 stay early
            faerie_items = by_shop[17].items
            for it in faerie_items[:4]:
                self.assertEqual(self.tier_by_key[(it.item_type, it.index)], "early")

            # Early chests never roll mid/late items; memory=2 & key-item chest untouched; zenny 1..255
            for ch in chests:
                if not ch.is_canonical:
                    continue
                if ch.memory == 2:
                    self.assertEqual((ch.item_type, ch.item_index), (0xFF, 5))
                elif ch.index == 8:
                    self.assertEqual((ch.item_type, ch.item_index), (4, 1))
                elif ch.item_type == 0xFF:
                    self.assertTrue(1 <= ch.item_index <= 255)
                    area = 22 if ch.index == 3 else (103 if ch.index == 5 else 170)
                    tier = resolve_area_tier(area, self.cfg, self.et)
                    lo_z, hi_z = self.cfg.zenny_tier_bounds[tier]
                    self.assertTrue(lo_z <= ch.item_index * 40 <= hi_z)
                elif ch.index in (0, 2):
                    self.assertEqual(self.tier_by_key[(ch.item_type, ch.item_index)], "early")

    def test_tiered_bleed_never_puts_late_in_early_and_bounds_early_bleed(self) -> None:
        saw_bleed = False
        for seed in range(60):
            rng = random.Random(2000 + seed)
            shops = self._make_sample_shops()
            chests = self._make_sample_chests()

            s_rep = assign_tiered_shops(
                shops, self.catalog, rng, mode="tiered_bleed", config=self.cfg
            )
            c_rep = assign_tiered_chests(
                chests,
                self.catalog,
                rng,
                mode="tiered_bleed",
                config=self.cfg,
                encounter_tiers=self.et,
            )
            if s_rep.bleed_events or c_rep.bleed_events:
                saw_bleed = True

            by_shop = {s.index: s for s in shops}
            for sidx in (0, 1, 2, 6, 10):
                non_early = 0
                for it in by_shop[sidx].items:
                    t = self.tier_by_key[(it.item_type, it.index)]
                    self.assertNotEqual(t, "late", f"Late item leaked into Early shop {sidx}")
                    if t == "mid":
                        non_early += 1
                self.assertLessEqual(non_early, 1, f"Early shop {sidx} exceeded 1 bleed item")

            for ch in chests:
                if ch.is_canonical and ch.index in (0, 2) and ch.item_type != 0xFF:
                    self.assertNotEqual(
                        self.tier_by_key[(ch.item_type, ch.item_index)],
                        "late",
                    )

        self.assertTrue(saw_bleed, "Expected at least one bleed surprise across 60 seeds")

    def test_weapon_guard_runs_after_tiered_shops_and_preserves_11_slot_cap(self) -> None:
        weapon_cfg = load_weapon_accessibility_config()
        shops = self._make_sample_shops()
        rng = random.Random(424242)
        assign_tiered_shops(shops, self.catalog, rng, mode="tiered", config=self.cfg)

        # Run weapon accessibility guardrail AFTER tiered shop randomization
        enforce_weapon_accessibility(
            shops,
            self.world["weapons"],
            config=weapon_cfg,
        )
        for s in shops:
            self.assertLessEqual(len(s.items), 11)

        by_shop = {s.index: s for s in shops}
        early_ids = {
            it.index
            for sidx in weapon_cfg.early_shops
            if sidx in by_shop
            for it in by_shop[sidx].items
            if it.item_type == 1
        }
        mid_ids = {
            it.index
            for sidx in weapon_cfg.mid_shops
            if sidx in by_shop
            for it in by_shop[sidx].items
            if it.item_type == 1
        }
        # Every weapon category has an accessible Early & Mid weapon
        for cat, tiers in weapon_cfg.weapon_tiers.items():
            self.assertTrue(
                early_ids & set(tiers["early"]),
                f"Missing early weapon for {cat} after tiered shops + weapon guard",
            )
            self.assertTrue(
                mid_ids & set(tiers["mid"]),
                f"Missing mid weapon for {cat} after tiered shops + weapon guard",
            )

        spoiler = format_loot_spoiler(
            assign_tiered_shops(shops, self.catalog, random.Random(7), mode="tiered_bleed", config=self.cfg)
        )
        self.assertIn("Loot Mode: tiered_bleed", spoiler)


if __name__ == "__main__":
    unittest.main()
