# delivery.py

from typing import Tuple
from insights import Insight


class DeliveryPolicy:
    """
    Controls when insights are allowed to surface.
    Silence is a feature, not a bug.
    """

    def __init__(self):
        self.last_delivery_week = None
        self.consecutive_weeks = 0

    def allow(
        self,
        insight: Insight,
        snapshot: dict,
        phase: str,
    ) -> Tuple[bool, str]:

        week = snapshot.get("week", 0)
        severity = getattr(insight, "severity", 2)  # safe default

        # --- Absolute silence phase ---
        if phase == "SILENT":
            return False, "silent_phase"

        # --- Critical override ---
        if severity >= 4:
            return True, "severity_override"

        # --- Cooldown enforcement ---
        if self.last_delivery_week is not None:
            weeks_since = week - self.last_delivery_week

            if severity <= 2 and weeks_since < 2:
                return False, "cooldown_low_severity"

            if severity == 3 and weeks_since < 1:
                return False, "cooldown_mid_severity"

        # --- Spam suppression ---
        if self.consecutive_weeks >= 2 and severity < 4:
            return False, "spam_guard"

        return True, "allowed"

    def record_delivery(self, insight_key: str, week: int):
        """
        Tracks delivery cadence, not eligibility.
        """

        if self.last_delivery_week == week - 1:
            self.consecutive_weeks += 1
        else:
            self.consecutive_weeks = 1

        self.last_delivery_week = week
