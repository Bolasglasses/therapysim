# therapist.py

from enum import Enum
from dataclasses import dataclass, field
import random
from typing import Dict, Set

from trainings import TRAINING_TREE


# ============================================================
# POSTURE
# ============================================================

class Posture(Enum):
    CONTAINMENT = "containment"
    # future: directive, exploratory, crisis, etc.


# ============================================================
# THERAPIST PROFILE
# ============================================================

@dataclass
class TherapistProfile:
    # ========================================================
    # PROGRESSION
    # ========================================================
    level: int = 1
    stat_points: int = 0
    xp: float = 0.0  # global XP (week resolution)

    # ========================================================
    # RPG STATS
    # ========================================================
    capacity: int = 1
    depth: int = 1
    stability: int = 1
    assessment: int = 1
    specialization: int = 1
    adaptability: int = 1
    luck: int = 1
    admin: int = 1

    # ========================================================
    # TRAININGS (NEW SYSTEM)
    # ========================================================
    active_trainings: Set[str] = field(default_factory=set)

    MAX_TRAININGS: int = 2

    # ========================================================
    # PER-STAT XP (practice-based growth)
    # ========================================================
    stat_xp: Dict[str, float] = field(default_factory=lambda: {
        "capacity": 0.0,
        "depth": 0.0,
        "stability": 0.0,
        "assessment": 0.0,
        "specialization": 0.0,
        "adaptability": 0.0,
        "luck": 0.0,
        "admin": 0.0,
    })

    # ========================================================
    # LEVELING CURVE
    # ========================================================
    LEVEL_XP = {
        1: 10,
        2: 18,
        3: 28,
        4: 40,
        5: 55,
        6: 72,
        7: 92,
        8: 115,
        9: 140,
    }

    # --------------------------------------------------------
    # TRAINING CONTROL
    # --------------------------------------------------------

    def has_training(self, training_id: str) -> bool:
        return training_id in self.active_trainings

    def can_activate_training(self, training_id: str) -> bool:
        if training_id in self.active_trainings:
            return False

        if training_id not in TRAINING_TREE:
            return False

        if len(self.active_trainings) >= self.MAX_TRAININGS:
            return False

        return TRAINING_TREE[training_id]["req"](self)

    def activate_training(self, training_id: str) -> bool:
        if not self.can_activate_training(training_id):
            return False

        self.active_trainings.add(training_id)
        return True

    # --------------------------------------------------------
    # TRAINING EFFECT RESOLUTION (CRITICAL)
    # --------------------------------------------------------

    def get_effect(self, key: str, default=None):
        """
        Aggregates effects across all active trainings.
        Numeric effects stack; others override.
        """
        val = default

        for tid in self.active_trainings:
            effects = TRAINING_TREE[tid].get("effects", {})
            if key not in effects:
                continue

            v = effects[key]
            if isinstance(v, (int, float)):
                val = (val or 0) + v
            else:
                val = v

        return val

    # --------------------------------------------------------
    # GLOBAL XP + LEVELING
    # --------------------------------------------------------

    def check_level_up(self) -> bool:
        needed = self.LEVEL_XP.get(self.level)
        if needed is None:
            return False

        if self.xp >= needed:
            self.xp -= needed
            self.level += 1
            self.stat_points += 1
            return True

        return False

    def award_xp(self, source: str, amount: float):
        self.xp += float(amount)

    # --------------------------------------------------------
    # PER-STAT XP (PRACTICE-BASED)
    # --------------------------------------------------------

    def stat_threshold(self, stat: str) -> float:
        current = getattr(self, stat, 1)
        return 10.0 + (current * 6.0)

    def gain_stat_xp(self, stat: str, amount: float) -> bool:
        if stat not in self.stat_xp:
            return False

        self.stat_xp[stat] += float(amount)
        threshold = self.stat_threshold(stat)

        if self.stat_xp[stat] >= threshold:
            self.stat_xp[stat] -= threshold
            setattr(self, stat, getattr(self, stat) + 1)
            return True

        return False

    # ========================================================
    # MODULATION HELPERS (ENGINE QUERIES THESE)
    # ========================================================

    def burnout_multiplier(self) -> float:
        base = max(
            0.6,
            1.0 - (self.capacity * 0.04) - (self.admin * 0.02),
        )
        return base * self.get_effect("burnout_per_session_mult", 1.0)

    def depth_multiplier(self) -> float:
        return 1.0 + (self.depth * 0.05)

    def variance_multiplier(self) -> float:
        spread = 0.05 + (self.luck * 0.03)
        return random.uniform(1.0 - spread, 1.0 + spread)

    def dropout_bias(self) -> float:
        return (self.stability * -0.02) + (self.luck * 0.01)

    # ========================================================
    # INSIGHT / VISIBILITY
    # ========================================================

    def max_client_insight(self) -> int:
        base = 1 + self.assessment // 2
        return max(base, self.get_effect("max_client_insight", base))

    # ========================================================
    # CAPABILITY UNLOCKS
    # ========================================================

    def can_hire(self) -> bool:
        return bool(self.get_effect("can_hire", False))

    def intake_capacity_bonus(self) -> int:
        return int(self.get_effect("intake_capacity", 0))


# ============================================================
# THERAPIST (WRAPPER)
# ============================================================

class Therapist:
    def __init__(self, posture: Posture):
        self.posture = posture
        self.profile = TherapistProfile()

    def train(self, training_id: str) -> bool:
        """
        Player-facing training action.
        """
        return self.profile.activate_training(training_id)
