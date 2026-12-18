"""Progression-tiered shops, chests, and item/equipment loot engine (pure Python).

Implements ``--loot-mode`` (``flat``, ``tiered``, ``tiered_bleed``) cleanly
without importing ``randomtools`` so all logic is verifiable with zero-ROM
unit tests.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .guardrails import extract_area_code, load_encounter_tiers
from .schema import DATA_DIR, REPO_ROOT

DEFAULT_LOOT_TIERS_PATH = DATA_DIR / "loot_tiers.json"
VALID_LOOT_MODES: Tuple[str, ...] = ("flat", "tiered", "tiered_bleed")

ITEM_TYPE_NAMES: Dict[int, str] = {
    0: "consumable",
    1: "weapon",
    2: "armor",
    3: "accessory",
    4: "key_item",
}

_AREA_PTR_RE = re.compile(r"AREA(\d{3})\.EMI", re.IGNORECASE)


@dataclass(frozen=True)
class LootModeSpec:
    """Configuration parameters for a loot progression mode."""

    name: str
    description: str
    bleed_chance: float
    max_early_bleed_per_shop: int
    allow_late_in_early: bool


@dataclass(frozen=True)
class ShopTierSpec:
    """Tier assignment and special behavior for one of the 40 shops."""

    index: int
    name: str
    tier: str  # "early" | "mid" | "late" | "special"
    special_behavior: Optional[str] = None


@dataclass(frozen=True)
class PriceThreshold:
    """Vanilla price bounds for classifying items into Early / Mid / Late."""

    early_max: int
    mid_max: int


@dataclass(frozen=True)
class LootTiersConfig:
    """Validated ``data/loot_tiers.json`` configuration."""

    tier_order: Tuple[str, ...]
    modes: Dict[str, LootModeSpec]
    shop_tiers: Dict[int, ShopTierSpec]
    protected_shop_items: Dict[int, FrozenSet[Tuple[int, int]]]
    max_item_object_index: int
    price_thresholds: Dict[str, PriceThreshold]
    higher_tier_allowlist_consumables: FrozenSet[str]
    overrides_by_name: Dict[str, str]  # lowercased item name -> tier/excluded
    area_tier_overrides: Dict[int, str]
    protected_chest_memories: FrozenSet[int]
    zenny_unit: int
    max_zenny_index: int
    zenny_tier_bounds: Dict[str, Tuple[int, int]]


@dataclass(frozen=True)
class LootItemEntry:
    """Classified item or equipment entry in the loot catalog."""

    item_type: int
    item_index: int
    name: str
    vanilla_price: int
    tier: str  # "early" | "mid" | "late" | "excluded"
    obj: Any = None

    @property
    def key(self) -> Tuple[int, int]:
        return (self.item_type, self.item_index)


@dataclass(frozen=True)
class LootBleedEvent:
    """Record of a cross-tier bleed roll for spoiler reporting."""

    kind: str  # "shop" | "chest"
    location: str
    rolled_tier: str
    item_name: str
    item_tier: str


@dataclass
class LootReport:
    """Summary of tiered shop or chest loot assignments for spoiler logs."""

    mode: str
    shops_randomized: int = 0
    shop_counts_by_tier: Dict[str, int] = field(default_factory=dict)
    chests_randomized: int = 0
    chests_protected: int = 0
    chest_counts_by_tier: Dict[str, int] = field(default_factory=dict)
    bleed_events: List[LootBleedEvent] = field(default_factory=list)


def load_loot_tiers(path: Path = DEFAULT_LOOT_TIERS_PATH) -> LootTiersConfig:
    """Load and validate ``data/loot_tiers.json``."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    tier_order = tuple(str(t) for t in raw["tier_order"])
    tier_set = set(tier_order)

    modes: Dict[str, LootModeSpec] = {}
    for mname, mraw in raw["modes"].items():
        modes[str(mname)] = LootModeSpec(
            name=str(mname),
            description=str(mraw.get("description", "")),
            bleed_chance=float(mraw.get("bleed_chance", 0.0)),
            max_early_bleed_per_shop=int(mraw.get("max_early_bleed_per_shop", 0)),
            allow_late_in_early=bool(mraw.get("allow_late_in_early", False)),
        )
    for req_mode in VALID_LOOT_MODES:
        if req_mode not in modes:
            raise ValueError(f"loot_tiers.json missing required mode {req_mode!r}.")

    shop_tiers: Dict[int, ShopTierSpec] = {}
    for idx_str, sraw in raw["shop_tiers"].items():
        idx = int(idx_str)
        tier = str(sraw["tier"])
        if tier not in tier_set and tier != "special":
            raise ValueError(f"Shop {idx} has invalid tier {tier!r}.")
        shop_tiers[idx] = ShopTierSpec(
            index=idx,
            name=str(sraw["name"]),
            tier=tier,
            special_behavior=sraw.get("special_behavior"),
        )
    if set(shop_tiers.keys()) != set(range(40)):
        raise ValueError(
            f"loot_tiers.json must map all 40 shops 0..39, got {sorted(shop_tiers.keys())}."
        )

    protected_shop_items: Dict[int, FrozenSet[Tuple[int, int]]] = {}
    for shop_id_str, entries in raw.get("protected_shop_items", {}).items():
        protected_shop_items[int(shop_id_str)] = frozenset(
            (int(e["item_type"]), int(e["item_index"])) for e in entries
        )

    irules = raw["item_tier_rules"]
    max_item_idx = int(irules.get("max_item_object_index", 77))
    price_thresholds: Dict[str, PriceThreshold] = {}
    for kind, kraw in irules["price_thresholds"].items():
        early_max = int(kraw["early_max"])
        mid_max = int(kraw["mid_max"])
        if early_max < 0 or mid_max < early_max:
            raise ValueError(f"Invalid price thresholds for {kind!r}: {kraw}")
        price_thresholds[str(kind)] = PriceThreshold(early_max=early_max, mid_max=mid_max)

    allowlist = frozenset(
        str(name).strip().lower()
        for name in irules.get("higher_tier_allowlist_consumables", ())
    )

    overrides_by_name: Dict[str, str] = {}
    for bucket, names in irules.get("overrides_by_name", {}).items():
        if bucket not in tier_set and bucket != "excluded":
            raise ValueError(f"Invalid override bucket {bucket!r}.")
        for name in names:
            overrides_by_name[str(name).strip().lower()] = str(bucket)

    crules = raw["chest_rules"]
    area_tier_overrides: Dict[int, str] = {}
    for area_str, tname in crules.get("area_tier_overrides", {}).items():
        if tname not in tier_set:
            raise ValueError(f"Chest area override {area_str} has invalid tier {tname!r}.")
        area_tier_overrides[int(area_str)] = str(tname)

    protected_chest_memories = frozenset(
        int(m) for m in crules.get("protected_chest_memories", ())
    )
    zenny_unit = int(crules.get("zenny_unit", 40))
    max_zenny_index = int(crules.get("max_zenny_index", 255))
    zenny_tier_bounds: Dict[str, Tuple[int, int]] = {}
    for tname in tier_order:
        lo, hi = crules["zenny_tier_bounds"][tname]
        lo_i, hi_i = int(lo), int(hi)
        if lo_i < zenny_unit or hi_i < lo_i or hi_i > max_zenny_index * zenny_unit:
            raise ValueError(f"Invalid zenny_tier_bounds for {tname!r}: [{lo_i}, {hi_i}]")
        zenny_tier_bounds[tname] = (lo_i, hi_i)

    return LootTiersConfig(
        tier_order=tier_order,
        modes=modes,
        shop_tiers=shop_tiers,
        protected_shop_items=protected_shop_items,
        max_item_object_index=max_item_idx,
        price_thresholds=price_thresholds,
        higher_tier_allowlist_consumables=allowlist,
        overrides_by_name=overrides_by_name,
        area_tier_overrides=area_tier_overrides,
        protected_chest_memories=protected_chest_memories,
        zenny_unit=zenny_unit,
        max_zenny_index=max_zenny_index,
        zenny_tier_bounds=zenny_tier_bounds,
    )


