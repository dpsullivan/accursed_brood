"""Zero-ROM unit tests for first-class QoL flags and non-interactive patch controls."""

from __future__ import annotations

import types
import unittest

from genepool.options import RunOptions, extract_cli_options, resolve_options
from genepool.presets import load_presets
from genepool.qol import (
    active_qol_labels,
    apply_patch_selections,
    install_non_interactive_patch_hook,
    resolve_patch_selections,
)


class TestQolPatchResolution(unittest.TestCase):
    def test_resolve_patch_selections_for_v10_and_v11(self) -> None:
        for opt_files in (
            ["patch_fast_faefolk.txt", "patch_fast_text_1.0.txt"],
            ["patch_fast_faefolk.txt", "patch_fast_text_1.1.txt"],
        ):
            # Neither option configured -> interactive fallback
            rem_none, handled_none = resolve_patch_selections(
                opt_files, fast_text=None, fast_faeries=None
            )
            self.assertEqual(rem_none, [])
            self.assertFalse(handled_none)

            # Fast Text ON, Fast Faeries OFF
            rem_ft, handled_ft = resolve_patch_selections(
                opt_files, fast_text=True, fast_faeries=False
            )
            self.assertEqual(rem_ft, ["patch_fast_faefolk.txt"])
            self.assertTrue(handled_ft)

            # Fast Text OFF, Fast Faeries ON
            rem_ff, handled_ff = resolve_patch_selections(
                opt_files, fast_text=False, fast_faeries=True
            )
            self.assertEqual(len(rem_ff), 1)
            self.assertTrue(rem_ff[0].startswith("patch_fast_text"))
            self.assertTrue(handled_ff)

            # Only Fast Text ON (unset sibling defaults to False)
            rem_only_ft, handled_only_ft = resolve_patch_selections(
                opt_files, fast_text=True, fast_faeries=None
            )
            self.assertEqual(rem_only_ft, ["patch_fast_faefolk.txt"])
            self.assertTrue(handled_only_ft)

            # Both OFF
            rem_both_off, handled_both_off = resolve_patch_selections(
                opt_files, fast_text=False, fast_faeries=False
            )
            self.assertEqual(set(rem_both_off), set(opt_files))
            self.assertTrue(handled_both_off)

    def test_apply_patch_selections_mutates_in_place(self) -> None:
        patches = [
            "patch_flame_gene.txt",
            "patch_fast_faefolk.txt",
            "patch_fast_text_1.1.txt",
        ]
        options = ["patch_fast_faefolk.txt", "patch_fast_text_1.1.txt"]
        removed, handled = apply_patch_selections(
            patches, options, fast_text=True, fast_faeries=False
        )
        self.assertTrue(handled)
        self.assertEqual(removed, ["patch_fast_faefolk.txt"])
        self.assertEqual(patches, ["patch_flame_gene.txt", "patch_fast_text_1.1.txt"])


