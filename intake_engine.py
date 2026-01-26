import random
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional


# ============================================================
# Utilities
# ============================================================

def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def bounded_normal(mean: float, std: float, bounds: Tuple[float, float]) -> float:
    return clamp(random.gauss(mean, std), bounds[0], bounds[1])


def weighted_choice(weights: Dict[str, float]) -> str:
    total = sum(weights.values())
    r = random.uniform(0, total)
    acc = 0.0
    for k, w in weights.items():
        acc += w
        if acc >= r:
            return k
    return random.choice(list(weights.keys()))


# ============================================================
# Client Draft (raw market signal / ground truth)
# ============================================================

@dataclass
class ClientDraft:
    archetype: str
    variables: Dict[str, float]
    resistance: Dict[str, float]
    descriptors: Dict[str, str]


# ============================================================
# Intake Lead (what the therapist can actually see)
# ============================================================

@dataclass
class IntakeLead:
    id: int
    created_week: int
    age: int

    # ground truth (never shown directly)
    draft: ClientDraft

    # epistemic controls
    insight_level: int          # 1–5 (how much can be seen)
    clarity: float              # 0–1 (precision of signal)
    urgency: float              # 0–1 (decay rate)
    expires_in: int             # weeks remaining

    # player-facing filtered view
    visible: Dict[str, object]

    decision: Optional[str] = None  # accept / defer / refer


# ============================================================
# Archetype Biases (population ecology)
# ============================================================

ARCHETYPE_BIASES = {
    "crisis": {
        "acuity": (8.5, 1.0),
        "complexity": (8.0, 1.0),
        "fit": (0.3, 0.15),
        "volatility": (0.7, 0.15),
        "attachment": (0.5, 0.2),
    },
    "boutique": {
        "acuity": (5.0, 1.0),
        "complexity": (5.0, 1.0),
        "fit": (0.8, 0.1),
        "volatility": (0.3, 0.1),
        "attachment": (0.7, 0.15),
    },
    "generalist": {
        "acuity": (4.5, 1.2),
        "complexity": (4.5, 1.2),
        "fit": (0.5, 0.15),
        "volatility": (0.4, 0.15),
        "attachment": (0.5, 0.15),
    },
    "relational": {
        "acuity": (5.0, 1.0),
        "complexity": (6.0, 1.0),
        "fit": (0.6, 0.15),
        "volatility": (0.3, 0.1),
        "attachment": (0.85, 0.1),
    },
    "opportunistic": {
        "acuity": (3.5, 1.0),
        "complexity": (4.0, 1.0),
        "fit": (0.4, 0.15),
        "volatility": (0.2, 0.1),
        "attachment": (0.3, 0.15),
    },
}

# ============================================================
# Diversity enforcement
# Prevents monoculture intake weeks
# ============================================================

def enforce_diversity(
    drafts: List[ClientDraft],
    logger: Optional[object] = None,
) -> List[ClientDraft]:
    """
    Ensures intake pool is not all the same archetype.
    Soft correction only.
    """

    if not drafts:
        return drafts

    archetypes = [d.archetype for d in drafts]
    unique = set(archetypes)

    # If diversity already exists, do nothing
    if len(unique) > 1:
        return drafts

    # Otherwise, replace ONE draft
    idx = random.randrange(len(drafts))
    excluded = archetypes[0]

    choices = [a for a in ARCHETYPE_BIASES.keys() if a != excluded]
    if not choices:
        return drafts

    new_type = random.choice(choices)
    vars = sample_variables(new_type)

    drafts[idx] = ClientDraft(
        archetype=new_type,
        variables=vars,
        resistance=synthesize_resistance(vars),
        descriptors=derive_descriptors(vars),
    )

    if logger:
        logger.log_event(
            "INTAKE_DIVERSITY_CORRECTION",
            {
                "replaced_index": idx,
                "from": excluded,
                "to": new_type,
            },
        )

    return drafts

# ============================================================
# Archetype weighting (practice ecology feedback)
# ============================================================

def compute_archetype_weights(
    practice_state: Dict,
    logger: Optional[object] = None,
) -> Dict[str, float]:

    weights = {
        "crisis": 0.20,
        "boutique": 0.20,
        "generalist": 0.20,
        "relational": 0.20,
        "opportunistic": 0.20,
    }

    rating = practice_state.get("rating", 4.5)

    if rating < 4.0:
        weights["opportunistic"] += 0.15
        weights["relational"] -= 0.10

    if rating < 3.5:
        weights["crisis"] += 0.20
        weights["boutique"] -= 0.15

    if rating > 4.6:
        weights["boutique"] += 0.20
        weights["opportunistic"] -= 0.10

    if practice_state.get("avg_complexity", 0) > 6:
        weights["crisis"] += 0.15

    if practice_state.get("burnout", 0) > 40:
        weights["opportunistic"] += 0.15
        weights["relational"] -= 0.10

    focus = practice_state.get("specialty_focus", 0)
    weights["boutique"] += 0.20 * focus
    weights["generalist"] -= 0.10 * focus

    churn = practice_state.get("churn_rate", 0)
    weights["opportunistic"] += 0.25 * churn
    weights["relational"] -= 0.10 * churn

    for k in weights:
        weights[k] = max(0.05, weights[k])

    total = sum(weights.values())
    normalized = {k: v / total for k, v in weights.items()}

    if logger:
        logger.log_event(
            "INTAKE_WEIGHTS",
            {"practice_state": practice_state, "weights": normalized},
        )

    return normalized


