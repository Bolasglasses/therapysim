TRAINING_TREE = {

    # ======================================================
    # CLINICAL INSIGHT — Seeing clearly
    # ======================================================

    "assessment_fundamentals": {
        "name": "Assessment Fundamentals",
        "track": "clinical_insight",
        "tier": 1,
        "req": lambda p: p.assessment >= 2,
        "effects": {
            "max_client_insight": 1,
        },
        "desc": (
            "You reliably identify presenting problems and basic risk factors. "
            "Intake stops feeling like guesswork."
        ),
    },

    "formulation_skill": {
        "name": "Case Formulation",
        "track": "clinical_insight",
        "tier": 2,
        "req": lambda p: p.assessment >= 4 and p.depth >= 3,
        "effects": {
            "max_client_insight": 3,
        },
        "desc": (
            "You recognize patterns beneath the story. "
            "Plateau risk and resistance become visible early."
        ),
    },

    "diagnostic_precision": {
        "name": "Diagnostic Precision",
        "track": "clinical_insight",
        "tier": 3,
        "req": lambda p: p.assessment >= 7 and p.specialization >= 3,
        "effects": {
            "max_client_insight": 4,
            "intake_mismatch_penalty": -0.4,
        },
        "desc": (
            "You see leverage points others miss. "
            "Mismatched clients rarely slip through."
        ),
    },

    # ======================================================
    # INTERVENTION MASTERY — Creating movement
    # ======================================================

    "intervention_basics": {
        "name": "Intervention Basics",
        "track": "intervention_mastery",
        "tier": 1,
        "req": lambda p: p.depth >= 2,
        "effects": {
            "intervention_cooldown": -1,
        },
        "desc": (
            "You intervene deliberately rather than reactively."
        ),
    },

    "rupture_and_repair": {
        "name": "Rupture & Repair",
        "track": "intervention_mastery",
        "tier": 2,
        "req": lambda p: p.depth >= 4 and p.adaptability >= 3,
        "effects": {
            "multi_intervention_max": 2,
            "intervention_burnout_mult": 0.9,
        },
        "desc": (
            "You can intervene across multiple clients when patterns align — "
            "but it costs you."
        ),
    },

    "precision_interventions": {
        "name": "Precision Interventions",
        "track": "intervention_mastery",
        "tier": 3,
        "req": lambda p: p.depth >= 7 and p.stability >= 5,
        "effects": {
            "multi_intervention_max": 3,
            "intervention_cooldown": -2,
        },
        "desc": (
            "You strike rarely, but decisively. "
            "Failure is expensive."
        ),
    },

    # ======================================================
    # PRACTICE SYSTEMS — Scaling responsibly
    # ======================================================

    "admin_fluency": {
        "name": "Administrative Fluency",
        "track": "practice_systems",
        "tier": 1,
        "req": lambda p: p.admin >= 2,
        "effects": {
            "intake_capacity": +1,
        },
        "desc": (
            "You stop leaking energy to chaos."
        ),
    },

    "systems_and_delegation": {
        "name": "Systems & Delegation",
        "track": "practice_systems",
        "tier": 2,
        "req": lambda p: p.admin >= 5 and p.capacity >= 4,
        "effects": {
            "can_hire": True,
            "intake_pool_mult": 2.0,
        },
        "desc": (
            "You can grow beyond yourself — and lose some control."
        ),
    },

    "organizational_leadership": {
        "name": "Organizational Leadership",
        "track": "practice_systems",
        "tier": 3,
        "req": lambda p: p.admin >= 8 and p.stability >= 6,
        "effects": {
            "max_clinicians": +2,
            "reputation_volatility": +0.2,
        },
        "desc": (
            "You run a system, not a caseload."
        ),
    },

    # ======================================================
    # SUSTAINABILITY — Endurance & restraint
    # ======================================================

    "self_regulation": {
        "name": "Self-Regulation",
        "track": "sustainability",
        "tier": 1,
        "req": lambda p: p.capacity >= 2,
        "effects": {
            "burnout_per_session_mult": 0.9,
        },
        "desc": (
            "You recover faster than you drain."
        ),
    },

    "load_management": {
        "name": "Load Management",
        "track": "sustainability",
        "tier": 2,
        "req": lambda p: p.capacity >= 4 and p.stability >= 3,
        "effects": {
            "burnout_floor": -5,
            "burnout_spike_resistance": 0.8,
        },
        "desc": (
            "You notice strain before it breaks you."
        ),
    },

    "career_longevity": {
        "name": "Career Longevity",
        "track": "sustainability",
        "tier": 3,
        "req": lambda p: p.capacity >= 7 and p.stability >= 6,
        "effects": {
            "burnout_decay_bonus": +2.0,
        },
        "desc": (
            "You are built to last — but not to sprint."
        ),
    },
}
