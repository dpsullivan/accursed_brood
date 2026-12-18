"""Class assignment modes for Accursed Brood (Vanilla Role Swap, Premade Archetypes & Hybrid)."""

from __future__ import annotations

import random as stdlib_random
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .growth_compiler import (
    CompiledClass,
    LevelRow,
    NormalizedStart,
    compile_class,
    grade_totals_lv40,
    normalize_for_join_level,
)
from .schema import (
    LEVELUP_SPELL_CATALOG,
    MAX_SPELLS_PER_CATEGORY,
    PLAYABLE_CHARACTERS,
    SKILL_CATEGORIES,
    STAT_MAX_GAIN,
    STATS,
    VANILLA_JOIN_LEVELS,
    ClassDefinition,
    EquipmentCatalog,
    SpellLearn,
)

CLASS_MODES: Tuple[str, ...] = ("vanilla_swap", "archetypes", "hybrid")

# Spells that require AP/INT investment so physical + caster hybrids remain playable.
_FREE_OR_MARTIAL_SKILLS = frozenset({"Gambit", "Pilfer", "Identify", "Foretell", "Leech Power"})
CASTER_FLOOR_SPELLS = frozenset(
    skill for skill in LEVELUP_SPELL_CATALOG if skill not in _FREE_OR_MARTIAL_SKILLS
)
CASTER_MIN_AP_GROWTH = 1.6
CASTER_MIN_INT_GROWTH = 1.5
CASTER_MIN_BASE_AP = 10
CASTER_MIN_BASE_INT = 10


@dataclass(frozen=True)
class VanillaCharacterSnapshot:
    """Captured vanilla character kit for intact Vanilla Role Swap."""

    char_key: str  # e.g. "ryu", "nina", ...
    join_level: int
    base_lv1: Dict[str, int]
    rows: Tuple[LevelRow, ...]  # length 99
    resistances: Tuple[int, ...]  # length 9
    combat_rates: Dict[str, int]  # surprise/reprisal/critical/evasion/accuracy
    spell_categories: Dict[int, str]  # ability_id -> category name

    def totals_at(self, level: int) -> Dict[str, int]:
        return {
            stat: self.base_lv1[stat]
            + sum(self.rows[k].stat(stat) for k in range(1, level))
            for stat in STATS
        }


@dataclass(frozen=True)
class ArchetypeAssignment:
    """Compiled assignment of a curated ``ClassDefinition`` to a party member."""

    char_key: str
    join_level: int
    compiled: CompiledClass
    normalized_start: NormalizedStart
    allowed_weapon_ids: Tuple[int, ...]
    allowed_armor_ids: Tuple[int, ...]
    allowed_accessory_ids: Tuple[int, ...]
    primary_id: Optional[str] = None
    secondary_id: Optional[str] = None
    primary_name: Optional[str] = None
    secondary_name: Optional[str] = None


@dataclass(frozen=True)
class VanillaSwapAssignment:
    """Assignment of a vanilla donor kit to a recipient party member."""

    char_key: str
    donor_key: str
    join_level: int
    rows: Tuple[LevelRow, ...]
    normalized_start: NormalizedStart
    resistances: Tuple[int, ...]
    combat_rates: Dict[str, int]
    totals_lv1: Dict[str, int]
    totals_lv40: Dict[str, int]
    totals_lv99: Dict[str, int]
    grades_lv40: Dict[str, str]


def _deranged_permutation(
    items: Sequence[str],
    rng: stdlib_random.Random,
    *,
    allow_identity: bool = False,
) -> List[str]:
    """Return a deterministic permutation of ``items`` (derangement by default)."""
    pool = list(items)
    if len(pool) <= 1 or allow_identity:
        rng.shuffle(pool)
        return pool

    for _ in range(1000):
        rng.shuffle(pool)
        if all(a != b for a, b in zip(items, pool)):
            return pool

    # Fallback guaranteed cyclic shift
    return pool[1:] + pool[:1]


