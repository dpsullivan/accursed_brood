"""VRAM-safe, area-scoped enemy formation shuffling for Breath of Fire III."""

from __future__ import annotations

import random as stdlib_random
from dataclasses import dataclass, field
from typing import Any, FrozenSet, List, Optional, Sequence, Tuple

from .guardrails import (
    EncounterTiersConfig,
    extract_area_code,
    load_encounter_tiers,
)

VALID_FORMATION_MODES: Tuple[str, ...] = ("vanilla", "remix", "wild")
EMPTY_FORMATION_SLOT = 0xFF
FORMATION_SLOT_COUNT = 8

# Dauna Mine prologue / intro / whelp areas (002, 004, 024) and Balio & Sunder
# Cedar Woods scripted ambush (011). Area 003 (Cedar Woods spring) is normal combat.
PROTECTED_FORMATION_AREAS: FrozenSet[int] = frozenset({2, 4, 11, 24})

_TIER_PACK_CAPS = {
    "remix": {"early": 4, "mid": 6, "late": 6},
    "wild": {"early": 5, "mid": 8, "late": 8},
}

_RATE_JITTER = {
    "remix": (0.75, 1.25),
    "wild": (0.50, 1.50),
}


@dataclass
class FormationReport:
    """Summary metrics produced by :func:`apply_guarded_formations`."""

    mode: str = "vanilla"
    inspected: int = 0
    remixed: int = 0
    skipped_rate_zero: int = 0
    skipped_protected_area: int = 0
    skipped_boss_or_protected: int = 0
    skipped_small_pool: int = 0
    areas_remixed: List[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "inspected": self.inspected,
            "remixed": self.remixed,
            "skipped_rate_zero": self.skipped_rate_zero,
            "skipped_protected_area": self.skipped_protected_area,
            "skipped_boss_or_protected": self.skipped_boss_or_protected,
            "skipped_small_pool": self.skipped_small_pool,
            "areas_remixed": len(self.areas_remixed),
        }


def _resolve_area_tier(area_code: Optional[int], config: EncounterTiersConfig) -> str:
    if area_code is not None:
        for tier_name in config.tier_order:
            if area_code in config.tiers[tier_name].area_codes:
                return tier_name
        if area_code <= 68:
            return "early"
        if area_code <= 136:
            return "mid"
    return "late"


def _is_monster_protected(
    monster: Any,
    *,
    area_code: Optional[int],
    config: EncounterTiersConfig,
) -> bool:
    is_boss = bool(getattr(monster, "is_boss", False))
    old_data = getattr(monster, "old_data", None)
    if isinstance(old_data, dict) and "hp" in old_data:
        old_hp = int(old_data["hp"])
    else:
        old_hp = int(getattr(monster, "hp", 0))
    if old_hp >= 65535 or old_hp >= config.max_hp_sentinel_threshold:
        return True
    name = str(getattr(monster, "name", "")).strip()
    if is_boss:
        return True
    if any(name in spec.boss_names for spec in config.tiers.values()):
        return True
    area_codes = (area_code,) if area_code is not None else ()
    _, reason = config.classify_monster(
        name, is_boss=False, old_hp=old_hp, area_codes=area_codes
    )
    return reason is not None


