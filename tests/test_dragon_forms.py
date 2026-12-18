"""Zero-ROM unit tests for canonical Dragon Form recipes and JS catalog sync."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
DRAGON_FORMS_JSON = REPO_ROOT / "data" / "dragon_forms.json"
DRAGON_GENES_JSON = REPO_ROOT / "data" / "dragon_genes.json"
DRAGON_FORMS_JS = REPO_ROOT / "wiki" / "dragon_forms.js"


class TestDragonFormsCatalog(unittest.TestCase):
    def test_dragon_forms_recipes_resolve_to_genes_and_infinity(self) -> None:
        forms_payload = json.loads(DRAGON_FORMS_JSON.read_text(encoding="utf-8"))
        genes_payload = json.loads(DRAGON_GENES_JSON.read_text(encoding="utf-8"))

        self.assertEqual(forms_payload["schema_version"], 1)
        valid_gene_names = {str(g["name"]) for g in genes_payload["genes"]}
        self.assertEqual(len(valid_gene_names), 17)
        valid_gene_names.add(str(forms_payload["infinity_gene"]["name"]))

        forms = forms_payload["forms"]
        self.assertGreaterEqual(len(forms), 15)

        seen_ids = set()
        for form in forms:
            fid = form["id"]
            self.assertNotIn(fid, seen_ids, f"Duplicate form id: {fid}")
            seen_ids.add(fid)

            for key in ("name", "tier", "element", "role", "ap_cost", "abilities", "notes", "recipes"):
                self.assertIn(key, form, f"{fid} missing {key}")
            self.assertTrue(form["recipes"], f"{fid} must have at least one recipe")

            seen_recipe_sets = set()
            for rec in form["recipes"]:
                genes = rec["genes"]
                self.assertTrue(1 <= len(genes) <= 3, f"{fid} recipe out of 1..3 gene bounds: {genes}")
                self.assertEqual(len(genes), len(set(genes)), f"{fid} duplicate gene in recipe: {genes}")
                for gname in genes:
                    self.assertIn(
                        gname,
                        valid_gene_names,
                        f"{fid} references unknown gene {gname!r}",
                    )
                recipe_sig = tuple(sorted(genes))
                self.assertNotIn(recipe_sig, seen_recipe_sets, f"{fid} duplicate recipe {genes}")
                seen_recipe_sets.add(recipe_sig)

        expected_forms = {
            "whelp",
            "fire_dragon",
            "ice_dragon",
            "thunder_dragon",
            "shadow_dragon",
            "radiant_dragon",
            "mutant",
            "pygmy",
            "warrior",
            "trygon",
            "behemoth",
            "mammoth",
            "myrmidon",
            "tiamat",
            "hybrid",
            "kaiser_berserk",
            "kaiser_controlled",
        }
        self.assertTrue(expected_forms.issubset(seen_ids))

    def test_wiki_dragon_forms_js_matches_json(self) -> None:
        raw_js = DRAGON_FORMS_JS.read_text(encoding="utf-8")
        marker = "window.DRAGON_FORMS_CATALOG ="
        self.assertIn(marker, raw_js)
        self.assertNotIn("import ", raw_js)
        self.assertNotIn("export ", raw_js)

        json_part = raw_js.split(marker, 1)[1].strip()
        if json_part.endswith(";"):
            json_part = json_part[:-1].strip()
        js_payload = json.loads(json_part)
        json_payload = json.loads(DRAGON_FORMS_JSON.read_text(encoding="utf-8"))
        self.assertEqual(js_payload, json_payload)


if __name__ == "__main__":
    unittest.main()
