# insights.py
# ------------------------------------------------------------
# Narrative Insights + XP + (optional) Character Stat Effectors
# ------------------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple


# ============================================================
# Insight XP Curve (meaning > effort)
# Bigger rewards, as requested.
# ============================================================

INSIGHT_XP: Dict[int, float] = {
    1: 2.0,    # noticing something subtle
    2: 4.0,    # early pattern recognition
    3: 8.0,    # meaningful clinical reframing
    4: 14.0,   # corrective insight
    5: 22.0,   # practice-altering inflection
}


# ============================================================
# Insight Definition
# ============================================================

@dataclass
class Insight:
    """
    A single narrative observation the system can surface.

    key          : unique identifier (fires once per run)
    domain       : conceptual bucket (burnout, reputation, plateau, etc.)
    severity     : 1–5 (soft → heavy); used for pacing + XP weight
    condition    : function(snapshot) -> bool
    message      : player-facing text

    stat_effects : optional, permanent adjustments to therapist.profile stats
                  Example: {"depth": +1, "assessment": +1}

    temp_effects : optional, reserved for later (store now, implement later)
                  Example: {"dropout_risk": -0.10, "duration": 3}
    """
    key: str
    domain: str
    condition: Callable[[Dict], bool]
    message: str
    severity: int = 2
    stat_effects: Optional[Dict[str, int]] = None
    temp_effects: Optional[Dict[str, float]] = None


# ============================================================
# Insight Engine
# ============================================================

class InsightEngine:
    """
    Evaluates latent patterns in the simulation and emits narrative insights.

    Design rules:
    • Each insight fires at most once per run
    • Engine does not decide *when* to speak — only *what*
    • Snapshot is assumed to be a flat practice-level dict
    • Therapist object should be present in snapshot as "therapist"
      for XP/stat effectors to apply.
    """

    def __init__(self):
        self.fired = set()

    def evaluate(self, snapshot: Dict, logger, policy, phase: str = "WEEK_END"):
        """
        Evaluate all insight rules against the current snapshot.

        • Emits DEBUG telemetry
        • Fires at most one insight per call
        • Awards insight-based XP
        • Applies optional permanent stat effects (small, additive)
        """

        week = snapshot.get("week")
        therapist = snapshot.get("therapist")  # expected: Therapist instance

        for insight in INSIGHTS:
            already_fired = insight.key in self.fired
            severity = insight.severity

            # --------------------------------------------------
            # 1) CONDITION CHECK (eligibility)
            # --------------------------------------------------
            try:
                eligible = insight.condition(snapshot)
            except Exception as e:
                logger.log_event(
                    "INSIGHT_EVALUATED",
                    {
                        "week": week,
                        "insight": insight.key,
                        "severity": severity,
                        "phase": phase,
                        "eligible": False,
                        "blocked_by": "condition_exception",
                        "error": str(e),
                    },
                )
                continue

            logger.log_event(
                "INSIGHT_EVALUATED",
                {
                    "week": week,
                    "insight": insight.key,
                    "severity": severity,
                    "phase": phase,
                    "eligible": eligible,
                    "already_fired": already_fired,
                },
            )

            if not eligible or already_fired:
                continue

            # --------------------------------------------------
            # 2) DELIVERY POLICY GATE
            # --------------------------------------------------
            allowed, reason = policy.allow(
                insight=insight,
                snapshot=snapshot,
                phase=phase,
            )

            logger.log_event(
                "INSIGHT_POLICY",
                {
                    "week": week,
                    "insight": insight.key,
                    "allowed": allowed,
                    "reason": reason,
                },
            )

            if not allowed:
                logger.log_event(
                    "INSIGHT_PRIMED",
                    {
                        "week": week,
                        "insight": insight.key,
                        "blocked_by": reason,
                    },
                )
                continue

            # --------------------------------------------------
            # 3) FIRE (player-visible)
            # --------------------------------------------------
            logger.log_event(
                "INSIGHT_FIRED",
                {
                    "week": week,
                    "insight": insight.key,
                    "severity": severity,
                    "message": insight.message,
                },
            )
            logger.log("INSIGHT", insight.message)

            # --------------------------------------------------
            # 4) XP GRANT (understanding accrues here)
            # --------------------------------------------------
            if therapist is not None:
                xp_gain = INSIGHT_XP.get(severity, 4.0)

                # therapist.profile must implement award_xp(source, amount)
                therapist.profile.award_xp(
                    source=f"insight:{insight.domain}",
                    amount=xp_gain,
                )

                logger.log_event(
                    "INSIGHT_XP_GRANTED",
                    {
                        "week": week,
                        "insight": insight.key,
                        "domain": insight.domain,
                        "severity": severity,
                        "xp": xp_gain,
                    },
                )
            else:
                logger.log_event(
                    "INSIGHT_XP_SKIPPED",
                    {
                        "week": week,
                        "insight": insight.key,
                        "reason": "snapshot_missing_therapist",
                    },
                )

            # --------------------------------------------------
            # 5) STAT EFFECTORS (permanent, lightweight)
            # --------------------------------------------------
            if therapist is not None and insight.stat_effects:
                for stat, delta in insight.stat_effects.items():
                    profile = getattr(therapist, "profile", None) or getattr(therapist, "profile", None)
                    # In your code: therapist.profile exists (Therapist has .profile? You have Therapist.profile in __init__)
                    # Actually you currently have: Therapist.profile via TherapistProfile at Therapist.profile? You used therapist.profile in engine.
                    # Your current Therapist: self.profile = TherapistProfile() inside Therapist.__init__.
                    # So therapist.profile is correct.

                    if not hasattr(therapist.profile, stat):
                        logger.log_event(
                            "INSIGHT_STAT_SKIPPED",
                            {
                                "week": week,
                                "insight": insight.key,
                                "stat": stat,
                                "delta": delta,
                                "reason": "unknown_stat",
                            },
                        )
                        continue

                    before = getattr(therapist.profile, stat)
                    setattr(therapist.profile, stat, before + int(delta))

                    logger.log_event(
                        "INSIGHT_STAT_APPLIED",
                        {
                            "week": week,
                            "insight": insight.key,
                            "stat": stat,
                            "delta": int(delta),
                            "before": before,
                            "after": getattr(therapist.profile, stat),
                        },
                    )

            # --------------------------------------------------
            # 6) BOOKKEEPING
            # --------------------------------------------------
            self.fired.add(insight.key)
            policy.record_delivery(insight.key, week)

            break  # 🔒 One insight per evaluation