def apply_guarded_formations(
    formations: Sequence[Any],
    *,
    mode: str = "vanilla",
    rng: Optional[stdlib_random.Random] = None,
    tiers_config: Optional[EncounterTiersConfig] = None,
    protected_areas: FrozenSet[int] = PROTECTED_FORMATION_AREAS,
) -> FormationReport:
    """Safely remix enemy formations strictly within each AREAxxx.EMI's local pool."""
    norm_mode = str(mode or "vanilla").strip().lower()
    if norm_mode not in VALID_FORMATION_MODES:
        raise ValueError(
            f"formation_mode must be one of {VALID_FORMATION_MODES}, got {mode!r}."
        )

    report = FormationReport(mode=norm_mode)
    if norm_mode == "vanilla":
        report.inspected = len(formations)
        return report

    if rng is None:
        rng = stdlib_random.Random(0)
    config = tiers_config if tiers_config is not None else load_encounter_tiers()
    areas_seen = set()

    for form in formations:
        report.inspected += 1
        old_data = getattr(form, "old_data", None)
        vanilla_rate = (
            int(old_data["appearance_rate"])
            if isinstance(old_data, dict) and "appearance_rate" in old_data
            else int(getattr(form, "appearance_rate", 0))
        )
        if vanilla_rate <= 0:
            report.skipped_rate_zero += 1
            continue

        area_code = extract_area_code(getattr(form, "filename", None))
        if area_code is not None and area_code in protected_areas:
            report.skipped_protected_area += 1
            continue

        raw_indexes = (
            list(old_data["monster_indexes"])
            if isinstance(old_data, dict) and "monster_indexes" in old_data
            else list(getattr(form, "monster_indexes", []))
        )
        available = list(getattr(form, "available_enemies", []))

        active_slots = [idx for idx in raw_indexes if idx != EMPTY_FORMATION_SLOT]
        if not active_slots:
            report.skipped_rate_zero += 1
            continue

        has_protected_slot = False
        for idx in active_slots:
            if not (0 <= idx < len(available)):
                has_protected_slot = True
                break
            if _is_monster_protected(available[idx], area_code=area_code, config=config):
                has_protected_slot = True
                break
        if has_protected_slot:
            report.skipped_boss_or_protected += 1
            continue

        eligible_indices = [
            idx
            for idx, mon in enumerate(available)
            if not _is_monster_protected(mon, area_code=area_code, config=config)
        ]
        if len(eligible_indices) <= 1:
            report.skipped_small_pool += 1
            continue

        area_tier = _resolve_area_tier(area_code, config)
        tier_cap = _TIER_PACK_CAPS[norm_mode].get(area_tier, 6)
        vanilla_count = len(active_slots)

        if norm_mode == "remix":
            hi = max(1, min(tier_cap, vanilla_count + 1))
            lo = min(hi, max(1, vanilla_count - 1))
            target_count = rng.randint(lo, hi)
            distinct_cap = min(len(eligible_indices), rng.randint(1, min(3, len(eligible_indices))))
            pack_species = rng.sample(eligible_indices, distinct_cap)
        else:
            target_count = rng.randint(1, max(1, min(FORMATION_SLOT_COUNT, tier_cap)))
            pack_species = eligible_indices

        chosen_slots = [rng.choice(pack_species) for _ in range(target_count)]
        new_indexes = chosen_slots + [EMPTY_FORMATION_SLOT] * (
            FORMATION_SLOT_COUNT - len(chosen_slots)
        )

        lo_mult, hi_mult = _RATE_JITTER[norm_mode]
        new_rate = max(
            1, min(255, int(round(vanilla_rate * rng.uniform(lo_mult, hi_mult))))
        )

        form.monster_indexes = new_indexes
        form.appearance_rate = new_rate
        report.remixed += 1
        if area_code is not None:
            areas_seen.add(area_code)

    report.areas_remixed = sorted(areas_seen)
    return report


def format_formations_spoiler(report: Optional[FormationReport]) -> str:
    """Format a compact formation summary section for spoilers."""
    if report is None or report.mode == "vanilla":
        return "FORMATION MODE: VANILLA (unchanged)"
    lines = [
        f"FORMATION MODE: {report.mode.upper()} (VRAM-safe within-area pool)",
        f"  Inspected: {report.inspected} | Remixed: {report.remixed} across {len(report.areas_remixed)} areas",
        (
            "  Protected/Skipped: "
            f"rate_0={report.skipped_rate_zero}, "
            f"protected_area={report.skipped_protected_area}, "
            f"boss_or_protected={report.skipped_boss_or_protected}, "
            f"small_pool={report.skipped_small_pool}"
        ),
    ]
    return "\n".join(lines)
