"""Single source of truth for Accursed Brood's release version and tracks.

``randomizer.py`` imports ``VERSION`` from here so CLI banners, spoiler logs,
Seed Manifests, and Run IDs stay synchronized. Chronological release notes live
in ``CHANGELOG.md``, and capability lineages by Dragon Form track live in
``genealogy.md``.
"""

VERSION = "1.2.0"

DRAGON_FORM_TRACKS = (
    "Whelp",
    "Dragon",
    "Behemoth",
    "Hybrid",
    "Kaiser",
)
