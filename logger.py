from datetime import datetime
from pathlib import Path
import json


class SimLogger:
    def __init__(self, log_dir="logs"):
        # ----------------------------------------------------
        # In-memory buffers (AUTHORITATIVE for engine/UI)
        # ----------------------------------------------------
        self.lines = []     # human-readable log lines
        self.events = []    # structured telemetry events

        # ----------------------------------------------------
        # Run-scoped log files
        # ----------------------------------------------------
        Path(log_dir).mkdir(exist_ok=True)

        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        self.text_log = Path(log_dir) / f"sim_{self.run_id}.log"
        self.event_log = Path(log_dir) / f"sim_{self.run_id}.events.jsonl"

        # Ensure fresh files
        self.text_log.write_text("", encoding="utf-8")
        self.event_log.write_text("", encoding="utf-8")

    # ====================================================
    # HUMAN / NARRATIVE LOGGING
    # ====================================================

    def log(self, tag: str, message: str):
        """
        Human-readable, chronological log.
        Used for UI + debugging.
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{timestamp}] [{tag}] {message}"

        # In-memory
        self.lines.append(line)

        # On-disk
        with self.text_log.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

        return line

    # ====================================================
    # STRUCTURED TELEMETRY
    # ====================================================

    def log_event(self, event_type: str, data: dict):
        """
        Structured, machine-readable event.
        Used for RunState + analytics.
        """
        event = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "type": event_type,
            "data": data,
        }

        # In-memory (THIS is what the engine slices)
        self.events.append(event)

        # On-disk (immutable audit trail)
        with self.event_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

        return event

    # ====================================================
    # UTILITIES
    # ====================================================

    def dump(self):
        """Return in-memory human log (UI-safe)."""
        return "\n".join(self.lines)

    def clear(self):
        """
        Clears in-memory buffers only.
        Does NOT delete files — runs are immutable.
        """
        self.lines.clear()
        self.events.clear()
