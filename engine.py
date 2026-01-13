import random
from enum import Enum
from collections import deque

from models import TherapistState, Client, FIT_MAP
from therapist import Therapist, Posture
from logger import SimLogger
from intake_engine import generate_intake_pool
from insights import InsightEngine
from delivery import DeliveryPolicy


# ============================================================
# Tunables
# ============================================================

MAX_CLIENTS = 7
SESSION_PAY = 100

BASE_BURNOUT_PER_SESSION = 1.2
BASE_ACUITY_IMPROVEMENT = 0.4
STALL_PROBABILITY = 0.35

PLATEAU_THRESHOLD = 5
BASE_DROPOUT = 0.05
BURNOUT_RELIEF_ON_DROPOUT = 3.0

BASE_INTAKE = 3
DROPOUT_INTAKE_PENALTY = 1.5
MIN_INTAKE = 0

# No-show mechanics
BASE_NO_SHOW_PROB = 0.05          # baseline flakiness
PLATEAU_NO_SHOW_MULT = 0.08       # plateau makes ghosting more likely
BURNOUT_NO_SHOW_MULT = 0.005      # burned-out therapist destabilizes engagement
NO_SHOW_BURNOUT = 2.0             # harsher than a bad session
NO_SHOW_CASH_LOSS = SESSION_PAY  # explicit, painful



# ============================================================
# Phase
# ============================================================

class Phase(Enum):
    SESSIONS = "sessions"
    INTAKE = "intake"


# ============================================================
# Helpers
# ============================================================

def plateau_dropout_risk(plateau: int) -> float:
    if plateau < 3:
        return 0.0
    return min(0.85, BASE_DROPOUT * (plateau ** 1.6))


# ============================================================
# Simulation Engine
# ============================================================

