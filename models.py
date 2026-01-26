from dataclasses import dataclass, field
import random
from client_insight import ClientInsight

# ============================================================
# Therapist State (mezzo layer)
# ============================================================

@dataclass
class TherapistState:
    burnout: float = 0.0
    cash: int = 0
    xp: float = 0.0      # effort / exposure / time
    training: int = 0

    def add_burnout(self, amount: float, therapist=None):
        if therapist:
            amount *= therapist.profile.burnout_multiplier()
        self.burnout = max(0.0, self.burnout + amount)

    def recover(self):
        self.burnout = max(0.0, self.burnout - 5.0)

    def earn_cash(self, amount: int):
        self.cash += amount

    def gain_xp(self, amount: float):
        """
        Effort accumulation only.
        No leveling.
        No conversion.
        """
        self.xp += amount

    def train(self, cost: int):
        self.cash -= cost
        self.training += 1


# ============================================================
# Client Model (practice-level abstraction)
# ============================================================

class Client:
    id_counter = 1

    def __init__(self, therapist):
        self.id = Client.id_counter
        self.insight = ClientInsight()
        self.stance = "Neutral"
        self.satisfaction = random.uniform(0.55, 0.65)

        Client.id_counter += 1

        # Identity
        self.category = random.choice(
            ["crisis", "generalist", "relational", "boutique"]
        )

        # Core state
        self.acuity = random.uniform(3.0, 8.0)
        self.complexity = random.uniform(3.0, 8.0)
        self.fit = 0.55

        # Longitudinal tracking
        self.sessions = 0
        self.plateau = 0
        self.plateau_pressure = 0
        self.satisfaction = 3  # drop-out threshold later

    @classmethod
    def from_intake(
        cls,
        therapist,
        archetype,
        acuity,
        complexity,
        fit,
        resistance,
    ):
        c = cls(therapist)
        c.category = archetype
        c.acuity = acuity
        c.complexity = complexity
        c.fit = fit
        return c


# ============================================================
# Fit descriptor → numeric map (used by intake)
# ============================================================

FIT_MAP = {
    "high": 0.8,
    "moderate": 0.5,
    "low": 0.3,
}
