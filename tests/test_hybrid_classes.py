"""Zero-ROM fuzz and contract tests for Hybrid Dual-Class archetypes."""

from __future__ import annotations

import random as stdlib_random
import unittest

from genepool.class_assigner import (
    CASTER_FLOOR_SPELLS,
    CASTER_MIN_AP_GROWTH,
    CASTER_MIN_BASE_AP,
    CASTER_MIN_BASE_INT,
    CASTER_MIN_INT_GROWTH,
    assign_hybrid_archetypes,
    format_hybrid_spoiler,
    splice_archetypes,
)
from genepool.schema import (
    MAX_SPELLS_PER_CATEGORY,
    PLAYABLE_CHARACTERS,
    SKILL_CATEGORIES,
    STATS,
    load_classes,
    load_equipment_categories,
)


class HybridClassesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.equip_catalog = load_equipment_categories()
        cls.classes = load_classes(equipment_catalog=cls.equip_catalog)
        cls.by_id = {c.id: c for c in cls.classes}

    def test_100_seed_fuzz_invariants(self) -> None:
        for seed in range(100):
            rng = stdlib_random.Random(10_000 + seed)
            assignments = assign_hybrid_archetypes(self.classes, self.equip_catalog, rng)
            self.assertEqual(set(assignments.keys()), set(PLAYABLE_CHARACTERS))

            primary_ids = set()
            secondary_ids = set()
            for char_key, a in assignments.items():
                self.assertIsNotNone(a.primary_id)
                self.assertIsNotNone(a.secondary_id)
                self.assertNotEqual(
                    a.primary_id,
                    a.secondary_id,
                    f"seed {seed} char {char_key} matched primary & secondary",
                )
                primary_ids.add(a.primary_id)
                secondary_ids.add(a.secondary_id)

                defn = a.compiled.definition
                prim = self.by_id[a.primary_id]
                sec = self.by_id[a.secondary_id]
                self.assertEqual(defn.curve, prim.curve)
                self.assertIn("/", defn.name)

                # Equipment union preserved
                self.assertEqual(
                    set(defn.weapons),
                    set(prim.weapons) | set(sec.weapons),
                )
                self.assertEqual(
                    set(defn.equipment),
                    set(prim.equipment) | set(sec.equipment),
                )

                # PS1 LevelObject hardware nibble/byte bounds across all 99 rows
                self.assertEqual(len(a.compiled.rows), 99)
                for row in a.compiled.rows:
                    self.assertTrue(0 <= row.hp <= 255)
                    self.assertTrue(0 <= row.ap <= 255)
                    self.assertTrue(0 <= row.pwr <= 15)
                    self.assertTrue(0 <= row.dfn <= 15)
                    self.assertTrue(0 <= row.agi <= 15)
                    self.assertTrue(0 <= row.intel <= 15)

                # Zero duplicate spells, zero duplicate levels, and <= 10 per bucket
                levels_seen = set()
                skills_seen = set()
                full_buckets = {cat: 0 for cat in SKILL_CATEGORIES}
                for sp in defn.spells:
                    self.assertNotIn(sp.level, levels_seen, f"seed {seed} duplicate Lv{sp.level}")
                    self.assertNotIn(sp.skill, skills_seen, f"seed {seed} duplicate spell {sp.skill}")
                    self.assertTrue(1 <= sp.level <= 99)
                    levels_seen.add(sp.level)
                    skills_seen.add(sp.skill)
                    full_buckets[sp.category] += 1
                for cat, cnt in full_buckets.items():
                    self.assertLessEqual(cnt, MAX_SPELLS_PER_CATEGORY)
                for cat, start_ids in a.normalized_start.starting_spells.items():
                    self.assertLessEqual(len(start_ids), MAX_SPELLS_PER_CATEGORY)

                # Caster AP / INT viability guardrail whenever class learns magic
                if any(sp.skill in CASTER_FLOOR_SPELLS for sp in defn.spells):
                    self.assertGreaterEqual(defn.base_lv1["ap"], CASTER_MIN_BASE_AP)
                    self.assertGreaterEqual(defn.base_lv1["int"], CASTER_MIN_BASE_INT)
                    self.assertGreaterEqual(defn.growth_per_level["ap"], CASTER_MIN_AP_GROWTH)
                    self.assertGreaterEqual(defn.growth_per_level["int"], CASTER_MIN_INT_GROWTH)

            self.assertEqual(len(primary_ids), len(PLAYABLE_CHARACTERS))
            self.assertEqual(len(secondary_ids), len(PLAYABLE_CHARACTERS))

    def test_vanguard_elementalist_caster_floor_and_blend(self) -> None:
        vanguard = self.by_id["vanguard"]
        elementalist = self.by_id["elementalist"]
        spliced = splice_archetypes(vanguard, elementalist, join_level=13)
        self.assertEqual(spliced.id, "vanguard__elementalist")
        self.assertEqual(spliced.name, "Vanguard / Elementalist")
        self.assertEqual(spliced.curve, vanguard.curve)
        self.assertGreaterEqual(spliced.growth_per_level["ap"], CASTER_MIN_AP_GROWTH)
        self.assertGreaterEqual(spliced.growth_per_level["int"], CASTER_MIN_INT_GROWTH)
        self.assertGreaterEqual(spliced.base_lv1["ap"], CASTER_MIN_BASE_AP)
        self.assertGreaterEqual(spliced.base_lv1["int"], CASTER_MIN_BASE_INT)
        for stat in STATS:
            if stat not in ("ap", "int"):
                expected = round(
                    0.65 * vanguard.base_lv1[stat] + 0.35 * elementalist.base_lv1[stat]
                )
                self.assertEqual(spliced.base_lv1[stat], expected)

    def test_determinism_and_spoiler_formatting(self) -> None:
        a1 = assign_hybrid_archetypes(self.classes, self.equip_catalog, stdlib_random.Random(424242))
        a2 = assign_hybrid_archetypes(self.classes, self.equip_catalog, stdlib_random.Random(424242))
        for char_key in PLAYABLE_CHARACTERS:
            self.assertEqual(a1[char_key].compiled.definition.id, a2[char_key].compiled.definition.id)
            self.assertEqual(a1[char_key].compiled.rows, a2[char_key].compiled.rows)
        spoiler = format_hybrid_spoiler(a1)
        self.assertIn("CLASS MODE: HYBRID DUAL-CLASS", spoiler)
        self.assertIn("Parents  :", spoiler)
        self.assertIn("Lv40 Est :", spoiler)


if __name__ == "__main__":
    unittest.main()
