"""Zero-ROM invariants and fuzz tests for VRAM-safe enemy formations."""

from __future__ import annotations

import random as stdlib_random
import unittest
from dataclasses import dataclass, field
from typing import List

from genepool.formations import (
    EMPTY_FORMATION_SLOT,
    FORMATION_SLOT_COUNT,
    PROTECTED_FORMATION_AREAS,
    apply_guarded_formations,
    format_formations_spoiler,
)
from genepool.guardrails import load_encounter_tiers


@dataclass
class _MockMonster:
    index: int
    name: str
    hp: int = 100
    is_boss: bool = False
    old_data: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.old_data:
            self.old_data = {"hp": self.hp}


@dataclass
class _MockFormation:
    filename: str
    monster_indexes: List[int]
    appearance_rate: int
    available_enemies: List[_MockMonster]
    old_data: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.monster_indexes = list(self.monster_indexes)
        self.old_data = {
            "monster_indexes": list(self.monster_indexes),
            "appearance_rate": self.appearance_rate,
        }

    def easymodo_cleanup(self) -> None:
        self.appearance_rate = 0
        if self.old_data["appearance_rate"] != 0:
            self.monster_indexes = [EMPTY_FORMATION_SLOT] * FORMATION_SLOT_COUNT


def _build_fixture_formations() -> List[_MockFormation]:
    early_pool = [
        _MockMonster(0, "Eye Goo", hp=18),
        _MockMonster(1, "Magician", hp=26),
        _MockMonster(2, "Puff", hp=32),
        _MockMonster(3, "BossNue", hp=350, is_boss=True),
    ]
    mid_pool = [
        _MockMonster(0, "Lizard", hp=180),
        _MockMonster(1, "Bolt", hp=210),
        _MockMonster(2, "Reaper", hp=260),
        _MockMonster(3, "Balio", hp=1500),  # protected encounter by name
    ]
    late_pool = [
        _MockMonster(0, "D.Knight", hp=900),
        _MockMonster(1, "ArchMage", hp=760),
        _MockMonster(2, "berserker_sentinel", hp=65535),  # max HP sentinel
    ]
    single_pool = [
        _MockMonster(0, "LonelySlime", hp=40),
        _MockMonster(1, "Nue", hp=300, is_boss=True),
    ]
    prologue_pool = [
        _MockMonster(0, "Worker", hp=30),
        _MockMonster(1, "Guard", hp=40),
    ]

    return [
        # Mutable Early active formation (AREA022 = Mt. Glaus, early tier)
        _MockFormation("AREA022.EMI", [0, 1, 255, 255, 255, 255, 255, 255], 40, early_pool),
        # Unused / scripted formation (appearance_rate == 0) in AREA022
        _MockFormation("AREA022.EMI", [3, 255, 255, 255, 255, 255, 255, 255], 0, early_pool),
        # Mid active formation (AREA086 = Bolt area -> fallback mid)
        _MockFormation("AREA086.EMI", [0, 1, 2, 255, 255, 255, 255, 255], 32, mid_pool),
        # Protected Balio formation even if rate > 0
        _MockFormation("AREA086.EMI", [3, 0, 255, 255, 255, 255, 255, 255], 20, mid_pool),
        # Late active formation (AREA170 = Myria Station) with max HP sentinel in pool
        _MockFormation("AREA170.EMI", [0, 1, 1, 255, 255, 255, 255, 255], 28, late_pool),
        # Only 1 eligible non-boss enemy -> must skip
        _MockFormation("AREA023.EMI", [0, 255, 255, 255, 255, 255, 255, 255], 24, single_pool),
        # Protected Dauna Mine prologue area 004 -> must skip
        _MockFormation("AREA004.EMI", [0, 1, 255, 255, 255, 255, 255, 255], 24, prologue_pool),
    ]


class GuardedFormationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tiers = load_encounter_tiers()

    def test_vanilla_mode_is_pure_noop(self) -> None:
        forms = _build_fixture_formations()
        before = [(list(f.monster_indexes), f.appearance_rate) for f in forms]
        report = apply_guarded_formations(
            forms, mode="vanilla", rng=stdlib_random.Random(1), tiers_config=self.tiers
        )
        self.assertEqual(report.remixed, 0)
        after = [(list(f.monster_indexes), f.appearance_rate) for f in forms]
        self.assertEqual(before, after)

    def test_100_seed_fuzz_vram_bounds_protections_and_tier_caps(self) -> None:
        for mode, early_cap, late_cap in (("remix", 4, 6), ("wild", 5, 8)):
            for seed in range(100):
                forms = _build_fixture_formations()
                rng = stdlib_random.Random(50_000 + seed)
                report = apply_guarded_formations(
                    forms, mode=mode, rng=rng, tiers_config=self.tiers
                )
                self.assertEqual(report.remixed, 3)

                # Index 1 (rate == 0) untouched
                self.assertEqual(forms[1].appearance_rate, 0)
                self.assertEqual(forms[1].monster_indexes, [3, 255, 255, 255, 255, 255, 255, 255])

                # Index 3 (Balio protected monster) untouched
                self.assertEqual(forms[3].monster_indexes, [3, 0, 255, 255, 255, 255, 255, 255])
                self.assertEqual(forms[3].appearance_rate, 20)

                # Index 5 (<= 1 eligible enemy) untouched
                self.assertEqual(forms[5].monster_indexes, [0, 255, 255, 255, 255, 255, 255, 255])

                # Index 6 (protected prologue area) untouched
                self.assertIn(4, PROTECTED_FORMATION_AREAS)
                self.assertEqual(forms[6].monster_indexes, [0, 1, 255, 255, 255, 255, 255, 255])

                # Mutated early (idx 0), mid (idx 2), late (idx 4) stay VRAM-safe & tier-capped
                for idx, cap in ((0, early_cap), (2, late_cap), (4, late_cap)):
                    f = forms[idx]
                    self.assertEqual(len(f.monster_indexes), FORMATION_SLOT_COUNT)
                    self.assertGreaterEqual(f.appearance_rate, 1)
                    self.assertLessEqual(f.appearance_rate, 255)
                    active = [slot for slot in f.monster_indexes if slot != EMPTY_FORMATION_SLOT]
                    self.assertTrue(1 <= len(active) <= cap)
                    # Clean right-padding with 0xFF
                    self.assertEqual(
                        f.monster_indexes,
                        active + [EMPTY_FORMATION_SLOT] * (FORMATION_SLOT_COUNT - len(active)),
                    )
                    for slot in active:
                        self.assertTrue(0 <= slot < len(f.available_enemies))
                        mon = f.available_enemies[slot]
                        self.assertFalse(mon.is_boss)
                        self.assertLess(mon.old_data["hp"], 65535)
                        self.assertNotEqual(mon.name, "Balio")

    def test_easymodo_cleanup_and_determinism(self) -> None:
        f1 = _build_fixture_formations()
        f2 = _build_fixture_formations()
        r1 = apply_guarded_formations(
            f1, mode="remix", rng=stdlib_random.Random(424242), tiers_config=self.tiers
        )
        r2 = apply_guarded_formations(
            f2, mode="remix", rng=stdlib_random.Random(424242), tiers_config=self.tiers
        )
        self.assertEqual(r1.to_dict(), r2.to_dict())
        for a, b in zip(f1, f2):
            self.assertEqual(a.monster_indexes, b.monster_indexes)
            self.assertEqual(a.appearance_rate, b.appearance_rate)

        spoiler = format_formations_spoiler(r1)
        self.assertIn("FORMATION MODE: REMIX", spoiler)

        for form in f1:
            form.easymodo_cleanup()
            self.assertEqual(form.appearance_rate, 0)
            if form.old_data["appearance_rate"] != 0:
                self.assertEqual(form.monster_indexes, [EMPTY_FORMATION_SLOT] * FORMATION_SLOT_COUNT)


if __name__ == "__main__":
    unittest.main()
