# insights.py

from dataclasses import dataclass
from typing import Callable, Dict, List


# ============================================================
# Insight Definition
# ============================================================

@dataclass
class Insight:
    """
    A single narrative observation the system can surface.

    key       : unique identifier (fires once per run)
    domain    : conceptual bucket (burnout, reputation, plateau, etc.)
    severity  : 1–5 (soft → heavy); used later for pacing
    condition : function(snapshot) -> bool
    message   : player-facing text
    """
    key: str
    domain: str
    condition: Callable[[Dict], bool]
    message: str
    severity: int = 2


# ============================================================
# Insight Engine
# ============================================================

class InsightEngine:
    """
    Evaluates latent patterns in the simulation and emits
    narrative insights.

    Design rules:
    • Each insight fires at most once
    • Engine does not decide *when* to speak — only *what*
    • Snapshot is assumed to be a flat practice-level dict
    """

    def __init__(self):
        self.fired = set()
    def evaluate(self, snapshot: Dict, logger, policy, phase="WEEK_END"):
        """
        Evaluate all insight rules against the current snapshot.

        • Emits full DEBUG telemetry
        • Fires at most one insight per call
        • Separates eligibility, policy, and delivery
        """

        week = snapshot.get("week")

        for insight in INSIGHTS:

            already_fired = insight.key in self.fired
            severity = getattr(insight, "severity", 2)

            # --------------------------------------------------
            # 1️⃣ CONDITION CHECK (eligibility)
            # --------------------------------------------------
            try:
                eligible = insight.condition(snapshot)
            except KeyError:
                logger.log_event(
                    "INSIGHT_EVALUATED",
                    {
                        "week": week,
                        "insight": insight.key,
                        "severity": severity,
                        "phase": phase,
                        "eligible": False,
                        "blocked_by": "missing_snapshot_key",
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
            # 2️⃣ DELIVERY POLICY GATE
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
            # 3️⃣ FIRE (player-visible)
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

            self.fired.add(insight.key)
            policy.record_delivery(insight.key, week)

            break  # 🔒 One insight per evaluation

# ============================================================
# Insight Library
# ============================================================

INSIGHTS: List[Insight] = [

    # --------------------------------------------------------
    # Capacity & Attendance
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
    ),

    # --------------------------------------------------------
    # Reputation & Market Response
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
    ),

    Insight(
        key="fragile_reputation",
        domain="reputation",
        severity=4,
        condition=lambda s: s.get("rating", 5.0) < 3.5,
        message=(
            "Trust is thinning. Recovery will take longer than the decline did."
        ),
    ),

    # --------------------------------------------------------
    # Burnout & Entropy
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
    ),

    # --------------------------------------------------------
    # Plateau & Stagnation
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
    ),

    Insight(
        key="invisible_work",
        domain="plateau",
        severity=3,
        condition=lambda s: s.get("avg_plateau", 0) >= 3 and s.get("xp_delta", 0) < 5,
        message=(
            "You’re putting in the hours, but growth feels faint. "
            "Not all effort leaves a visible mark."
        ),
    ),

    # --------------------------------------------------------
    # Churn & Loss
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
    ),

    # --------------------------------------------------------
    # Stability Without Relief (important)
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
    ),
]