# ============================================================
# Variable synthesis
# ============================================================

def sample_variables(archetype: str) -> Dict[str, float]:
    spec = ARCHETYPE_BIASES[archetype]
    out: Dict[str, float] = {}

    for name, (mean, std) in spec.items():
        bounds = (0, 10) if name in ("acuity", "complexity") else (0, 1)
        out[name] = bounded_normal(mean, std, bounds)

    return out


def synthesize_resistance(vars: Dict[str, float]) -> Dict[str, float]:
    acuity = vars["acuity"] / 10.0
    complexity = vars["complexity"] / 10.0
    volatility = vars["volatility"]
    attachment = vars["attachment"]
    fit = vars["fit"]

    return {
        "structure": clamp(volatility + complexity * 0.5, 0.0, 1.0),
        "pace": clamp(volatility * (1.0 - fit), 0.0, 1.0),
        "proximity": clamp((1.0 - attachment) + acuity * 0.3, 0.0, 1.0),
        "challenge": clamp(
            volatility * 0.6 + (1.0 - attachment) * 0.4, 0.0, 1.0
        ),
        "meaning": clamp(complexity * fit, 0.0, 1.0),
    }


def derive_descriptors(vars: Dict[str, float]) -> Dict[str, str]:
    return {
        "fit": (
            "High" if vars["fit"] > 0.7
            else "Moderate" if vars["fit"] > 0.4
            else "Low"
        ),
        "risk": (
            "High" if vars["acuity"] > 7 and vars["volatility"] > 0.6
            else "Moderate" if vars["acuity"] > 4
            else "Low"
        ),
    }


# ============================================================
# Insight-gated visibility (NEW)
# ============================================================

def visible_from_draft(
    draft: ClientDraft,
    *,
    insight_level: int,
    clarity: float,
) -> Dict[str, object]:
    """
    Returns the player-facing intake view.
    Insight gates *existence*.
    Clarity gates *precision*.
    """
    visible: Dict[str, object] = {
        "archetype": draft.archetype,
    }

    if insight_level >= 1:
        visible["presenting_risk"] = draft.descriptors.get("risk", "Unclear")

    if insight_level >= 2:
        visible["fit"] = draft.descriptors.get("fit", "Unknown")

    if insight_level >= 3:
        visible["acuity_estimate"] = round(
            draft.variables["acuity"] * clarity, 1
        )

    if insight_level >= 4:
        visible["complexity_estimate"] = round(
            draft.variables["complexity"] * clarity, 1
        )

    if insight_level >= 5:
        visible["resistance_profile"] = draft.resistance

    return visible


# ============================================================
# Draft → Lead transformation (augmented, not broken)
# ============================================================

def draft_to_lead(
    draft: ClientDraft,
    therapist,
    practice_state: Dict,
    *,
    lead_id: int,
    current_week: int,
) -> IntakeLead:

    profile = therapist.profile

    # --- clarity (unchanged logic)
    clarity = 0.35
    clarity += profile.assessment * 0.08
    clarity += profile.admin * 0.03
    clarity -= practice_state.get("burnout", 0) * 0.005
    clarity = clamp(clarity, 0.1, 1.0)

    # --- urgency (unchanged logic)
    urgency = 0.4
    urgency += draft.variables["volatility"] * 0.3
    urgency += max(0.0, 4.5 - practice_state.get("rating", 4.5)) * 0.15
    urgency = clamp(urgency, 0.2, 1.0)

    expires = int(3 + profile.admin * 0.5 - urgency * 2)
    expires = max(1, expires)

    insight_level = profile.max_client_insight()

    visible = visible_from_draft(
        draft=draft,
        insight_level=insight_level,
        clarity=clarity,
    )

    return IntakeLead(
        id=lead_id,
        created_week=current_week,
        age=0,
        draft=draft,
        insight_level=insight_level,
        clarity=clarity,
        urgency=urgency,
        expires_in=expires,
        visible=visible,
    )


# ============================================================
# Public entry
# ============================================================

def generate_intake_leads(
    practice_state: Dict,
    therapist,
    n_candidates: int = 3,
    logger: Optional[object] = None,
) -> List[IntakeLead]:

    weights = compute_archetype_weights(practice_state, logger)
    drafts: List[ClientDraft] = []

    for _ in range(n_candidates):
        archetype = weighted_choice(weights)
        vars = sample_variables(archetype)

        draft = ClientDraft(
            archetype=archetype,
            variables=vars,
            resistance=synthesize_resistance(vars),
            descriptors=derive_descriptors(vars),
        )

        drafts.append(draft)

        if logger:
            logger.log_event(
                "INTAKE_DRAFT",
                {
                    "archetype": archetype,
                    "variables": vars,
                },
            )

    # diversity safeguard preserved
    drafts = enforce_diversity(drafts, logger)

    leads = [
        draft_to_lead(
            d,
            therapist,
            practice_state,
            lead_id=i,
            current_week=practice_state.get("week", 0),
        )
        for i, d in enumerate(drafts)
    ]

    return leads