def classify_item_tier(
    item_type: int,
    item_index: int,
    name: str,
    vanilla_price: int,
    config: LootTiersConfig,
    *,
    intershuffle_valid: bool = True,
) -> str:
    """Classify an item or equipment piece as ``early``, ``mid``, ``late``, or ``excluded``."""
    itype = int(item_type)
    iidx = int(item_index)
    if iidx <= 0 or itype not in (0, 1, 2, 3):
        return "excluded"
    if not intershuffle_valid:
        return "excluded"
    if itype == 0 and iidx > config.max_item_object_index:
        return "excluded"

    norm_name = str(name or "").strip().lower()
    if not norm_name or norm_name in ("nothing", "noting", "none"):
        return "excluded"

    if norm_name in config.overrides_by_name:
        return config.overrides_by_name[norm_name]

    price = int(vanilla_price)
    if price <= 0:
        return "excluded"

    kind = ITEM_TYPE_NAMES[itype]
    thresh = config.price_thresholds[kind]
    if price <= thresh.early_max:
        return "early"
    if price <= thresh.mid_max:
        return "mid"
    return "late"


def _default_item_type_of(item: Any) -> int:
    if hasattr(item, "item_type"):
        return int(item.item_type)
    cls_name = type(item).__name__
    if "Weapon" in cls_name:
        return 1
    if "Armor" in cls_name:
        return 2
    if "Accessory" in cls_name:
        return 3
    return 0