def assign_vanilla_role_swap(
    snapshots: Mapping[str, VanillaCharacterSnapshot],
    rng: stdlib_random.Random,
    *,
    allow_identity: bool = False,
) -> Dict[str, VanillaSwapAssignment]:
    """Shuffle intact vanilla kits among the 6 permanent party members.

    Each recipient's starting stats and starting spells are normalized to the
    recipient's own vanilla join level ``L`` using the donor's 1..99 growth
    table (zero drift).
    """
    missing = [c for c in PLAYABLE_CHARACTERS if c not in snapshots]
    if missing:
        raise ValueError(f"Missing vanilla snapshots for: {missing}")

    donors = _deranged_permutation(
        PLAYABLE_CHARACTERS, rng, allow_identity=allow_identity
    )
    assignments: Dict[str, VanillaSwapAssignment] = {}

    for recipient_key, donor_key in zip(PLAYABLE_CHARACTERS, donors):
        recipient_snap = snapshots[recipient_key]
        donor_snap = snapshots[donor_key]
        join_level = recipient_snap.join_level

        start_stats = donor_snap.totals_at(join_level)
        buckets: Dict[str, List[int]] = {cat: [] for cat in SKILL_CATEGORIES}
        for row in donor_snap.rows[:join_level]:
            if row.ability > 0:
                cat = donor_snap.spell_categories.get(row.ability, "attack")
                if row.ability not in buckets[cat]:
                    if len(buckets[cat]) >= MAX_SPELLS_PER_CATEGORY:
                        raise ValueError(
                            f"Donor {donor_key!r} exceeds {MAX_SPELLS_PER_CATEGORY} spells "
                            f"in bucket {cat!r} by Lv {join_level}."
                        )
                    buckets[cat].append(row.ability)

        normalized = NormalizedStart(
            join_level=join_level,
            stats=start_stats,
            starting_spells={cat: tuple(ids) for cat, ids in buckets.items()},
        )
        t1 = donor_snap.totals_at(1)
        t40 = donor_snap.totals_at(40)
        t99 = donor_snap.totals_at(99)

        assignments[recipient_key] = VanillaSwapAssignment(
            char_key=recipient_key,
            donor_key=donor_key,
            join_level=join_level,
            rows=donor_snap.rows,
            normalized_start=normalized,
            resistances=donor_snap.resistances,
            combat_rates=dict(donor_snap.combat_rates),
            totals_lv1=t1,
            totals_lv40=t40,
            totals_lv99=t99,
            grades_lv40=grade_totals_lv40(t40),
        )

    return assignments


def assign_archetypes(
    classes: Sequence[ClassDefinition],
    equipment_catalog: EquipmentCatalog,
    rng: stdlib_random.Random,
    *,
    join_levels: Optional[Mapping[str, int]] = None,
    fixed_assignments: Optional[Mapping[str, str]] = None,
) -> Dict[str, ArchetypeAssignment]:
    """Assign 6 distinct curated archetypes to the 6 permanent party members."""
    if len(classes) < len(PLAYABLE_CHARACTERS):
        raise ValueError(
            f"Need at least {len(PLAYABLE_CHARACTERS)} curated classes, got {len(classes)}."
        )

    levels_map = dict(VANILLA_JOIN_LEVELS)
    if join_levels:
        levels_map.update(join_levels)

    by_id = {c.id: c for c in classes}
    chosen_by_char: Dict[str, ClassDefinition] = {}
    used_ids = set()

    if fixed_assignments:
        for char_key, class_id in fixed_assignments.items():
            if char_key not in PLAYABLE_CHARACTERS:
                raise ValueError(f"Unknown playable character: {char_key!r}")
            if class_id not in by_id:
                raise ValueError(f"Unknown class id: {class_id!r}")
            chosen_by_char[char_key] = by_id[class_id]
            used_ids.add(class_id)

    remaining_chars = [c for c in PLAYABLE_CHARACTERS if c not in chosen_by_char]
    available_classes = [c for c in classes if c.id not in used_ids]
    if len(available_classes) < len(remaining_chars):
        raise ValueError("Not enough distinct classes left to assign all characters.")

    sampled = rng.sample(available_classes, len(remaining_chars))
    for char_key, cls_def in zip(remaining_chars, sampled):
        chosen_by_char[char_key] = cls_def

    assignments: Dict[str, ArchetypeAssignment] = {}
    for char_key in PLAYABLE_CHARACTERS:
        cls_def = chosen_by_char[char_key]
        compiled = compile_class(cls_def)
        join_level = levels_map[char_key]
        normalized = normalize_for_join_level(compiled, join_level)
        assignments[char_key] = ArchetypeAssignment(
            char_key=char_key,
            join_level=join_level,
            compiled=compiled,
            normalized_start=normalized,
            allowed_weapon_ids=tuple(equipment_catalog.weapon_ids_for(cls_def.weapons)),
            allowed_armor_ids=tuple(equipment_catalog.armor_ids_for(cls_def.equipment)),
            allowed_accessory_ids=tuple(
                equipment_catalog.accessory_ids_for(cls_def.equipment)
            ),
        )

    return assignments


