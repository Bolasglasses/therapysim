from dataclasses import dataclass, field
from typing import Dict, List


INSIGHT_TEXT = {
    1: "The client presents with a clear, stated concern.",
    2: "There are early signals of underlying stress patterns.",
    3: "Recurring dynamics are beginning to form.",
    4: "Core relational and behavioral loops are visible.",
    5: "The client’s internal system is unusually legible.",
}


@dataclass
class ClientInsight:
    """
    Progressive knowledge about a specific client.
    """
    revealed_level: int = 1
    notes: Dict[int, str] = field(default_factory=dict)

    def can_reveal(self, therapist) -> bool:
        max_allowed = therapist.profile.max_client_insight()
        return self.revealed_level < max_allowed

    def reveal_next(self, therapist) -> bool:
        if not self.can_reveal(therapist):
            return False

        self.revealed_level += 1
        self.notes[self.revealed_level] = INSIGHT_TEXT.get(
            self.revealed_level,
            "You notice something subtle but hard to name."
        )
        return True