def build_item_catalog(
    items: Sequence[Any],
    weapons: Sequence[Any],
    armors: Sequence[Any],
    accessories: Sequence[Any],
    config: LootTiersConfig,
) -> List[LootItemEntry]:
    """Build a classified ``LootItemEntry`` catalog using vanilla prices and names."""
    groups: Tuple[Tuple[int, Sequence[Any]], ...] = (
        (0, items),
        (1, weapons),
        (2, armors),
        (3, accessories),
    )
    catalog: List[LootItemEntry] = []
    for itype, seq in groups:
        for obj in seq:
            idx = int(getattr(obj, "index", 0))
            old_data = getattr(obj, "old_data", {})
            raw_name = getattr(obj, "old_name", None) or getattr(obj, "name", "")
            name = str(raw_name).strip()
            vanilla_price = int(old_data.get("price", getattr(obj, "price", 0)))
            valid = bool(getattr(obj, "intershuffle_valid", True))
            tier = classify_item_tier(
                itype,
                idx,
                name,
                vanilla_price,
                config,
                intershuffle_valid=valid,
            )
            catalog.append(
                LootItemEntry(
                    item_type=itype,
                    item_index=idx,
                    name=name,
                    vanilla_price=vanilla_price,
                    tier=tier,
                    obj=obj,
                )
            )
    return catalog


def clamp_zenny_index(
    zenny_amount: int,
    *,
    min_zenny: int,
    max_zenny: int,
    unit: int = 40,
    max_index: int = 255,
) -> int:
    """Convert a Zenny target to a safe uint8 ``item_index`` (``1..max_index``)."""
    clamped_z = max(int(min_zenny), min(int(max_zenny), int(zenny_amount)))
    idx = int(round(clamped_z / float(unit)))
    return max(1, min(int(max_index), idx))


def resolve_area_tier(
    area_code: Optional[int],
    config: LootTiersConfig,
    encounter_tiers: Optional[Any] = None,
) -> str:
    """Resolve an ``AREA###.EMI`` numeric code to ``early``, ``mid``, or ``late``."""
    if area_code is None:
        return "mid"
    code = int(area_code)
    if code in config.area_tier_overrides:
        return config.area_tier_overrides[code]
    et = encounter_tiers if encounter_tiers is not None else load_encounter_tiers()
    for tname in et.tier_order:
        if code in et.tiers[tname].area_codes:
            return str(tname)
    raise ValueError(f"Unmapped chest area code: {code:03d}")


