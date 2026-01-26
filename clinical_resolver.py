# clinical_resolver.py

import random
from dataclasses import dataclass
from typing import Tuple


# ------------------------------------------------------------
# Output container: engine consumes this and applies it
# ------------------------------------------------------------

@dataclass
class SessionOutcome:
    # attendance
    no_show: bool
    no_show_prob: float

    # movement
    stall: bool
    stall_chance: float

    # acuity deltas
    raw_delta: float
    applied_delta: float
    effectiveness_ratio: float

    # state changes
    plateau_delta: int
    burnout_delta: float

    # epistemics
    fit: float
    fit_confidence: float


# ------------------------------------------------------------
# Resolver (single physics authority)
# ------------------------------------------------------------

class ClinicalResolver:
    """
    The single authority for session dynamics.

    Inputs:
      - therapist profile
      - client state
      - current burnout
      - stance (Neutral / Push / Protect)

    Output:
      - SessionOutcome (pure numbers + flags)
    """

    def __init__(
        self,
        base_burnout_per_session: float = 1.2,
        base_acuity_improvement: float = 0.4,
        stall_probability: float = 0.35,
        base_no_show_prob: float = 0.05,
        plateau_no_show_mult: float = 0.08,
        burnout_no_show_mult: float = 0.005,
    ):
        self.base_burnout_per_session = base_burnout_per_session
        self.base_acuity_improvement = base_acuity_improvement
        self.stall_probability = stall_probability

        self.base_no_show_prob = base_no_show_prob
        self.plateau_no_show_mult = plateau_no_show_mult
        self.burnout_no_show_mult = burnout_no_show_mult

    # --------------------------------------------------------
    # Fit calculation (derived, stable)
    # --------------------------------------------------------

    def compute_fit(
        self,
        therapist,
        client,
        stance: str = "Neutral",
    ) -> Tuple[float, float]:
        """
        Returns (fit, confidence)

        fit:        0.1 .. 0.9
        confidence: 0.25 .. 0.95
        """
        p = therapist.profile

        depth = getattr(p, "depth", 0) / 10.0
        adaptability = getattr(p, "adaptability", 0) / 10.0
        capacity = getattr(p, "capacity", 0) / 10.0
        assessment = getattr(p, "assessment", 0) / 10.0

        acuity_n = client.acuity / 10.0
        complexity_n = client.complexity / 10.0

        cat = client.category

        if cat == "crisis":
            demand = 0.65 * acuity_n + 0.20 * complexity_n
            match = 0.30 * depth + 0.35 * adaptability + 0.35 * capacity
        elif cat == "boutique":
            demand = 0.25 * acuity_n + 0.65 * complexity_n
            match = 0.55 * depth + 0.25 * adaptability + 0.20 * capacity
        elif cat == "relational":
            demand = 0.35 * acuity_n + 0.55 * complexity_n
            match = 0.45 * depth + 0.35 * adaptability + 0.20 * capacity
        else:  # generalist
            demand = 0.40 * acuity_n + 0.35 * complexity_n
            match = 0.35 * depth + 0.35 * adaptability + 0.30 * capacity

        stance_bias = 0.0
        if stance == "Push":
            stance_bias = +0.05
        elif stance == "Protect":
            stance_bias = -0.05

        base_fit = 0.38 + 0.65 * match - 0.45 * demand + stance_bias


        fit_conf = (
            0.30
            + 0.35 * assessment
            + 0.25 * adaptability
            + min(0.20, therapist.profile.level * 0.04)
        )
        fit_conf = max(0.25, min(0.95, fit_conf))

        noise = random.uniform(-0.18, 0.18) * (1.0 - fit_conf)
        fit = base_fit + noise
        fit = max(0.1, min(0.9, fit))

        return fit, fit_conf

    # --------------------------------------------------------
    # Session resolution
    # --------------------------------------------------------

    def resolve_session(
        self,
        therapist,
        client,
        burnout: float,
        stance: str = "Neutral",
    ) -> SessionOutcome:

        p = therapist.profile
        fit, fit_conf = self.compute_fit(therapist, client, stance=stance)

        # -----------------------
        # No-show probability
        # -----------------------

        # -----------------------
        # No-show probability
        # -----------------------

        no_show_prob = (
            self.base_no_show_prob
            + client.plateau * self.plateau_no_show_mult
            + burnout * self.burnout_no_show_mult
        )
        no_show_prob += (0.6 - client.satisfaction) * 0.25

        # stance influences engagement tone
        if stance == "Protect":
            no_show_prob *= 0.92
        elif stance == "Push":
            no_show_prob *= 1.06

        # early-career grace window
        if therapist.profile.level <= 2:
            no_show_prob *= 0.75

        # clamp and roll
        no_show_prob = max(0.0, min(0.85, no_show_prob))
        no_show = random.random() < no_show_prob


        if no_show:
            return SessionOutcome(
                no_show=True,
                no_show_prob=no_show_prob,
                stall=True,
                stall_chance=1.0,
                raw_delta=0.0,
                applied_delta=0.0,
                effectiveness_ratio=0.0,
                plateau_delta=+1,
                burnout_delta=0.0,  # engine applies NO_SHOW_BURNOUT
                fit=fit,
                fit_confidence=fit_conf,
            )

        # -----------------------
        # Stall chance
        # -----------------------

        stall_chance = (
            self.stall_probability
            + client.complexity * 0.05
            + burnout * 0.006
            - fit * 0.45
        )

        if getattr(p, "has_training", None) and p.has_training("trauma"):
            stall_chance *= 0.85

        if stance == "Push":
            stall_chance *= 0.95
        elif stance == "Protect":
            stall_chance *= 1.06

        stall_chance = max(0.0, min(0.90, stall_chance))
        stall = random.random() < stall_chance

        # -----------------------
        # Raw delta + burnout
        # -----------------------

        if stall:
            raw_delta = random.uniform(-0.05, 0.10)
            plateau_delta = +1
            burnout_delta = self.base_burnout_per_session + 0.5
        else:
            raw_delta = self.base_acuity_improvement * fit
            plateau_delta = -1
            burnout_delta = self.base_burnout_per_session

        if stance == "Push":
            raw_delta *= 1.10
            burnout_delta *= 1.15
        elif stance == "Protect":
            raw_delta *= 0.92
            burnout_delta *= 0.88

        # -----------------------
        # Effectiveness ratio
        # -----------------------

        ratio = random.uniform(0.60, 0.70)
        ratio -= min(0.15, client.plateau * 0.03)
        ratio = max(0.45, ratio)

        if raw_delta > 0:
            applied_delta = raw_delta * ratio
        else:
            applied_delta = raw_delta * max(0.85, ratio)

        if getattr(p, "depth_multiplier", None):
            applied_delta *= p.depth_multiplier()
        if getattr(p, "variance_multiplier", None):
            applied_delta *= p.variance_multiplier()

        return SessionOutcome(
            no_show=False,
            no_show_prob=no_show_prob,
            stall=stall,
            stall_chance=stall_chance,
            raw_delta=round(raw_delta, 2),
            applied_delta=round(applied_delta, 2),
            effectiveness_ratio=round(ratio, 2),
            plateau_delta=plateau_delta,
            burnout_delta=float(burnout_delta),
            fit=fit,
            fit_confidence=fit_conf,
        )
