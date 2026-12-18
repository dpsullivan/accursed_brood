/* Generated from data/dragon_forms.json — classic <script> payload for file:// Companion Wiki (ADR 0002). */
window.DRAGON_FORMS_CATALOG = {
  "schema_version": 1,
  "project": "Accursed Brood",
  "_comment": "Canonical US Breath of Fire III Dragon Form 1-3 gene combination catalog (zero mutable ROM fields).",
  "infinity_gene": {
    "id": "infinity",
    "name": "Infinity",
    "tier": "Late",
    "location": "Caer Xhan (Fixed Story Gene — Not Randomized)",
    "description": "Ultimate story Dragon Gene unlocked in Caer Xhan. Used alone for Berserk Kaiser, or stabilized with Radiance + Trance (or Failure) for Controlled Kaiser."
  },
  "forms": [
    {
      "id": "whelp",
      "name": "Whelp",
      "tier": "Early",
      "element": "Elemental / Adaptive",
      "role": "Starter Dragon",
      "ap_cost": "10 AP (+5/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Whelp Breath",
        "Blind",
        "Elemental Breath"
      ],
      "notes": "Most single non-modifier genes (or any gene paired with Failure, except Infinity) yield Whelp. Inherits elemental breath when formed from Flame, Frost, Thunder, Shadow, or Radiance.",
      "recipes": [
        {
          "genes": [
            "Flame"
          ],
          "label": "Fire Whelp"
        },
        {
          "genes": [
            "Frost"
          ],
          "label": "Ice Whelp"
        },
        {
          "genes": [
            "Thunder"
          ],
          "label": "Thunder Whelp"
        },
        {
          "genes": [
            "Defender"
          ],
          "label": "Base Whelp"
        },
        {
          "genes": [
            "Thorn"
          ],
          "label": "Base Whelp"
        },
        {
          "genes": [
            "Eldritch"
          ],
          "label": "Base Whelp"
        },
        {
          "genes": [
            "Reverse"
          ],
          "label": "Base Whelp"
        },
        {
          "genes": [
            "Gross"
          ],
          "label": "Base Whelp"
        },
        {
          "genes": [
            "Shadow"
          ],
          "label": "Shadow Whelp"
        },
        {
          "genes": [
            "Radiance"
          ],
          "label": "Holy Whelp"
        },
        {
          "genes": [
            "???"
          ],
          "label": "Mystery Whelp"
        },
        {
          "genes": [
            "Failure"
          ],
          "label": "Failure Whelp"
        }
      ]
    },
    {
      "id": "fire_dragon",
      "name": "Fire Dragon",
      "tier": "Early",
      "element": "Fire",
      "role": "Elemental Attacker",
      "ap_cost": "16 AP (+8/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Flame Breath",
        "Fire Claws",
        "Frost"
      ],
      "notes": "Pair Flame with any secondary modifier gene (Defender, Eldritch, Thorn, Reverse, or Gross) for full adult Fire Dragon form.",
      "recipes": [
        {
          "genes": [
            "Flame",
            "Defender"
          ],
          "label": "Armored Fire"
        },
        {
          "genes": [
            "Flame",
            "Eldritch"
          ],
          "label": "Arcane Fire"
        },
        {
          "genes": [
            "Flame",
            "Thorn"
          ],
          "label": "Counter Fire"
        },
        {
          "genes": [
            "Flame",
            "Reverse"
          ],
          "label": "Swift Fire"
        },
        {
          "genes": [
            "Flame",
            "Gross"
          ],
          "label": "Heavy Fire"
        }
      ]
    },
    {
      "id": "ice_dragon",
      "name": "Ice Dragon",
      "tier": "Early",
      "element": "Frost",
      "role": "Elemental Attacker",
      "ap_cost": "16 AP (+8/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Frost Breath",
        "Ice Claws",
        "Frost"
      ],
      "notes": "Pair Frost with any secondary modifier gene for adult Ice Dragon form.",
      "recipes": [
        {
          "genes": [
            "Frost",
            "Defender"
          ],
          "label": "Armored Ice"
        },
        {
          "genes": [
            "Frost",
            "Eldritch"
          ],
          "label": "Arcane Ice"
        },
        {
          "genes": [
            "Frost",
            "Thorn"
          ],
          "label": "Counter Ice"
        },
        {
          "genes": [
            "Frost",
            "Reverse"
          ],
          "label": "Swift Ice"
        },
        {
          "genes": [
            "Frost",
            "Gross"
          ],
          "label": "Heavy Ice"
        }
      ]
    },
    {
      "id": "thunder_dragon",
      "name": "Thunder Dragon",
      "tier": "Mid",
      "element": "Thunder",
      "role": "Elemental Attacker",
      "ap_cost": "16 AP (+8/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Thunder Breath",
        "Bolt Claws",
        "Lightning"
      ],
      "notes": "Pair Thunder with any secondary modifier gene for adult Thunder Dragon form.",
      "recipes": [
        {
          "genes": [
            "Thunder",
            "Defender"
          ],
          "label": "Armored Thunder"
        },
        {
          "genes": [
            "Thunder",
            "Eldritch"
          ],
          "label": "Arcane Thunder"
        },
        {
          "genes": [
            "Thunder",
            "Thorn"
          ],
          "label": "Counter Thunder"
        },
        {
          "genes": [
            "Thunder",
            "Reverse"
          ],
          "label": "Swift Thunder"
        },
        {
          "genes": [
            "Thunder",
            "Gross"
          ],
          "label": "Heavy Thunder"
        }
      ]
    },
    {
      "id": "shadow_dragon",
      "name": "Shadow Dragon",
      "tier": "Late",
      "element": "Shadow / Death",
      "role": "Dark Attacker",
      "ap_cost": "18 AP (+9/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Shadow Breath",
        "Dark Claws",
        "Death"
      ],
      "notes": "Pair Shadow with a modifier gene (other than Trance or Failure) for Shadow Dragon.",
      "recipes": [
        {
          "genes": [
            "Shadow",
            "Defender"
          ],
          "label": "Armored Shadow"
        },
        {
          "genes": [
            "Shadow",
            "Eldritch"
          ],
          "label": "Arcane Shadow"
        },
        {
          "genes": [
            "Shadow",
            "Thorn"
          ],
          "label": "Counter Shadow"
        },
        {
          "genes": [
            "Shadow",
            "Reverse"
          ],
          "label": "Swift Shadow"
        }
      ]
    },
    {
      "id": "radiant_dragon",
      "name": "Radiant Dragon",
      "tier": "Late",
      "element": "Holy",
      "role": "Holy Attacker",
      "ap_cost": "18 AP (+9/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Holy Breath",
        "Shine Claws",
        "Kyrie"
      ],
      "notes": "Pair Radiance with a modifier gene for Radiant Dragon, or add Force/Infinity for higher tiers.",
      "recipes": [
        {
          "genes": [
            "Radiance",
            "Defender"
          ],
          "label": "Armored Radiant"
        },
        {
          "genes": [
            "Radiance",
            "Eldritch"
          ],
          "label": "Arcane Radiant"
        },
        {
          "genes": [
            "Radiance",
            "Thorn"
          ],
          "label": "Counter Radiant"
        },
        {
          "genes": [
            "Radiance",
            "Reverse"
          ],
          "label": "Swift Radiant"
        }
      ]
    },
    {
      "id": "mutant",
      "name": "Mutant",
      "tier": "Mid",
      "element": "Status / Elemental",
      "role": "Status Controller",
      "ap_cost": "14 AP (+7/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Venom Breath",
        "Dream Breath",
        "Stench"
      ],
      "notes": "Mutant alone or paired with elemental genes produces Mutant; pairing Mutant + ??? overrides into Pygmy.",
      "recipes": [
        {
          "genes": [
            "Mutant"
          ],
          "label": "Pure Mutant"
        },
        {
          "genes": [
            "Mutant",
            "Flame"
          ],
          "label": "Flame Mutant"
        },
        {
          "genes": [
            "Mutant",
            "Frost"
          ],
          "label": "Frost Mutant"
        },
        {
          "genes": [
            "Mutant",
            "Thunder"
          ],
          "label": "Thunder Mutant"
        }
      ]
    },
    {
      "id": "pygmy",
      "name": "Pygmy",
      "tier": "Mid",
      "element": "Fire / Chaos",
      "role": "Novelty Mini-Dragon",
      "ap_cost": "8 AP (+4/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Dragon Breath",
        "Magma Breath",
        "Snap"
      ],
      "notes": "Comical miniature dragon unlocked by combining Mutant + ???.",
      "recipes": [
        {
          "genes": [
            "Mutant",
            "???"
          ],
          "label": "Canonical Pygmy"
        }
      ]
    },
    {
      "id": "warrior",
      "name": "Warrior",
      "tier": "Mid",
      "element": "Physical / Adaptive",
      "role": "Humanoid Striker",
      "ap_cost": "20 AP (+10/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Gambit",
        "Aura",
        "Focus"
      ],
      "notes": "High-power physical humanoid dragon formed with Force (and optional element/modifier genes, without Trance).",
      "recipes": [
        {
          "genes": [
            "Force"
          ],
          "label": "Pure Warrior"
        },
        {
          "genes": [
            "Force",
            "Flame"
          ],
          "label": "Flame Warrior"
        },
        {
          "genes": [
            "Force",
            "Frost"
          ],
          "label": "Frost Warrior"
        },
        {
          "genes": [
            "Force",
            "Thunder"
          ],
          "label": "Thunder Warrior"
        },
        {
          "genes": [
            "Force",
            "Defender"
          ],
          "label": "Defender Warrior"
        },
        {
          "genes": [
            "Force",
            "Eldritch"
          ],
          "label": "Eldritch Warrior"
        },
        {
          "genes": [
            "Force",
            "Thorn"
          ],
          "label": "Thorn Warrior"
        },
        {
          "genes": [
            "Force",
            "Reverse"
          ],
          "label": "Swift Warrior"
        },
        {
          "genes": [
            "Force",
            "Radiance"
          ],
          "label": "Holy Warrior"
        },
        {
          "genes": [
            "Force",
            "Shadow"
          ],
          "label": "Shadow Warrior"
        }
      ]
    },
    {
      "id": "trygon",
      "name": "Trygon",
      "tier": "Mid",
      "element": "Fire / Frost / Thunder",
      "role": "Tri-Elemental Dragon",
      "ap_cost": "24 AP (+12/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Flame Breath",
        "Frost Breath",
        "Thunder Breath"
      ],
      "notes": "Combining all three core elemental genes (Flame + Frost + Thunder) forms Trygon.",
      "recipes": [
        {
          "genes": [
            "Flame",
            "Frost",
            "Thunder"
          ],
          "label": "Tri-Elemental Trygon"
        }
      ]
    },
    {
      "id": "behemoth",
      "name": "Behemoth",
      "tier": "Mid",
      "element": "Physical / Adaptive",
      "role": "Party-Absorb Heavy Tank",
      "ap_cost": "26 AP (+13/turn)",
      "party_absorb": true,
      "berserk": false,
      "abilities": [
        "Meteor Strike",
        "Blitz",
        "Charge"
      ],
      "notes": "Absorbs the whole party into a massive armored dragon with enormous HP and Meteor Strike.",
      "recipes": [
        {
          "genes": [
            "Miracle"
          ],
          "label": "Pure Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Flame"
          ],
          "label": "Flame Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Frost"
          ],
          "label": "Frost Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Thunder"
          ],
          "label": "Thunder Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Defender"
          ],
          "label": "Fortress Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Force"
          ],
          "label": "Power Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Radiance"
          ],
          "label": "Holy Behemoth"
        },
        {
          "genes": [
            "Miracle",
            "Shadow"
          ],
          "label": "Shadow Behemoth"
        }
      ]
    },
    {
      "id": "mammoth",
      "name": "Mammoth",
      "tier": "Mid",
      "element": "Physical / Earth",
      "role": "Golden Behemoth Variant",
      "ap_cost": "26 AP (+13/turn)",
      "party_absorb": true,
      "berserk": false,
      "abilities": [
        "Meteor Strike",
        "Blitz",
        "Charge"
      ],
      "notes": "Golden-brown Behemoth variant unlocked by Miracle + ??? (or Miracle + Gross).",
      "recipes": [
        {
          "genes": [
            "Miracle",
            "???"
          ],
          "label": "Canonical Mammoth"
        },
        {
          "genes": [
            "Miracle",
            "Gross"
          ],
          "label": "Heavy Mammoth"
        }
      ]
    },
    {
      "id": "myrmidon",
      "name": "Myrmidon",
      "tier": "Late",
      "element": "Physical / Multi-Element",
      "role": "Elite Humanoid Dragon",
      "ap_cost": "30 AP (+15/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Aura Breath",
        "Flame Strike",
        "Frost Strike",
        "Thunder Strike",
        "Holy Strike"
      ],
      "notes": "Upgraded Warrior form using Force + Trance; optional 3rd gene adds elemental affinity.",
      "recipes": [
        {
          "genes": [
            "Force",
            "Trance"
          ],
          "label": "Pure Myrmidon"
        },
        {
          "genes": [
            "Force",
            "Trance",
            "Flame"
          ],
          "label": "Flame Myrmidon"
        },
        {
          "genes": [
            "Force",
            "Trance",
            "Frost"
          ],
          "label": "Frost Myrmidon"
        },
        {
          "genes": [
            "Force",
            "Trance",
            "Thunder"
          ],
          "label": "Thunder Myrmidon"
        },
        {
          "genes": [
            "Force",
            "Trance",
            "Radiance"
          ],
          "label": "Holy Myrmidon"
        },
        {
          "genes": [
            "Force",
            "Trance",
            "Shadow"
          ],
          "label": "Shadow Myrmidon"
        },
        {
          "genes": [
            "Force",
            "Trance",
            "Eldritch"
          ],
          "label": "Arcane Myrmidon"
        }
      ]
    },
    {
      "id": "tiamat",
      "name": "Tiamat",
      "tier": "Late",
      "element": "Shadow / Death",
      "role": "Party-Absorb Dark Dragon",
      "ap_cost": "30 AP (+15/turn)",
      "party_absorb": true,
      "berserk": false,
      "abilities": [
        "Doom Breath",
        "Shadow Breath",
        "Venom Breath"
      ],
      "notes": "Absorbs the entire party; grants status immunity and lethal Doom Breath.",
      "recipes": [
        {
          "genes": [
            "Shadow",
            "Trance"
          ],
          "label": "Canonical Tiamat"
        },
        {
          "genes": [
            "Shadow",
            "Trance",
            "Defender"
          ],
          "label": "Armored Tiamat"
        },
        {
          "genes": [
            "Shadow",
            "Trance",
            "Miracle"
          ],
          "label": "Titan Tiamat"
        },
        {
          "genes": [
            "Shadow",
            "Trance",
            "Eldritch"
          ],
          "label": "Arcane Tiamat"
        }
      ]
    },
    {
      "id": "hybrid",
      "name": "Hybrid",
      "tier": "Late",
      "element": "Party-Dependent",
      "role": "Party Fusion Dragon",
      "ap_cost": "24 AP (+12/turn)",
      "party_absorb": true,
      "berserk": false,
      "abilities": [
        "Fusion Skills (Varies by Party)",
        "Elemental / Physical / Tech"
      ],
      "notes": "Fuses Ryu with active party members; specific appearance and skillset depend on party composition and companion genes.",
      "recipes": [
        {
          "genes": [
            "Fusion"
          ],
          "label": "Standard Fusion"
        },
        {
          "genes": [
            "Fusion",
            "Eldritch"
          ],
          "label": "Mage Hybrid"
        },
        {
          "genes": [
            "Fusion",
            "???"
          ],
          "label": "Tech Hybrid"
        },
        {
          "genes": [
            "Fusion",
            "Force"
          ],
          "label": "Brawler Hybrid"
        },
        {
          "genes": [
            "Fusion",
            "Thorn"
          ],
          "label": "Counter Hybrid"
        },
        {
          "genes": [
            "Fusion",
            "Reverse"
          ],
          "label": "Swift Hybrid"
        },
        {
          "genes": [
            "Fusion",
            "Radiance"
          ],
          "label": "Holy Hybrid"
        },
        {
          "genes": [
            "Fusion",
            "Shadow"
          ],
          "label": "Dark Hybrid"
        }
      ]
    },
    {
      "id": "kaiser_berserk",
      "name": "Kaiser (Berserk)",
      "tier": "Late",
      "element": "Holy / All",
      "role": "Uncontrollable Ultimate Dragon",
      "ap_cost": "40 AP (+20/turn)",
      "party_absorb": false,
      "berserk": true,
      "abilities": [
        "Kaiser Breath",
        "Howling",
        "Bonebreak",
        "Aura"
      ],
      "notes": "Using Infinity without Radiance + Trance (or Failure) unleashes Berserk Kaiser: immense stats, but AI-controlled and attacks indiscriminately.",
      "recipes": [
        {
          "genes": [
            "Infinity"
          ],
          "label": "Pure Infinity (Berserk)"
        },
        {
          "genes": [
            "Infinity",
            "Flame"
          ],
          "label": "Elemental Infinity (Berserk)"
        },
        {
          "genes": [
            "Infinity",
            "Force"
          ],
          "label": "Force Infinity (Berserk)"
        }
      ]
    },
    {
      "id": "kaiser_controlled",
      "name": "Kaiser (Controlled)",
      "tier": "Late",
      "element": "Holy / All",
      "role": "Controlled Ultimate Dragon",
      "ap_cost": "40 AP (+20/turn)",
      "party_absorb": false,
      "berserk": false,
      "abilities": [
        "Kaiser Breath",
        "Howling",
        "Bonebreak",
        "Ryu's Equipped Skills"
      ],
      "notes": "True Controlled Kaiser (Infinity + Radiance + Trance) grants full player control with maximum stats. Infinity + Failure yields a weaker controlled variant.",
      "recipes": [
        {
          "genes": [
            "Infinity",
            "Radiance",
            "Trance"
          ],
          "label": "True Controlled Kaiser"
        },
        {
          "genes": [
            "Infinity",
            "Failure"
          ],
          "label": "Weak Controlled Kaiser"
        }
      ]
    }
  ]
};