def format_archetype_spoiler(
    assignments: Mapping[str, ArchetypeAssignment]
) -> str:
    """Format a clean human-readable spoiler block for Premade Archetypes mode."""
    lines = ["CLASS MODE: PREMADE ARCHETYPES", ""]
    for char_key in PLAYABLE_CHARACTERS:
        a = assignments[char_key]
        defn = a.compiled.definition
        grades = " ".join(
            f"{s.upper()}:{a.compiled.grades_lv40[s]}" for s in STATS
        )
        start_s = " | ".join(
            f"{s.upper()}:{a.normalized_start.stats[s]:>3}" for s in STATS
        )
        lv40_s = " | ".join(
            f"{s.upper()}:{a.compiled.totals_lv40[s]:>3}" for s in STATS
        )
        lines.append(
            f"{char_key.title():5} -> {defn.name} ({defn.role}, curve={defn.curve})"
        )
        lines.append(
            f"  Weapons: {', '.join(defn.weapons)} | Gear: {', '.join(defn.equipment)}"
        )
        lines.append(f"  Join Lv{a.join_level:02d}: {start_s}")
        lines.append(f"  Lv40 Est : {lv40_s}")
        lines.append(f"  Lv40 Rank: {grades}")
        if defn.spells:
            spell_str = ", ".join(f"Lv{sp.level:02d} {sp.skill}" for sp in defn.spells)
            lines.append(f"  Spells   : {spell_str}")
        lines.append("")
    return "\n".join(lines).rstrip()


def format_vanilla_swap_spoiler(
    assignments: Mapping[str, VanillaSwapAssignment]
) -> str:
    """Format a clean human-readable spoiler block for Vanilla Role Swap mode."""
    lines = ["CLASS MODE: VANILLA ROLE SWAP", ""]
    for char_key in PLAYABLE_CHARACTERS:
        a = assignments[char_key]
        grades = " ".join(f"{s.upper()}:{a.grades_lv40[s]}" for s in STATS)
        start_s = " | ".join(
            f"{s.upper()}:{a.normalized_start.stats[s]:>3}" for s in STATS
        )
        lv40_s = " | ".join(f"{s.upper()}:{a.totals_lv40[s]:>3}" for s in STATS)
        lines.append(f"{char_key.title():5} <- Vanilla {a.donor_key.title()} kit")
        lines.append(f"  Join Lv{a.join_level:02d}: {start_s}")
        lines.append(f"  Lv40 Est : {lv40_s}")
        lines.append(f"  Lv40 Rank: {grades}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _find_free_spell_level(
    preferred: int, used_levels: set, *, min_level: int = 2, max_level: int = 40
) -> int:
    """Locate the closest unused level slot, preferring ``min_level..max_level``."""
    base = max(min_level, min(max_level, preferred))
    for offset in range(max_level - min_level + 1):
        for candidate in (base + offset, base - offset):
            if min_level <= candidate <= max_level and candidate not in used_levels:
                return candidate
    for candidate in range(max_level + 1, 100):
        if candidate not in used_levels:
            return candidate
    for candidate in range(1, min_level):
        if candidate not in used_levels:
            return candidate
    raise ValueError("No free level slots remain in 1..99 for hybrid spell interleaving.")


