import random
from enum import Enum
from collections import deque
from typing import List

from models import TherapistState, Client, FIT_MAP
from therapist import Therapist, Posture
from logger import SimLogger

from intake_engine import generate_intake_leads, IntakeLead
from insights import InsightEngine
from delivery import DeliveryPolicy
from clinical_resolver import ClinicalResolver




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
BURNOUT_RELIEF_ON_DROPOPOUT = 3.0  # (kept name consistent w your original intent)
BURNOUT_RELIEF_ON_DROPOUT = 3.0    # (actual variable used below)

BASE_INTAKE = 3
DROPOUT_INTAKE_PENALTY = 1.5
MIN_INTAKE = 0

# No-show mechanics
BASE_NO_SHOW_PROB = 0.05
PLATEAU_NO_SHOW_MULT = 0.08
BURNOUT_NO_SHOW_MULT = 0.005
NO_SHOW_BURNOUT = 2.0
NO_SHOW_CASH_LOSS = SESSION_PAY

INTERVENTION_SATISFACTION = {
    "crisis": {
        "contain": +0.15,
        "stabilize": +0.10,
        "push": -0.20,
    },
    "relational": {
        "stabilize": +0.10,
        "contain": +0.05,
        "push": -0.05,
    },
    "boutique": {
        "push": +0.10,
        "stabilize": +0.05,
        "contain": -0.05,
    },
    "generalist": {
        "stabilize": +0.05,
        "contain": +0.05,
        "push": -0.05,
    },
}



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
        self.resolver = ClinicalResolver(
        base_burnout_per_session=BASE_BURNOUT_PER_SESSION,
        base_acuity_improvement=BASE_ACUITY_IMPROVEMENT,
        stall_probability=STALL_PROBABILITY,
        base_no_show_prob=BASE_NO_SHOW_PROB,
        plateau_no_show_mult=PLATEAU_NO_SHOW_MULT,
        burnout_no_show_mult=BURNOUT_NO_SHOW_MULT,
)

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

        # Trainings live on profile (UI toggles these)
        self.therapist.profile.trainings = [
            {
                "id": "assessment",
                "name": "Assessment Fundamentals",
                "desc": "Reveals deeper client signal during intake.",
                "req": lambda p: p.assessment >= 2,
                "active": False,
            },
            {
                "id": "trauma",
                "name": "Trauma-Informed Practice",
                "desc": "Improves outcomes for complex clients.",
                "req": lambda p: p.depth >= 3,
                "active": False,
            },
            {
                "id": "systems",
                "name": "Systems & Case Management",
                "desc": "Improves retention and stability.",
                "req": lambda p: p.admin >= 4,
                "active": False,
            },
            {
                "id": "sustainability",
                "name": "Self-Regulation & Sustainability",
                "desc": "Reduces burnout accumulation.",
                "req": lambda p: p.capacity >= 3,
                "active": False,
            },
        ]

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
    # SESSION (resolver-driven)
    # --------------------------------------------------------
    def resolve_satisfaction(
        self,
        therapist,
        client,
        stance: str,
        intervention: str | None,
        fit: float,
        fit_conf: float,
        stall: bool,
    ):

        delta = 0.0

        # -----------------------
        # Stance FEELS
        # -----------------------
        if stance == "Protect":
            delta += random.uniform(0.02, 0.06)
        elif stance == "Push":
            delta += random.uniform(-0.05, 0.03)

        if therapist.posture == Posture.CONTAINMENT:
            delta += 0.01
        # -----------------------
        # Intervention EXPECTATION
        # -----------------------
        if intervention:
            pref = INTERVENTION_SATISFACTION.get(client.category, {})
            delta += pref.get(intervention, 0.0)

        # -----------------------
        # Stall penalty (felt)
        # -----------------------
        if stall and stance != "Protect":
            delta -= 0.05

        # -----------------------
        # Fit confidence noise
        # -----------------------
        noise = random.uniform(-0.1, 0.1) * (1.0 - fit_conf)
        delta += noise

        return max(-0.25, min(0.25, delta))

    

    def _resolve_session(self, client: Client):
        profile = self.therapist.profile
        acuity_before = client.acuity

        # Stance is set by UI (right-click), stored on client
        stance = getattr(client, "stance", "Neutral")

        # Resolver decides: no-show vs session, plus fit + stall dynamics
        outcome = self.resolver.resolve_session(
            therapist=self.therapist,
            client=client,
            burnout=self.state.burnout,
            stance=stance,
        )
        
        s_delta = self.resolve_satisfaction(
            therapist=self.therapist,
            client=client,
            stance=client.stance,
            intervention=None,  # or last intervention if you track it
            fit=outcome.fit,
            fit_conf=outcome.fit_confidence,
            stall=outcome.stall,
        )


        client.satisfaction = max(
            0.0,
            min(1.0, client.satisfaction + s_delta)
        )

        if client.satisfaction > 0.85:
            s_delta *= 0.6


        
        # -------------------------------
        # NO SHOW (keep your existing burn/cash policy)
        # -------------------------------
        if outcome.no_show:
            client.plateau = max(0, client.plateau + outcome.plateau_delta)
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

                    # extra telemetry so you can SEE what's happening
                    "no_show_prob": round(outcome.no_show_prob, 3),
                    "fit": round(outcome.fit, 3),
                    "fit_conf": round(outcome.fit_confidence, 3),
                    "stance": stance,
                },
            )

            # Practice-based learning: managing engagement leak
            profile.gain_stat_xp("assessment", 0.10)
            profile.gain_stat_xp("admin", 0.08)
            return

        # -------------------------------
        # NORMAL SESSION (resolver outputs)
        # -------------------------------
        client.acuity = max(0.0, client.acuity - outcome.applied_delta)
        client.plateau = max(0, client.plateau + outcome.plateau_delta)
        client.sessions += 1

        # burnout + cash apply here
        self.state.add_burnout(outcome.burnout_delta, self.therapist)
        self.state.earn_cash(SESSION_PAY)

        self.logger.log_event(
            "SESSION",
            {
                "week": self.week,
                "client_id": client.id,
                "category": client.category,
                "acuity_before": round(acuity_before, 2),
                "acuity_after": round(client.acuity, 2),

                # resolver-driven values
                "raw_delta": round(outcome.raw_delta, 3),
                "applied_delta": round(outcome.applied_delta, 3),
                "effectiveness_ratio": round(outcome.effectiveness_ratio, 2),
                "plateau": client.plateau,
                "burnout": round(self.state.burnout, 2),
                "satisfaction": round(client.satisfaction, 3),
                "satisfaction_delta": round(s_delta, 3),

                # extra telemetry (debuggable)
                "stall": outcome.stall,
                "stall_chance": round(outcome.stall_chance, 3),
                "no_show_prob": round(outcome.no_show_prob, 3),
                "fit": round(outcome.fit, 3),
                "fit_conf": round(outcome.fit_confidence, 3),
                "stance": stance,
                
            },
        )

        # Keep your existing XP drip (or expand later)
        profile.gain_stat_xp("capacity", 0.06)

        # Optional: preserve your old “stall vs movement” XP flavor
        if outcome.stall:
            profile.gain_stat_xp("adaptability", 0.15)
            profile.gain_stat_xp("assessment", 0.10)
        else:
            profile.gain_stat_xp("depth", 0.18)



    # --------------------------------------------------------
    # DROPOUTS
    # --------------------------------------------------------

    def _resolve_dropouts(self):
        profile = self.therapist.profile
        dropped = []

        for client in list(self.clients):
            # -----------------------
            # Baseline structural risk
            # -----------------------
            risk = plateau_dropout_risk(client.plateau)
            risk += profile.dropout_bias()

            # -----------------------
            # 🔑 Satisfaction modifier (this is the line you asked about)
            # -----------------------
            # Below ~0.5 feels bad → dropout accelerates
            # Above ~0.5 is protective
            risk += max(0.0, (0.5 - client.satisfaction)) * 0.4
            # -----------------------
            # Training effect: systems stabilize retention
            # -----------------------
            if profile.has_training("systems"):
                risk *= 0.88

            if client.satisfaction > 0.75:
                risk *= 0.95     

            # -----------------------
            # Clamp + roll
            # -----------------------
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

            # Practice-based learning: stabilizing systems + containment after loss
            profile.gain_stat_xp("admin", 0.35)
            profile.gain_stat_xp("stability", 0.25)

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
        """
        Generates intake leads for the current week.
        No auto-accept. UI decides.
        """
        if self.phase != Phase.INTAKE:
            return []

        start = len(self.logger.events)

        self.logger.log("WEEK", f"Week {self.week} intake begins.")

        # Optional: Assessment training increases "signal read"
        # We pass therapist as you already do; you can later read therapist.profile.has_training("assessment")
        # inside intake_engine to bump lead.clarity or reduce vagueness.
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
                "assessment_training": self.therapist.profile.has_training("assessment"),
            },
        )

        # Return to sessions phase (leads persist until UI clears them or they expire)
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
# descriptor fit = expectation, not truth
        expected_fit = FIT_MAP[d.descriptors["fit"].lower()]

        client = Client.from_intake(
            therapist=self.therapist,
            archetype=d.archetype,
            acuity=d.variables["acuity"],
            complexity=d.variables["complexity"],
            fit=expected_fit,   # seed only
            resistance=d.resistance,
        )

        # derive actual fit from therapist + client ecology
        stance = getattr(client, "stance", "Neutral")
        true_fit, fit_conf = self.resolver.compute_fit(
            self.therapist,
            client,
            stance=stance,
        )
        client.satisfaction = 0.6 + expected_fit * 0.3 + random.uniform(-0.05, 0.05)
        client.satisfaction = max(0.4, min(0.95, client.satisfaction))


        client.fit = true_fit
        client.fit_confidence = fit_conf  # optional but VERY useful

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

        # Practice-based learning: intake judgment trains admin + assessment
        p = self.therapist.profile
        p.gain_stat_xp("admin", 0.60)
        p.gain_stat_xp("assessment", 0.35)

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

    # --------------------------------------------------------
    # PRACTICE RATING
    # --------------------------------------------------------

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
        profile = self.therapist.profile

        # Base recovery
        self.state.recover()

        # 🔑 Training effect: Sustainability adds extra weekly recovery
        if profile.has_training("sustainability"):
            self.state.burnout = max(0.0, self.state.burnout - 2.0)
            profile.gain_stat_xp("stability", 0.20)

        self._update_practice_rating()

        leveled = profile.check_level_up()

        if leveled:
            self.logger.log_event(
                "LEVEL_UP",
                {
                    "week": self.week,
                    "level": profile.level,
                    "stat_points": profile.stat_points,
                    "reason": "Patterns consolidated",
                }
            )

        # --------------------------------------------------
        # Resolution XP (the grind)
        # --------------------------------------------------
        stable_clients = sum(1 for c in self.clients if c.plateau < 2)

        # Global XP (kept)
        profile.award_xp("capacity", stable_clients * 0.05)

        # Practice-based XP (new): staying afloat trains capacity/admin a bit
        profile.gain_stat_xp("capacity", stable_clients * 0.06)
        profile.gain_stat_xp("admin", 0.10)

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
        log_snapshot["xp"] = round(profile.xp, 2)
        log_snapshot["level"] = profile.level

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