def known_chest_area_codes(tables_dir: Path = REPO_ROOT / "tables") -> Set[int]:
    """Collect all ``AREA###.EMI`` codes referenced in v1.0 and v1.1 chest pointer tables."""
    areas: Set[int] = set()
    for fname in ("pointers_chests_1.0.txt", "pointers_chests_1.1.txt"):
        p = Path(tables_dir) / fname
        if p.exists():
            for m in _AREA_PTR_RE.findall(p.read_text(encoding="utf-8")):
                areas.add(int(m))
    return areas


def _eligible_shop_pool(
    catalog: Sequence[LootItemEntry],
    *,
    item_type: int,
    target_tier: str,
    config: LootTiersConfig,
    used_keys: Set[Tuple[int, int]],
) -> List[LootItemEntry]:
    """Collect non-excluded items of ``item_type`` matching ``target_tier`` (plus allowlisted consumables)."""
    pool = [
        e
        for e in catalog
        if e.item_type == item_type
        and e.tier != "excluded"
        and e.key not in used_keys
        and (
            e.tier == target_tier
            or (
                item_type == 0
                and target_tier in ("mid", "late")
                and e.name.lower() in config.higher_tier_allowlist_consumables
            )
        )
    ]
    if not pool:
        # Fallback within exact type & tier even if duplicates become necessary
        pool = [
            e
            for e in catalog
            if e.item_type == item_type
            and e.tier != "excluded"
            and (
                e.tier == target_tier
                or (
                    item_type == 0
                    and target_tier in ("mid", "late")
                    and e.name.lower() in config.higher_tier_allowlist_consumables
                )
            )
        ]
    return pool


def _roll_shop_tier_for_slot(
    base_tier: str,
    *,
    mode_spec: LootModeSpec,
    early_bleed_used: int,
    rng: Any,
) -> Tuple[str, bool]:
    """Return ``(chosen_tier, did_bleed)`` respecting bounded bleed rules."""
    if mode_spec.bleed_chance <= 0.0:
        return base_tier, False
    if base_tier == "early":
        if early_bleed_used < mode_spec.max_early_bleed_per_shop and rng.random() < mode_spec.bleed_chance:
            return "mid", True
        return "early", False
    if base_tier == "mid":
        if rng.random() < mode_spec.bleed_chance:
            return "late", True
        return "mid", False
    return base_tier, False


def _faerie_slot_tier(slot_idx: int) -> str:
    if slot_idx < 4:
        return "early"
    if slot_idx < 8:
        return "mid"
    return "late"


