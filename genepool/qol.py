"""First-class QoL patch controls and helper predicates (pure Python).

Bridges ``RunOptions`` QoL toggles (``fast_text``, ``fast_faeries``,
``blue_mage``, ``fountain_pen``, ``equip_anything``) to ``randomtools``'s
``.option`` patch lists without modifying the ``randomtools/`` git submodule.
"""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Sequence, Tuple

FAST_TEXT_PATCH_PREFIX = "patch_fast_text"
FAST_FAERIES_PATCH_PREFIX = "patch_fast_faefolk"


def resolve_patch_selections(
    option_filenames: Sequence[str],
    *,
    fast_text: Optional[bool],
    fast_faeries: Optional[bool],
) -> Tuple[List[str], bool]:
    """Determine which ``.option`` patches should be removed without prompting.

    Returns ``(filenames_to_remove, handled_non_interactively)``.
    When both ``fast_text`` and ``fast_faeries`` are ``None`` (no preset or QoL
    flag/code specified), ``handled_non_interactively`` is ``False`` so interactive
    terminal runs keep the classic prompt.
    """
    if fast_text is None and fast_faeries is None:
        return [], False

    want_fast_text = bool(fast_text)
    want_fast_faeries = bool(fast_faeries)

    to_remove: List[str] = []
    for name in option_filenames:
        lower = str(name).strip().lower()
        if lower.startswith(FAST_TEXT_PATCH_PREFIX) and not want_fast_text:
            to_remove.append(str(name))
        elif lower.startswith(FAST_FAERIES_PATCH_PREFIX) and not want_fast_faeries:
            to_remove.append(str(name))

    return to_remove, True


def apply_patch_selections(
    patch_filenames: List[str],
    option_filenames: Sequence[str],
    *,
    fast_text: Optional[bool],
    fast_faeries: Optional[bool],
) -> Tuple[List[str], bool]:
    """Remove excluded ``.option`` patch filenames from ``patch_filenames`` in place."""
    to_remove, handled = resolve_patch_selections(
        option_filenames,
        fast_text=fast_text,
        fast_faeries=fast_faeries,
    )
    if handled:
        for pfn in to_remove:
            while pfn in patch_filenames:
                patch_filenames.remove(pfn)
    return to_remove, handled


def install_non_interactive_patch_hook(
    tablereader_mod: Any,
    interface_mod: Any,
    *,
    get_options: Callable[[], Any],
) -> Callable[[], None]:
    """Wrap ``select_patches`` and ``write_patches`` so QoL options apply non-interactively.

    ``randomtools.interface.run_interface`` only calls ``select_patches()`` when
    ``num_args < 3``, and calls ``write_patches(outfile)`` directly when positional
    arguments or ``--preset`` flags are supplied. Wrapping both ensures QoL flags
    filter ``PATCH_FILENAMES`` consistently in every invocation path without
    editing ``randomtools/``.
    """
    orig_tr_select = getattr(tablereader_mod, "select_patches")
    orig_tr_write = getattr(tablereader_mod, "write_patches")
    has_if_select = hasattr(interface_mod, "select_patches")
    has_if_write = hasattr(interface_mod, "write_patches")
    orig_if_select = getattr(interface_mod, "select_patches", None)
    orig_if_write = getattr(interface_mod, "write_patches", None)

    def _apply_from_options() -> bool:
        opts = get_options()
        _, handled = apply_patch_selections(
            tablereader_mod.PATCH_FILENAMES,
            tablereader_mod.OPTION_FILENAMES,
            fast_text=getattr(opts, "fast_text", None),
            fast_faeries=getattr(opts, "fast_faeries", None),
        )
        return handled

    def _wrapped_select_patches() -> None:
        if _apply_from_options():
            return
        orig_tr_select()

    def _wrapped_write_patches(outfile: Any) -> Any:
        _apply_from_options()
        return orig_tr_write(outfile)

    setattr(tablereader_mod, "select_patches", _wrapped_select_patches)
    setattr(tablereader_mod, "write_patches", _wrapped_write_patches)
    if has_if_select:
        setattr(interface_mod, "select_patches", _wrapped_select_patches)
    if has_if_write:
        setattr(interface_mod, "write_patches", _wrapped_write_patches)

    def restore() -> None:
        setattr(tablereader_mod, "select_patches", orig_tr_select)
        setattr(tablereader_mod, "write_patches", orig_tr_write)
        if has_if_select:
            setattr(interface_mod, "select_patches", orig_if_select)
        if has_if_write:
            setattr(interface_mod, "write_patches", orig_if_write)

    return restore


def active_qol_labels(options: Any) -> List[str]:
    """Return display labels for all active QoL toggles on ``options``."""
    labels: List[str] = []
    if getattr(options, "fast_text", None) is True:
        labels.append("Fast Text")
    if getattr(options, "fast_faeries", None) is True:
        labels.append("Fast Faeries")
    if bool(getattr(options, "blue_mage", False)):
        labels.append("Blue Mage")
    if bool(getattr(options, "fountain_pen", False)):
        labels.append("Fountain Pen")
    if bool(getattr(options, "equip_anything", False)):
        labels.append("Equip Anything")
    return labels
