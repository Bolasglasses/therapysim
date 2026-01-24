# therapist.py

from enum import Enum
from dataclasses import dataclass
import random


class Posture(Enum):
    CONTAINMENT = "containment"


# ============================================================
# Therapist Profile (RPG / Capability Layer)
# ============================================================


# FUTURE ADDRESSABLES (NOT YET IMPLEMENTED)
# ----------------------------------------
# • intake_rate_modifier
# • intake_quality_modifier
# • intervention_cooldown_modifier
# • intervention_effectiveness
# • burnout_recovery_rate
# • reputation_volatility
# • client_match_bias
# • plateau_resistance
# • training_time_reduction
# • credentialing_speed
# • staff_capacity


@dataclass
class TherapistProfile:
    # ========================================================
    # PROGRESSION
    # ========================================================
    level: int = 1
    stat_points: int = 0
    xp: float = 0.0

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
    # LEVELING CURVE (explicit, readable, tunable)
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

    def check_level_up(self) -> bool:
        """
        Checks whether accumulated XP crosses the current level threshold.
        Resolution-based. Single level at a time.
        """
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
        """
        Explicit XP grant.
        Source is semantic only (capacity, insight, breakthrough).
        """
        self.xp += amount

    # ========================================================
    # MODULATION HELPERS
    # ========================================================

    def burnout_multiplier(self) -> float:
        return max(
            0.6,
            1.0 - (self.capacity * 0.04) - (self.admin * 0.02),
        )

    def depth_multiplier(self) -> float:
        return 1.0 + (self.depth * 0.05)

    def variance_multiplier(self) -> float:
        spread = 0.05 + (self.luck * 0.03)
        return random.uniform(1.0 - spread, 1.0 + spread)

    def dropout_bias(self) -> float:
        return (self.stability * -0.02) + (self.luck * 0.01)

    def assessment_reveal_depth(self) -> int:
        return 1 + self.assessment // 2

    # ========================================================
    # HIDDEN UNLOCKS
    # ========================================================

    def can_hire(self) -> bool:
        return self.admin >= 6

    def can_credential(self) -> bool:
        return self.admin >= 4


# ============================================================
# Therapist (identity object)
# ============================================================

class Therapist:
    def __init__(self, posture: Posture):
        self.posture = posture
        self.profile = TherapistProfile()

    def train(self, cost: int):
        # Training logic later (Admin / cash / time gates)
        pass