def assign_tiered_shops(
    shops: Sequence[Any],
    item_catalog: Sequence[LootItemEntry],
    rng: Any,
    *,
    mode: str,
    config: LootTiersConfig,
    item_type_of: Optional[Callable[[Any], int]] = None,
) -> LootReport:
    """Assign progression-tiered stock to ``shops`` in-place and return a ``LootReport``."""
    norm_mode = str(mode).strip().lower().replace("-", "_")
    if norm_mode not in config.modes:
        raise ValueError(f"Unknown loot mode {mode!r}; expected one of {VALID_LOOT_MODES}.")

    report = LootReport(mode=norm_mode)
    if norm_mode == "flat":
        return report

    mode_spec = config.modes[norm_mode]
    get_type = item_type_of or _default_item_type_of
    catalog_by_key: Dict[Tuple[int, int], LootItemEntry] = {
        e.key: e for e in item_catalog
    }

    for shop in sorted(shops, key=lambda s: int(s.index)):
        sidx = int(shop.index)
        spec = config.shop_tiers.get(sidx)
        if spec is None:
            continue
        if spec.special_behavior == "preserve":
            continue

        raw_source = (
            getattr(shop, "old_items", None)
            if hasattr(shop, "old_items")
            else getattr(shop, "items", ())
        )
        old_items = [it for it in raw_source if it is not None and int(it.index) > 0]
        if not old_items:
            continue

        base_tier = "late" if spec.special_behavior == "late_pool" else spec.tier
        protected = config.protected_shop_items.get(sidx, frozenset())

        used_keys: Set[Tuple[int, int]] = set()
        new_items: List[Any] = []
        early_bleed_used = 0
        shop_label = f"Shop 0x{sidx:02X} ({spec.name})"

        # First reserve protected items so they are never displaced or duplicated
        for it in old_items:
            key = (int(get_type(it)), int(it.index))
            if key in protected:
                used_keys.add(key)

        for slot_pos, old_it in enumerate(old_items):
            itype = int(get_type(old_it))
            old_key = (itype, int(old_it.index))
            if old_key in protected:
                new_items.append(old_it)
                continue

            if spec.special_behavior == "faerie_escalation":
                slot_base_tier = _faerie_slot_tier(slot_pos)
            else:
                slot_base_tier = base_tier

            rolled_tier, did_bleed = _roll_shop_tier_for_slot(
                slot_base_tier,
                mode_spec=mode_spec,
                early_bleed_used=early_bleed_used,
                rng=rng,
            )

            pool = _eligible_shop_pool(
                item_catalog,
                item_type=itype,
                target_tier=rolled_tier,
                config=config,
                used_keys=used_keys,
            )
            if not pool and did_bleed:
                rolled_tier = slot_base_tier
                did_bleed = False
                pool = _eligible_shop_pool(
                    item_catalog,
                    item_type=itype,
                    target_tier=rolled_tier,
                    config=config,
                    used_keys=used_keys,
                )

            if pool:
                picked = rng.choice(pool)
                if picked.obj is not None:
                    new_items.append(picked.obj)
                    used_keys.add(picked.key)
                    if did_bleed and picked.tier == rolled_tier:
                        if slot_base_tier == "early":
                            early_bleed_used += 1
                        report.bleed_events.append(
                            LootBleedEvent(
                                kind="shop",
                                location=shop_label,
                                rolled_tier=slot_base_tier,
                                item_name=picked.name,
                                item_tier=picked.tier,
                            )
                        )
                    continue

            # Keep original item if no eligible replacement exists in synthetic pools
            entry = catalog_by_key.get(old_key)
            if entry is not None and entry.obj is not None:
                new_items.append(entry.obj)
            else:
                new_items.append(old_it)
            used_keys.add(old_key)

        shop.set_items(new_items[:11])
        report.shops_randomized += 1
        tier_key = spec.tier if spec.tier != "special" else (spec.special_behavior or "special")
        report.shop_counts_by_tier[tier_key] = report.shop_counts_by_tier.get(tier_key, 0) + 1

    return report


