import random
from enum import Enum
from collections import deque

from models import TherapistState, Client, FIT_MAP
from therapist import Therapist, Posture
from logger import SimLogger

from intake_engine import generate_intake_leads, IntakeLead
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
BASE_NO_SHOW_PROB = 0.05
PLATEAU_NO_SHOW_MULT = 0.08
BURNOUT_NO_SHOW_MULT = 0.005
NO_SHOW_BURNOUT = 2.0
NO_SHOW_CASH_LOSS = SESSION_PAY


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
    • Therapist profile modulates outcomes
    """

    def __init__(self):
        self.logger = SimLogger()
        self.recent_dropouts = deque(maxlen=4)
        self.insight_engine = InsightEngine()
        self.delivery_policy = DeliveryPolicy()
        self.reset()

    # --------------------------------------------------------
    # RESET
    # --------------------------------------------------------

    def reset(self):
        self.logger.clear()
        self.logger.log("SYSTEM", "New simulation started.")

        self.practice_rating = 4.5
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

        self.intake_leads: List[IntakeLead] = []
        self.waitlisted_leads: List[IntakeLead] = []

        self.logger.log(
            "WEEK",
            f"Week {self.week} begins with {len(self.clients)} active clients."
        )

    # --------------------------------------------------------
    # STEP
    # --------------------------------------------------------

    def step(self):
        start = len(self.logger.events)

        if self.phase == Phase.SESSIONS:
            if self.schedule:
                self._resolve_session(self.schedule.pop(0))
                return self.logger.events[start:]

            self._resolve_dropouts()
            self._end_week()
            self.phase = Phase.INTAKE
            return self.logger.events[start:]

        if self.phase == Phase.INTAKE:
            self.resolve_intake_and_advance()
            return self.logger.events[start:]

        return []

    # --------------------------------------------------------
    # SESSION
    # --------------------------------------------------------

    def _resolve_session(self, client: Client):
        acuity_before = client.acuity

        # -------------------------------
        # NO SHOW
        # -------------------------------
        no_show_prob = (
            BASE_NO_SHOW_PROB
            + client.plateau * PLATEAU_NO_SHOW_MULT
            + self.state.burnout * BURNOUT_NO_SHOW_MULT
        )
        no_show_prob = min(0.85, no_show_prob)

        if random.random() < no_show_prob:
            client.plateau += 1
            client.sessions += 1

            self.state.add_burnout(
                NO_SHOW_BURNOUT * (1 + client.plateau * 0.25),
                self.therapist
            )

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

        # -------------------------------
        # NORMAL SESSION
        # -------------------------------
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

        ratio = random.uniform(0.6, 0.7)
        ratio -= min(0.15, client.plateau * 0.03)
        ratio = max(0.45, ratio)

        if raw_delta > 0:
            applied_delta = raw_delta * ratio
        else:
            applied_delta = raw_delta * max(0.85, ratio)

        # 🔑 PROFILE MODULATION
        applied_delta *= self.therapist.profile.depth_multiplier()
        applied_delta *= self.therapist.profile.variance_multiplier()

        applied_delta = round(applied_delta, 2)

        client.acuity = max(0.0, client.acuity - applied_delta)
        client.plateau = max(0, client.plateau + plateau_delta)
        client.sessions += 1

        self.state.add_burnout(burnout_delta, self.therapist)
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
                "plateau": client.plateau,
                "burnout": round(self.state.burnout, 2),
            },
        )

    # --------------------------------------------------------
    # DROPOUTS
    # --------------------------------------------------------

    def _resolve_dropouts(self):
        dropped = []

        for client in list(self.clients):
            risk = plateau_dropout_risk(client.plateau)
            risk += self.therapist.profile.dropout_bias()
            risk = max(0.0, min(0.85, risk))

            if random.random() < risk:
                dropped.append(client)

        for client in dropped:
            self.clients.remove(client)
            self.weekly_dropouts += 1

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

        if dropped:
            self.recent_dropouts.append(len(dropped))
            self.logger.log_event(
                "DROPOUT_IMPACT",
                {
                    "week": self.week,
                    "weekly_dropouts": len(dropped),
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
        self.logger.log("WEEK", f"Week {self.week} intake begins.")

        drafts = generate_intake_pool(
            self.practice_state(),
            n_candidates=3,
            logger=self.logger,
        )

    def resolve_intake_and_advance(self):
        if self.phase != Phase.INTAKE:
            return []

        start = len(self.logger.events)

        self.logger.log("WEEK", f"Week {self.week} intake begins.")

        # 🔑 NEW: generate leads, not clients
        self.intake_leads = generate_intake_leads(
            practice_state=self.practice_state(),
            therapist=self.therapist,
            n_candidates=3,
            logger=self.logger,
        )

        self.logger.log_event(
            "INTAKE_LEADS_GENERATED",
            {
                "week": self.week,
                "count": len(self.intake_leads),
            },
        )

        # ⚠️ NO auto-accept
        self.phase = Phase.SESSIONS
        self.schedule = list(self.clients)

        self.logger.log(
            "WEEK",
            f"Week {self.week} begins with {len(self.clients)} active clients."
        )

        return self.logger.events[start:]


    def accept_intake(self, lead: IntakeLead):
        """
        Player-facing acceptance.
        Converts lead → client.
        """

        if len(self.clients) >= MAX_CLIENTS:
            self.logger.log_event(
                "INTAKE_REJECTED",
                {
                    "reason": "capacity_full",
                    "archetype": lead.draft.archetype,
                },
            )
            return False

        d = lead.draft
        fit = FIT_MAP[d.descriptors["fit"].lower()]

        client = Client.from_intake(
            therapist=self.therapist,
            archetype=d.archetype,
            acuity=d.variables["acuity"],
            complexity=d.variables["complexity"],
            fit=fit,
            resistance=d.resistance,
        )

        self.clients.append(client)
        lead.decision = "accepted"

        self.logger.log_event(
            "INTAKE_ACCEPTED",
            {
                "week": self.week,
                "archetype": d.archetype,
                "fit": d.descriptors["fit"],
                "clients_after": len(self.clients),
            },
        )

        return True

    def advance_intake_week(self):
        """
        Called at week end.
        Decays urgency and expires leads.
        """
        remaining = []

        for lead in self.intake_leads:
            lead.expires_in -= 1

            if lead.expires_in <= 0:
                lead.decision = "lost"
                self.logger.log_event(
                    "INTAKE_EXPIRED",
                    {
                        "archetype": lead.draft.archetype,
                    },
                )
            else:
                remaining.append(lead)

        self.intake_leads = remaining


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
    # WEEK END
    # --------------------------------------------------------

    def _end_week(self):
        self.state.recover()
        self._update_practice_rating()


        leveled = self.therapist.profile.check_level_up()

        if leveled:
            self.logger.log_event(
                "LEVEL_UP",
                {
                    "week": self.week,
                    "level": self.therapist.profile.level,
                    "stat_points": self.therapist.profile.stat_points,
                    "reason": "Patterns consolidated",
                }
            )



        # --------------------------------------------------
        # Resolution XP (the grind)
        # --------------------------------------------------
        stable_clients = sum(1 for c in self.clients if c.plateau < 2)

        # Tiny, flat progress for staying afloat
        self.therapist.profile.award_xp(
            "capacity",
            stable_clients * 0.05
        )

# --------------------------------------------------
# WEEK SNAPSHOT (INTERNAL vs LOGGING)
# --------------------------------------------------

        base_snapshot = {
            "week": self.week,
            "burnout": round(self.state.burnout, 2),
            "cash": self.state.cash,
            "clients": len(self.clients),
            "rating": self.practice_rating,
            "weekly_no_shows": self.weekly_no_shows,
            "weekly_dropouts": self.weekly_dropouts,
            "avg_plateau": round(
                sum(c.plateau for c in self.clients) / max(1, len(self.clients)), 2
            ),
        }

        # 🔑 INTERNAL snapshot (rich, not logged)
        insight_snapshot = dict(base_snapshot)
        insight_snapshot["therapist"] = self.therapist

        # 🧾 LOG snapshot (JSON-safe)
        log_snapshot = dict(base_snapshot)
        log_snapshot["xp"] = round(self.therapist.profile.xp, 2)
        log_snapshot["level"] = self.therapist.profile.level


        self.history.append(log_snapshot)
        self.logger.log_event("WEEK_END", log_snapshot)

        self.insight_engine.evaluate(
            snapshot=insight_snapshot,
            logger=self.logger,
            policy=self.delivery_policy,
            phase="WEEK_END",
        )


        self.weekly_no_shows = 0
        self.weekly_dropouts = 0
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
            "week": self.week, 
            "avg_complexity": round(avg_complexity, 2),
            "burnout": round(self.state.burnout, 2),
            "churn_rate": 0.0,
            "specialty_focus": self.state.training * 0.25,
            "rating": self.practice_rating,
        }