def splice_archetypes(
    primary: ClassDefinition,
    secondary: ClassDefinition,
    *,
    join_level: int = 1,
) -> ClassDefinition:
    """Blend ``primary`` (65%) and ``secondary`` (35%) into a PS1-safe hybrid class."""
    if primary.id == secondary.id:
        raise ValueError(f"Hybrid splice requires two distinct classes, got {primary.id!r} twice.")

    blended_base: Dict[str, int] = {
        stat: max(0, int(round(0.65 * primary.base_lv1[stat] + 0.35 * secondary.base_lv1[stat])))
        for stat in STATS
    }
    blended_growth: Dict[str, float] = {
        stat: min(
            float(STAT_MAX_GAIN[stat]),
            round(
                0.65 * primary.growth_per_level[stat] + 0.35 * secondary.growth_per_level[stat],
                2,
            ),
        )
        for stat in STATS
    }

    weapons = tuple(dict.fromkeys([*primary.weapons, *secondary.weapons]))
    equipment = tuple(dict.fromkeys([*primary.equipment, *secondary.equipment]))

    used_skills = set()
    used_levels = set()
    bucket_counts: Dict[str, int] = {cat: 0 for cat in SKILL_CATEGORIES}
    starting_bucket_counts: Dict[str, int] = {cat: 0 for cat in SKILL_CATEGORIES}
    chosen_spells: List[SpellLearn] = []

    for sp in sorted(primary.spells, key=lambda s: s.level):
        if sp.skill in used_skills or sp.level in used_levels:
            continue
        if bucket_counts[sp.category] >= MAX_SPELLS_PER_CATEGORY:
            continue
        used_skills.add(sp.skill)
        used_levels.add(sp.level)
        bucket_counts[sp.category] += 1
        if sp.level <= join_level:
            starting_bucket_counts[sp.category] += 1
        chosen_spells.append(sp)

    # Interleave Secondary's non-duplicate spells; prioritize higher-tier signature
    # skills when a spell bucket approaches PS1's 10-slot limit.
    secondary_candidates = [sp for sp in secondary.spells if sp.skill not in used_skills]
    secondary_candidates.sort(key=lambda s: (s.level <= 1, -s.level, s.skill))
    for sp in secondary_candidates:
        if bucket_counts[sp.category] >= MAX_SPELLS_PER_CATEGORY:
            continue
        preferred = sp.level if sp.level > 1 else 2
        assigned_level = _find_free_spell_level(preferred, used_levels)
        if (
            assigned_level <= join_level
            and starting_bucket_counts[sp.category] >= MAX_SPELLS_PER_CATEGORY
        ):
            assigned_level = _find_free_spell_level(
                max(join_level + 1, preferred),
                used_levels,
                min_level=min(99, join_level + 1),
                max_level=99,
            )
        used_skills.add(sp.skill)
        used_levels.add(assigned_level)
        bucket_counts[sp.category] += 1
        if assigned_level <= join_level:
            starting_bucket_counts[sp.category] += 1
        chosen_spells.append(
            SpellLearn(
                level=assigned_level,
                skill=sp.skill,
                ability_id=sp.ability_id,
                category=sp.category,
            )
        )

    chosen_spells.sort(key=lambda s: s.level)

    if any(sp.skill in CASTER_FLOOR_SPELLS for sp in chosen_spells):
        blended_base["ap"] = max(blended_base["ap"], CASTER_MIN_BASE_AP)
        blended_base["int"] = max(blended_base["int"], CASTER_MIN_BASE_INT)
        blended_growth["ap"] = max(blended_growth["ap"], CASTER_MIN_AP_GROWTH)
        blended_growth["int"] = max(blended_growth["int"], CASTER_MIN_INT_GROWTH)

    role = (
        f"{primary.role} + {secondary.role}"
        if (primary.role and secondary.role)
        else (primary.role or secondary.role)
    )
    description = (
        f"Dual-class hybrid combining {primary.name} (65% primary) "
        f"with {secondary.name} (35% secondary)."
    )

    return ClassDefinition(
        id=f"{primary.id}__{secondary.id}",
        name=f"{primary.name} / {secondary.name}",
        role=role,
        description=description,
        base_lv1=blended_base,
        growth_per_level=blended_growth,
        curve=primary.curve,
        weapons=weapons,
        equipment=equipment,
        spells=tuple(chosen_spells),
    )