def assign_tiered_chests(
    chests: Sequence[Any],
    item_catalog: Sequence[LootItemEntry],
    rng: Any,
    *,
    mode: str,
    config: LootTiersConfig,
    encounter_tiers: Optional[Any] = None,
    protected_memories: FrozenSet[int] = frozenset(),
) -> LootReport:
    """Assign progression-tiered contents to ``chests`` in-place and return a ``LootReport``."""
    norm_mode = str(mode).strip().lower().replace("-", "_")
    if norm_mode not in config.modes:
        raise ValueError(f"Unknown loot mode {mode!r}; expected one of {VALID_LOOT_MODES}.")

    report = LootReport(mode=norm_mode)
    if norm_mode == "flat":
        return report

    mode_spec = config.modes[norm_mode]
    et = encounter_tiers if encounter_tiers is not None else load_encounter_tiers()

    for chest in sorted(chests, key=lambda c: int(c.index)):
        if not getattr(chest, "is_canonical", True):
            continue

        old_data = getattr(chest, "old_data", {})
        memory = int(old_data.get("memory", getattr(chest, "memory", 0)))
        old_type = int(old_data.get("item_type", getattr(chest, "item_type", 0)))

        if memory in protected_memories or old_type == 4:
            report.chests_protected += 1
            continue

        area_code = extract_area_code(getattr(chest, "filename", None))
        if area_code is None and hasattr(chest, "area_code"):
            area_code = int(chest.area_code)
        base_tier = resolve_area_tier(area_code, config, et)

        did_bleed = False
        rolled_tier = base_tier
        if mode_spec.bleed_chance > 0.0 and rng.random() < mode_spec.bleed_chance:
            if base_tier == "early":
                rolled_tier = "mid"
                did_bleed = True
            elif base_tier == "mid":
                rolled_tier = "late"
                did_bleed = True

        area_label = f"AREA {area_code:03d}" if area_code is not None else f"Chest 0x{int(chest.index):02X}"

        if old_type == 0xFF:
            lo_z, hi_z = config.zenny_tier_bounds[rolled_tier]
            lo_idx = max(1, lo_z // config.zenny_unit)
            hi_idx = min(config.max_zenny_index, hi_z // config.zenny_unit)
            picked_idx = rng.randint(lo_idx, hi_idx)
            safe_idx = clamp_zenny_index(
                picked_idx * config.zenny_unit,
                min_zenny=lo_z,
                max_zenny=hi_z,
                unit=config.zenny_unit,
                max_index=config.max_zenny_index,
            )
            chest.item_type = 0xFF
            chest.item_index = safe_idx
            if did_bleed:
                report.bleed_events.append(
                    LootBleedEvent(
                        kind="chest",
                        location=area_label,
                        rolled_tier=base_tier,
                        item_name=f"{safe_idx * config.zenny_unit}Z",
                        item_tier=rolled_tier,
                    )
                )
        else:
            if old_type in (1, 2, 3):
                pool = [
                    e
                    for e in item_catalog
                    if e.tier == rolled_tier and e.item_type in (1, 2, 3)
                ]
            else:
                pool = [
                    e
                    for e in item_catalog
                    if e.tier == rolled_tier and e.item_type in (0, 1, 2, 3)
                ]
            if not pool:
                pool = [
                    e
                    for e in item_catalog
                    if e.tier == rolled_tier and e.item_type in (0, 1, 2, 3)
                ]
            if not pool and did_bleed:
                rolled_tier = base_tier
                did_bleed = False
                pool = [e for e in item_catalog if e.tier == rolled_tier]

            if pool:
                picked = rng.choice(pool)
                chest.item_type = int(picked.item_type)
                chest.item_index = int(picked.item_index)
                if did_bleed and picked.tier != base_tier:
                    report.bleed_events.append(
                        LootBleedEvent(
                            kind="chest",
                            location=area_label,
                            rolled_tier=base_tier,
                            item_name=picked.name,
                            item_tier=picked.tier,
                        )
                    )

        report.chests_randomized += 1
        report.chest_counts_by_tier[base_tier] = report.chest_counts_by_tier.get(base_tier, 0) + 1

    return report


def format_loot_spoiler(report: LootReport) -> str:
    """Format a concise loot summary block for the plain-text Spoiler Log."""
    lines = [f"Loot Mode: {report.mode}"]
    if report.shops_randomized:
        shop_parts = ", ".join(
            f"{k}={v}" for k, v in sorted(report.shop_counts_by_tier.items())
        )
        lines.append(f"Tiered Shops Randomized: {report.shops_randomized} ({shop_parts})")
    if report.chests_randomized or report.chests_protected:
        chest_parts = ", ".join(
            f"{k}={v}" for k, v in sorted(report.chest_counts_by_tier.items())
        )
        lines.append(
            f"Tiered Chests Randomized: {report.chests_randomized} "
            f"(protected={report.chests_protected}; {chest_parts})"
        )
    if report.bleed_events:
        lines.append(f"Cross-Tier Bleed Surprises ({len(report.bleed_events)}):")
        for ev in report.bleed_events[:25]:
            lines.append(
                f"  [{ev.kind}] {ev.location} ({ev.rolled_tier} -> {ev.item_tier}): {ev.item_name}"
            )
        if len(report.bleed_events) > 25:
            lines.append(f"  ... ({len(report.bleed_events) - 25} more)")
    return "\n".join(lines)
