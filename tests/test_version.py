import ast
from pathlib import Path
import re
import unittest

from genepool.version import DRAGON_FORM_TRACKS, VERSION

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestVersioningAndDocs(unittest.TestCase):
    def test_version_is_valid_semver(self):
        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+$")

    def test_randomizer_imports_version_from_genepool(self):
        source = (REPO_ROOT / "randomizer.py").read_text(encoding="utf-8")
        tree = ast.parse(source)

        imported = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "genepool.version"
            and any(alias.name == "VERSION" for alias in node.names)
            for node in tree.body
        )
        self.assertTrue(
            imported,
            "randomizer.py must import VERSION from genepool.version",
        )

        top_level_version_assigns = [
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "VERSION"
                for target in node.targets
            )
        ]
        self.assertEqual(
            top_level_version_assigns,
            [],
            "randomizer.py must not redefine VERSION locally",
        )

    def test_changelog_contains_current_version_heading(self):
        changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## [{VERSION}]", changelog)

    def test_genealogy_contains_all_dragon_form_tracks(self):
        genealogy = (REPO_ROOT / "genealogy.md").read_text(encoding="utf-8")
        for track in DRAGON_FORM_TRACKS:
            self.assertRegex(
                genealogy,
                rf"(?m)^##\s+{re.escape(track)}\b",
                f"genealogy.md must include a '## {track}' section",
            )


if __name__ == "__main__":
    unittest.main()