def assign_hybrid_archetypes(
    classes: Sequence[ClassDefinition],
    equipment_catalog: EquipmentCatalog,
    rng: stdlib_random.Random,
    *,
    join_levels: Optional[Mapping[str, int]] = None,
    fixed_primaries: Optional[Mapping[str, str]] = None,
    fixed_secondaries: Optional[Mapping[str, str]] = None,
) -> Dict[str, ArchetypeAssignment]:
    """Assign 6 unique Primary classes and distinct Secondary classes (hybrid mode)."""
    if len(classes) < len(PLAYABLE_CHARACTERS):
        raise ValueError(
            f"Need at least {len(PLAYABLE_CHARACTERS)} curated classes, got {len(classes)}."
        )

    levels_map = dict(VANILLA_JOIN_LEVELS)
    if join_levels:
        levels_map.update(join_levels)

    by_id = {c.id: c for c in classes}
    primary_by_char: Dict[str, ClassDefinition] = {}
    used_primary_ids = set()

    if fixed_primaries:
        for char_key, class_id in fixed_primaries.items():
            if char_key not in PLAYABLE_CHARACTERS:
                raise ValueError(f"Unknown playable character: {char_key!r}")
            if class_id not in by_id:
                raise ValueError(f"Unknown primary class id: {class_id!r}")
            if class_id in used_primary_ids:
                raise ValueError(f"Duplicate fixed primary class id: {class_id!r}")
            primary_by_char[char_key] = by_id[class_id]
            used_primary_ids.add(class_id)

    remaining_prim_chars = [c for c in PLAYABLE_CHARACTERS if c not in primary_by_char]
    avail_prim = [c for c in classes if c.id not in used_primary_ids]
    for char_key, cls_def in zip(remaining_prim_chars, rng.sample(avail_prim, len(remaining_prim_chars))):
        primary_by_char[char_key] = cls_def
        used_primary_ids.add(cls_def.id)

    secondary_by_char: Dict[str, ClassDefinition] = {}
    used_secondary_ids = set()

    if fixed_secondaries:
        for char_key, class_id in fixed_secondaries.items():
            if char_key not in PLAYABLE_CHARACTERS:
                raise ValueError(f"Unknown playable character: {char_key!r}")
            if class_id not in by_id:
                raise ValueError(f"Unknown secondary class id: {class_id!r}")
            if class_id == primary_by_char[char_key].id:
                raise ValueError(
                    f"{char_key}: secondary class {class_id!r} cannot match primary class."
                )
            secondary_by_char[char_key] = by_id[class_id]
            used_secondary_ids.add(class_id)

    remaining_sec_chars = [c for c in PLAYABLE_CHARACTERS if c not in secondary_by_char]
    pool_sec = [c for c in classes if c.id not in used_secondary_ids]
    # Derangement shuffle: ensure every unassigned party member gets secondary != primary
    # and distinct secondary classes across the party whenever pool size permits.
    for idx, char_key in enumerate(remaining_sec_chars):
        prim_id = primary_by_char[char_key].id
        candidates = [c for c in pool_sec if c.id != prim_id and c.id not in used_secondary_ids]
        if not candidates:
            # Swap with an earlier assigned secondary if the final slot collides.
            picked = next(
                (c for c in classes if c.id != prim_id and c.id not in used_secondary_ids),
                None,
            )
            if picked is not None:
                secondary_by_char[char_key] = picked
                used_secondary_ids.add(picked.id)
                continue
            fallback = [c for c in classes if c.id != prim_id]
            picked = rng.choice(fallback)
            secondary_by_char[char_key] = picked
            continue

        # Look ahead: if picking `c` leaves the very last character with only its own primary,
        # skip `c` when another candidate exists.
        if idx == len(remaining_sec_chars) - 2 and len(candidates) > 1:
            last_prim_id = primary_by_char[remaining_sec_chars[-1]].id
            remaining_after = [c for c in pool_sec if c.id not in used_secondary_ids]
            safe = [
                c
                for c in candidates
                if any(o.id != c.id and o.id != last_prim_id for o in remaining_after)
            ]
            if safe:
                candidates = safe
        picked = rng.choice(candidates)
        secondary_by_char[char_key] = picked
        used_secondary_ids.add(picked.id)

    assignments: Dict[str, ArchetypeAssignment] = {}
    for char_key in PLAYABLE_CHARACTERS:
        primary = primary_by_char[char_key]
        secondary = secondary_by_char[char_key]
        join_level = levels_map[char_key]
        hybrid_def = splice_archetypes(primary, secondary, join_level=join_level)
        compiled = compile_class(hybrid_def)
        normalized = normalize_for_join_level(compiled, join_level)
        assignments[char_key] = ArchetypeAssignment(
            char_key=char_key,
            join_level=join_level,
            compiled=compiled,
            normalized_start=normalized,
            allowed_weapon_ids=tuple(equipment_catalog.weapon_ids_for(hybrid_def.weapons)),
            allowed_armor_ids=tuple(equipment_catalog.armor_ids_for(hybrid_def.equipment)),
            allowed_accessory_ids=tuple(
                equipment_catalog.accessory_ids_for(hybrid_def.equipment)
            ),
            primary_id=primary.id,
            secondary_id=secondary.id,
            primary_name=primary.name,
            secondary_name=secondary.name,
        )

    return assignments