class SimulationEngine:
    """
    Practice-level simulation engine.

    • Sessions are atomic
    • Time advances weekly
    • Plateau creates latent risk
    • Dropout feeds intake ecology
    """

    def __init__(self):
        self.logger = SimLogger()
        self.recent_dropouts = deque(maxlen=4)
        self.reset()
        self.insight_engine = InsightEngine()
        self.delivery_policy = DeliveryPolicy()
    # --------------------------------------------------------
    # Some HELPERS
    # --------------------------------------------------------

    def _no_show_probability(self, client: Client) -> float:
        """
        Hidden engagement failure.
        Player never sees this number directly.
        """
        p = BASE_NO_SHOW_PROB

        # Plateau erodes engagement
        p += client.plateau * PLATEAU_NO_SHOW_MULT

        # Therapist burnout leaks into the system
        p += self.therapist_state.burnout * BURNOUT_NO_SHOW_MULT

        return min(0.85, p)
    

    def _update_practice_rating(self):
        """
        Adjusts practice rating based on observed client behavior.
        Slow-moving, asymmetric (falls faster than it rises).
        """

        no_shows = self.weekly_no_shows
        dropouts = self.weekly_dropouts

        avg_plateau = (
            sum(c.plateau for c in self.clients) / len(self.clients)
            if self.clients else 0
        )

        delta = 0.0

        # Core penalties
        delta -= no_shows * 0.03
        delta -= dropouts * 0.08
        delta -= (avg_plateau / 10.0) * 0.02

        # Gentle recovery if week was clean
        if no_shows == 0 and dropouts == 0:
            delta += 0.02

        # Apply + clamp
        self.practice_rating = max(
            2.5,
            min(5.0, round(self.practice_rating + delta, 2))
        )

        self.logger.log_event(
            "PRACTICE_RATING_UPDATED",
            {
                "week": self.week,
                "rating": self.practice_rating,
                "delta": round(delta, 3),
                "no_shows": no_shows,
                "dropouts": dropouts,
                "avg_plateau": round(avg_plateau, 2),
            }
        )

        

    # --------------------------------------------------------
    # RESET
    # --------------------------------------------------------

    def reset(self):
        self.logger.clear()
        self.logger.log("SYSTEM", "New simulation started.")

        # Reputation / market perception (hidden early)
        self.practice_rating = 4.5   # range: 2.5 – 5.0

        # Weekly behavior counters (reset every week)
        self.weekly_no_shows = 0
        self.weekly_dropouts = 0

        Client.id_counter = 1

        self.week = 1
        self.phase = Phase.SESSIONS

        self.therapist = Therapist(posture=Posture.CONTAINMENT)
        self.state = TherapistState()

        self.clients = [Client(self.therapist) for _ in range(4)]
        self.waitlist = []

        self.schedule = list(self.clients)
        self.history = []

        self.logger.log(
            "WEEK",
            f"Week {self.week} begins with {len(self.clients)} active clients."
        )

    # --------------------------------------------------------
    # STEP
    # --------------------------------------------------------

    def step(self):
        """
        Resolve one meaningful unit:
        • a single session
        • or end-of-week transition
        """
        if self.phase != Phase.SESSIONS:
            return []

        start = len(self.logger.events)

        if self.schedule:
            self._resolve_session(self.schedule.pop(0))
            return self.logger.events[start:]

        # End-of-week resolution
        self._resolve_dropouts()
        self._end_week()
        self.phase = Phase.INTAKE

        return self.logger.events[start:]

    # --------------------------------------------------------
    # SESSION RESOLUTION
    # --------------------------------------------------------
    def _resolve_session(self, client: Client):
        acuity_before = client.acuity

        # --------------------------------
        # NO-SHOW CHECK (hidden engagement failure)
        # --------------------------------
        no_show_prob = (
            BASE_NO_SHOW_PROB
            + client.plateau * PLATEAU_NO_SHOW_MULT
            + self.state.burnout * BURNOUT_NO_SHOW_MULT
        )
        no_show_prob = min(0.85, no_show_prob)

        if random.random() < no_show_prob:
            # No-show consequences
            client.plateau += 1
            client.sessions += 1

            self.state.add_burnout(
                NO_SHOW_BURNOUT * (1 + client.plateau * 0.25)
            )

            # No cash, no XP, no acuity change
            self.weekly_no_shows += 1
            self.logger.log_event(
                "NO_SHOW",
                {
                    "week": self.week,
                    "client_id": client.id,
                    "category": client.category,
                    "plateau": client.plateau,
                    "burnout_after": round(self.state.burnout, 2),
                    "cash_lost": SESSION_PAY,
                },
            )
            return

        # --------------------------------
        # NORMAL SESSION RESOLUTION
        # --------------------------------
        fit = client.fit
        complexity = client.complexity
        burnout = self.state.burnout

        stall_chance = (
            STALL_PROBABILITY
            + complexity * 0.05
            + burnout * 0.01
            - fit * 0.4
        )
        stall = random.random() < min(0.9, stall_chance)

        if stall:
            acuity_delta = random.uniform(-0.05, 0.1)
            plateau_delta = 1
            burnout_delta = BASE_BURNOUT_PER_SESSION + 0.5
        else:
            acuity_delta = BASE_ACUITY_IMPROVEMENT * fit
            plateau_delta = -1
            burnout_delta = BASE_BURNOUT_PER_SESSION

        raw_delta = round(acuity_delta, 2)

        ratio = random.uniform(0.6, 0.7)  # 60–70% effectiveness
        ratio -= min(0.15, client.plateau * 0.03)
        ratio = max(0.45, ratio)
        if raw_delta > 0:
            applied_delta = raw_delta * ratio
        else:
            applied_delta = raw_delta * max(0.85, ratio)

        applied_delta = round(applied_delta, 2)


        client.acuity = max(0, client.acuity - applied_delta)

        client.plateau = max(0, client.plateau + plateau_delta)
        client.sessions += 1

        self.state.add_burnout(burnout_delta)
        self.state.gain_xp(complexity / 2)
        self.state.earn_cash(SESSION_PAY)

        self.logger.log_event(
            "SESSION",
            {
                "week": self.week,
                "client_id": client.id,
                "category": client.category,
                "acuity_before": round(acuity_before, 2),
                "acuity_after": round(client.acuity, 2),
                "raw_delta": round(raw_delta, 3),
                "applied_delta": round(applied_delta, 3),
                "effectiveness_ratio": round(ratio, 2),
                "attenuation_mode": "positive" if raw_delta > 0 else "negative",
                "plateau": client.plateau,
                "burnout": round(self.state.burnout, 2),
            },
        )



    # --------------------------------------------------------
    # DROPOUT
    # --------------------------------------------------------

    def _resolve_dropouts(self):
        dropped = []
        weekly = 0

        for client in list(self.clients):
            risk = plateau_dropout_risk(client.plateau)
            if random.random() < risk:
                dropped.append(client)

        for client in dropped:
            self.clients.remove(client)
            self.weekly_dropouts += 1

            weekly += 1

            self.state.burnout = max(
                0.0,
                self.state.burnout - BURNOUT_RELIEF_ON_DROPOUT
            )

            self.logger.log_event(
                "CLIENT_DROPPED",
                {
                    "week": self.week,
                    "client_id": client.id,
                    "category": client.category,
                    "plateau": client.plateau,
                    "burnout_after": round(self.state.burnout, 1),
                    "clients_after": len(self.clients),
                },
            )

        if weekly > 0:
            self.recent_dropouts.append(weekly)
            self.logger.log_event(
                "DROPOUT_IMPACT",
                {
                    "week": self.week,
                    "weekly_dropouts": weekly,
                    "recent_dropouts": list(self.recent_dropouts),
                },
            )

    # --------------------------------------------------------
    # INTAKE
    # --------------------------------------------------------

    def intake_capacity(self):
        avg = (
            sum(self.recent_dropouts) / len(self.recent_dropouts)
            if self.recent_dropouts else 0
        )
        penalty = int(avg * DROPOUT_INTAKE_PENALTY)
        return max(MIN_INTAKE, BASE_INTAKE - penalty)

    def resolve_intake_and_advance(self):
        if self.phase != Phase.INTAKE:
            return []

        start = len(self.logger.events)

        self.logger.log("WEEK", f"Week {self.week} intake begins.")

        drafts = generate_intake_pool(
            self.practice_state(),
            n_candidates=3,
            logger=self.logger,
        )

        for draft in drafts:
            if len(self.clients) < MAX_CLIENTS:
                fit = FIT_MAP[draft.descriptors["fit"].lower()]
                client = Client.from_intake(
                    therapist=self.therapist,
                    archetype=draft.archetype,
                    acuity=draft.variables["acuity"],
                    complexity=draft.variables["complexity"],
                    fit=fit,
                    resistance=draft.resistance,
                )
                self.clients.append(client)
                decision = "accepted"
            else:
                self.waitlist.append(draft)
                decision = "waitlisted"

            self.logger.log_event(
                "INTAKE_DECISION",
                {
                    "week": self.week,
                    "decision": decision,
                    "archetype": draft.archetype,
                    "fit": draft.descriptors["fit"].lower(),
                    "clients_after": len(self.clients),
                },
            )

        self.phase = Phase.SESSIONS
        self.schedule = list(self.clients)

        self.logger.log(
            "WEEK",
            f"Week {self.week} begins with {len(self.clients)} active clients."
        )

        return self.logger.events[start:]

    # --------------------------------------------------------
    # WEEK END
    # --------------------------------------------------------

    def _end_week(self):
        # Therapist recovery
        self.state.recover()

        # Update market reputation BEFORE snapshot
        self._update_practice_rating()

        # 📸 Snapshot of the week that just happened
        snapshot = {
            "week": self.week,
            "burnout": round(self.state.burnout, 2),
            "cash": self.state.cash,
            "xp": round(self.state.xp, 2),
            "clients": len(self.clients),
            "rating": self.practice_rating,

            # 🔑 Insight-relevant signals
            "weekly_no_shows": self.weekly_no_shows,
            "weekly_dropouts": self.weekly_dropouts,
            "avg_plateau": round(sum(c.plateau for c in self.clients) / max(1, len(self.clients)), 2)
        }

        self.history.append(snapshot)
        self.logger.log_event("WEEK_END", snapshot)

        # 🧠 Deliver insights BEFORE counters reset
        self.insight_engine.evaluate(
            snapshot=snapshot,
            logger=self.logger,
            policy=self.delivery_policy,
            phase="WEEK_END",
        )

        # 🔄 Reset weekly counters AFTER insights
        self.weekly_no_shows = 0
        self.weekly_dropouts = 0

        # Advance time
        self.week += 1

    # --------------------------------------------------------
    # PRACTICE STATE
    # --------------------------------------------------------

    def practice_state(self):
        avg_complexity = (
            sum(c.complexity for c in self.clients) / len(self.clients)
            if self.clients else 0.0
        )

        return {
            "avg_complexity": round(avg_complexity, 2),
            "burnout": round(self.state.burnout, 2),
            "churn_rate": 0.0,  # intentional placeholder
            "specialty_focus": self.state.training * 0.25,
            "rating": self.practice_rating,   # 🔥 NEW
        }