class TestNonInteractivePatchHook(unittest.TestCase):
    def _make_fake_modules(self):
        calls = {"select": 0, "write": []}

        tr = types.SimpleNamespace(
            PATCH_FILENAMES=[
                "patch_flame_gene.txt",
                "patch_fast_faefolk.txt",
                "patch_fast_text_1.1.txt",
            ],
            OPTION_FILENAMES=[
                "patch_fast_faefolk.txt",
                "patch_fast_text_1.1.txt",
            ],
        )

        def orig_select():
            calls["select"] += 1

        def orig_write(outfile):
            calls["write"].append((outfile, list(tr.PATCH_FILENAMES)))

        tr.select_patches = orig_select
        tr.write_patches = orig_write

        iface = types.SimpleNamespace(
            select_patches=orig_select,
            write_patches=orig_write,
        )
        return tr, iface, calls, orig_select, orig_write

    def test_hook_handles_select_and_write_paths_and_restores_cleanly(self) -> None:
        tr, iface, calls, orig_select, orig_write = self._make_fake_modules()
        opts = RunOptions(fast_text=True, fast_faeries=False)

        restore = install_non_interactive_patch_hook(
            tr, iface, get_options=lambda: opts
        )
        try:
            # 1) When num_args < 3, select_patches is skipped without calling interactive prompt
            iface.select_patches()
            self.assertEqual(calls["select"], 0)
            self.assertEqual(
                tr.PATCH_FILENAMES,
                ["patch_flame_gene.txt", "patch_fast_text_1.1.txt"],
            )

            # 2) When num_args >= 3, run_interface skips select_patches and calls write_patches directly
            tr.PATCH_FILENAMES[:] = [
                "patch_flame_gene.txt",
                "patch_fast_faefolk.txt",
                "patch_fast_text_1.1.txt",
            ]
            iface.write_patches("out.bin")
            self.assertEqual(
                calls["write"][-1],
                ("out.bin", ["patch_flame_gene.txt", "patch_fast_text_1.1.txt"]),
            )

            # 3) When both fast_text and fast_faeries are None, interactive select_patches runs
            opts = RunOptions(fast_text=None, fast_faeries=None)
            tr.PATCH_FILENAMES[:] = [
                "patch_flame_gene.txt",
                "patch_fast_faefolk.txt",
                "patch_fast_text_1.1.txt",
            ]
            iface.select_patches()
            self.assertEqual(calls["select"], 1)
            iface.write_patches("out2.bin")
            self.assertEqual(
                calls["write"][-1][1],
                [
                    "patch_flame_gene.txt",
                    "patch_fast_faefolk.txt",
                    "patch_fast_text_1.1.txt",
                ],
            )
        finally:
            restore()

        self.assertIs(tr.select_patches, orig_select)
        self.assertIs(tr.write_patches, orig_write)
        self.assertIs(iface.select_patches, orig_select)
        self.assertIs(iface.write_patches, orig_write)


class TestQolPrecedenceAndLabels(unittest.TestCase):
    def test_preset_and_legacy_code_precedence(self) -> None:
        presets = load_presets()

        # --no-fast-text overrides standard preset's fast_text=True
        cli, _ = extract_cli_options(
            ["randomizer.py", "rom.bin", "--preset", "standard", "--no-fast-text"],
            presets=presets,
        )
        opts = resolve_options(cli, [], presets=presets)
        self.assertFalse(opts.fast_text)
        self.assertFalse(opts.fast_faeries)

        # Legacy codes equal explicit CLI flags
        opts_codes = resolve_options(
            RunOptions(),
            ["bluemagician", "thinkwell", "equipanything"],
            presets=presets,
        )
        cli_explicit, _ = extract_cli_options(
            ["randomizer.py", "--blue-mage", "--fountain-pen", "--equip-anything"],
            presets=presets,
        )
        opts_cli = resolve_options(cli_explicit, [], presets=presets)
        self.assertTrue(opts_codes.blue_mage)
        self.assertTrue(opts_codes.fountain_pen)
        self.assertTrue(opts_codes.equip_anything)
        self.assertEqual(opts_codes.blue_mage, opts_cli.blue_mage)
        self.assertEqual(opts_codes.fountain_pen, opts_cli.fountain_pen)
        self.assertEqual(opts_codes.equip_anything, opts_cli.equip_anything)

        # Explicit --no-blue-mage overrides legacy code
        cli_off, _ = extract_cli_options(["randomizer.py", "--no-blue-mage"], presets=presets)
        opts_off = resolve_options(cli_off, ["bluemagician"], presets=presets)
        self.assertFalse(opts_off.blue_mage)

    def test_active_qol_labels(self) -> None:
        opts = RunOptions(
            fast_text=True,
            fast_faeries=True,
            blue_mage=True,
            fountain_pen=False,
            equip_anything=True,
        )
        self.assertEqual(
            active_qol_labels(opts),
            ["Fast Text", "Fast Faeries", "Blue Mage", "Equip Anything"],
        )


if __name__ == "__main__":
    unittest.main()