def format_hybrid_spoiler(
    assignments: Mapping[str, ArchetypeAssignment]
) -> str:
    """Format a clean human-readable spoiler block for Hybrid Dual-Class mode."""
    lines = ["CLASS MODE: HYBRID DUAL-CLASS", ""]
    for char_key in PLAYABLE_CHARACTERS:
        a = assignments[char_key]
        defn = a.compiled.definition
        grades = " ".join(f"{s.upper()}:{a.compiled.grades_lv40[s]}" for s in STATS)
        start_s = " | ".join(
            f"{s.upper()}:{a.normalized_start.stats[s]:>3}" for s in STATS
        )
        lv40_s = " | ".join(
            f"{s.upper()}:{a.compiled.totals_lv40[s]:>3}" for s in STATS
        )
        parent_s = (
            f"{a.primary_name} (65%) + {a.secondary_name} (35%)"
            if a.primary_name and a.secondary_name
            else defn.name
        )
        lines.append(
            f"{char_key.title():5} -> {defn.name} ({defn.role}, curve={defn.curve})"
        )
        lines.append(f"  Parents  : {parent_s}")
        lines.append(
            f"  Weapons: {', '.join(defn.weapons)} | Gear: {', '.join(defn.equipment)}"
        )
        lines.append(f"  Join Lv{a.join_level:02d}: {start_s}")
        lines.append(f"  Lv40 Est : {lv40_s}")
        lines.append(f"  Lv40 Rank: {grades}")
        if defn.spells:
            spell_str = ", ".join(f"Lv{sp.level:02d} {sp.skill}" for sp in defn.spells)
            lines.append(f"  Spells   : {spell_str}")
        lines.append("")
    return "\n".join(lines).rstrip()