# ============================================================
# Insight Library
# Expanded + stat-effectored
# ============================================================

INSIGHTS: List[Insight] = [

    # --------------------------------------------------------
    # Growth / Underexposure (your “1 client → no growth” correction)
    # --------------------------------------------------------

    Insight(
        key="underexposed_practice",
        domain="growth",
        severity=3,
        condition=lambda s: (s.get("week", 0) >= 4 and s.get("clients", 0) <= 2),
        message=(
            "You’re stable — but underexposed. Low volume protects you from strain, "
            "but it also slows the kind of pattern learning that only repetition produces."
        ),
        stat_effects={"admin": +1, "capacity": +1},
    ),

    Insight(
        key="selective_growth",
        domain="growth",
        severity=2,
        condition=lambda s: (s.get("week", 0) >= 3 and 3 <= s.get("clients", 0) <= 4 and s.get("burnout", 0) < 25),
        message=(
            "You’re growing at a sustainable rate. This is where skill accrues without "
            "the system starting to punish you for existing."
        ),
        stat_effects={"depth": +1},
    ),

    # --------------------------------------------------------
    # Engagement / Attendance
    # --------------------------------------------------------

    Insight(
        key="no_show_pattern",
        domain="engagement",
        severity=2,
        condition=lambda s: s.get("weekly_no_shows", 0) >= 4,
        message=(
            "You’re running full, but fewer sessions are landing. "
            "Repeated no-shows often follow long plateaus and sustained strain."
        ),
        stat_effects={"assessment": +1},
    ),

    Insight(
        key="capacity_leak",
        domain="engagement",
        severity=3,
        condition=lambda s: s.get("weekly_no_shows", 0) >= 3 and s.get("clients", 0) >= 6,
        message=(
            "Your calendar looks full, but the work isn’t fully arriving. "
            "Capacity and reality have begun to drift."
        ),
        stat_effects={"admin": +1, "capacity": +1},
    ),

    Insight(
        key="attendance_drag",
        domain="engagement",
        severity=3,
        condition=lambda s: (s.get("weekly_no_shows", 0) >= 2 and s.get("avg_plateau", 0) >= 2.5),
        message=(
            "Engagement is thinning alongside stalled momentum. "
            "When change feels unlikely, attendance often becomes the first quiet protest."
        ),
        stat_effects={"assessment": +1, "adaptability": +1},
    ),

    # --------------------------------------------------------
    # Reputation / Market Response
    # --------------------------------------------------------

    Insight(
        key="rating_slide",
        domain="reputation",
        severity=3,
        condition=lambda s: s.get("rating", 5.0) < 3.8,
        message=(
            "Your reputation is slipping. The market responds quietly "
            "before it responds loudly."
        ),
        stat_effects={"stability": +1},
    ),

    Insight(
        key="fragile_reputation",
        domain="reputation",
        severity=4,
        condition=lambda s: s.get("rating", 5.0) < 3.5,
        message=(
            "Trust is thinning. Recovery will take longer than the decline did."
        ),
        stat_effects={"admin": +1, "assessment": +1},
    ),

    Insight(
        key="reputation_recovery",
        domain="reputation",
        severity=2,
        condition=lambda s: (s.get("week", 0) >= 6 and s.get("rating", 5.0) >= 4.6 and s.get("weekly_dropouts", 0) == 0 and s.get("weekly_no_shows", 0) == 0),
        message=(
            "Your practice is earning trust again. Clean weeks compound quietly — "
            "the way damage does, but in reverse."
        ),
        stat_effects={"admin": +1},
    ),

    # --------------------------------------------------------
    # Burnout / Entropy
    # --------------------------------------------------------

    Insight(
        key="burnout_entropy",
        domain="burnout",
        severity=2,
        condition=lambda s: s.get("burnout", 0) > 40,
        message=(
            "High strain doesn’t stop work from happening — "
            "it just makes progress harder to notice."
        ),
        stat_effects={"stability": +1},
    ),

    Insight(
        key="late_stage_strain",
        domain="burnout",
        severity=4,
        condition=lambda s: s.get("burnout", 0) > 55,
        message=(
            "You are operating past your sustainable range. "
            "The system will keep going, but something else will give."
        ),
        stat_effects={"adaptability": +1, "capacity": +1},
    ),

    Insight(
        key="recovery_skill",
        domain="burnout",
        severity=3,
        condition=lambda s: (s.get("week", 0) >= 5 and s.get("burnout", 0) < 20 and s.get("clients", 0) >= 4),
        message=(
            "You’ve built recovery skill — not just relief. "
            "This is the difference between luck and sustainability."
        ),
        stat_effects={"stability": +1, "admin": +1},
    ),

    # --------------------------------------------------------
    # Plateau / Stagnation
    # --------------------------------------------------------

    Insight(
        key="plateau_dominance",
        domain="plateau",
        severity=3,
        condition=lambda s: s.get("avg_plateau", 0) >= 2.5,
        message=(
            "Many clients are staying, but not moving. "
            "Stability can quietly turn into inertia."
        ),
        stat_effects={"assessment": +1, "adaptability": +1},
    ),

    Insight(
        key="invisible_work",
        domain="plateau",
        severity=3,
        condition=lambda s: s.get("avg_plateau", 0) >= 3,
        message=(
            "You’re putting in the hours, but growth feels faint. "
            "Not all effort leaves a visible mark."
        ),
        stat_effects={"depth": +1},
    ),

    Insight(
        key="breakthrough_window",
        domain="plateau",
        severity=4,
        condition=lambda s: (s.get("week", 0) >= 7 and s.get("avg_plateau", 0) < 1.5 and s.get("clients", 0) >= 4),
        message=(
            "Momentum is returning. When plateaus shrink, it’s usually because "
            "you found an intervention that fits — not because you tried harder."
        ),
        stat_effects={"depth": +1, "specialization": +1},
    ),

    # --------------------------------------------------------
    # Attrition / Loss
    # --------------------------------------------------------

    Insight(
        key="churn_cluster",
        domain="attrition",
        severity=4,
        condition=lambda s: s.get("weekly_dropouts", 0) >= 2,
        message=(
            "Clients are leaving in clusters now. "
            "Loss tends to arrive unevenly."
        ),
        stat_effects={"stability": +1, "admin": +1},
    ),

    Insight(
        key="quiet_exits",
        domain="attrition",
        severity=3,
        condition=lambda s: s.get("weekly_dropouts", 0) > 0 and s.get("rating", 5.0) >= 4.2,
        message=(
            "People are leaving without complaint. "
            "The quiet exits are the hardest to notice."
        ),
        stat_effects={"assessment": +1},
    ),

    Insight(
        key="early_dropout_paradox",
        domain="attrition",
        severity=3,
        condition=lambda s: (s.get("week", 0) >= 2 and s.get("weekly_dropouts", 0) > 0 and s.get("burnout", 0) < 25),
        message=(
            "A client left even though your strain is low. "
            "Sometimes dropout isn’t about performance — it’s about match, timing, or readiness."
        ),
        stat_effects={"stability": +1, "luck": +1},
    ),

    # --------------------------------------------------------
    # Stability without relief (the slow trap)
    # --------------------------------------------------------

    Insight(
        key="stable_unsustainable",
        domain="stability",
        severity=4,
        condition=lambda s: (
            s.get("clients", 0) >= 5
            and s.get("burnout", 0) > 40
            and s.get("weekly_dropouts", 0) == 0
        ),
        message=(
            "Nothing is actively failing — but nothing is easing either. "
            "This is how long-term strain takes hold."
        ),
        stat_effects={"adaptability": +1, "stability": +1},
    ),

    # --------------------------------------------------------
    # Cashflow / Practice economics (ties to your “incentivize growth” intent)
    # --------------------------------------------------------

    Insight(
        key="thin_cashflow",
        domain="economics",
        severity=3,
        condition=lambda s: (s.get("week", 0) >= 4 and s.get("cash", 0) < 500 and s.get("clients", 0) <= 3),
        message=(
            "Your clinical work is cleaner at this size — but the practice can’t breathe. "
            "Sustainability requires both quality and throughput."
        ),
        stat_effects={"admin": +1, "capacity": +1},
    ),
]


# ============================================================
# Helper: Snapshot Injection Reminder (optional)
# ============================================================
#
# In SimulationEngine._end_week(), include:
#
# snapshot = {
#   ...
#   "therapist": self.therapist,
# }
#
# Otherwise insight XP/stat effectors will log as skipped.
#
# ============================================================
