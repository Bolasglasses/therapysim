import pygame

# ============================================================
# CONFIG
# ============================================================

ROW_HEIGHT = 76
PADDING = 16
BASE_BAR_HEIGHT = 10
EVENT_Y = 44

COL_BG       = (18, 18, 18)
COL_ROW      = (28, 28, 28)
COL_PANEL    = (34, 34, 34)
COL_TEXT     = (235, 235, 235)
COL_MUTED    = (160, 160, 160)

COL_GOOD     = (120, 190, 150)
COL_WARN     = (220, 170, 90)
COL_BAD      = (220, 90, 90)
COL_ACCENT   = (130, 170, 230)

COL_BAR_BG   = (70, 70, 70)
COL_ACTIVE   = (90, 140, 220)

# ============================================================
# LEDGER STATE (persistent across draw calls)
# ============================================================

ledger = {}          # client_id -> record
scroll_offset = 0
last_week_seen = 0


# ============================================================
# EVENT GLYPHS (forensic symbols)
# ============================================================

EVENT_GLYPH = {
    "INTAKE": "●",
    "SESSION": "—",
    "NO_SHOW": "×",
    "INTERVENTION": "✚",
    "DROP": "✖",
}

EVENT_COLOR = {
    "INTAKE": COL_ACCENT,
    "SESSION": COL_MUTED,
    "NO_SHOW": COL_WARN,
    "INTERVENTION": COL_ACCENT,
    "DROP": COL_BAD,
}


# ============================================================
# LEDGER INGESTION
# ============================================================

def ingest_engine_state(engine):
    """
    One-way, append-only ingestion.
    Trusts engine + logger as ground truth.
    """
    global last_week_seen

    if engine.week <= last_week_seen:
        return

    last_week_seen = engine.week

    # --- Active clients ---
    for c in engine.clients:
        if c.id not in ledger:
            ledger[c.id] = {
                "id": c.id,
                "intake_week": engine.week,
                "exit_week": None,
                "status": "ACTIVE",

                "start_acuity": c.acuity,
                "last_acuity": c.acuity,

                "events": [(engine.week, "INTAKE")],
                "sessions": 0,
                "no_shows": 0,
                "interventions": 0,
                "revenue": 0,
                "max_plateau": 0,
            }

        rec = ledger[c.id]
        rec["last_acuity"] = c.acuity
        rec["max_plateau"] = max(rec["max_plateau"], c.plateau)

    # --- Parse logger events for this week ---
    for e in engine.logger.events:
        data = e.get("data", {})
        week = data.get("week")
        cid = data.get("client_id")

        if cid not in ledger or week != engine.week:
            continue

        rec = ledger[cid]

        if e["type"] == "SESSION":
            rec["sessions"] += 1
            rec["revenue"] += 100
            rec["events"].append((week, "SESSION"))

        elif e["type"] == "NO_SHOW":
            rec["no_shows"] += 1
            rec["events"].append((week, "NO_SHOW"))

        elif e["type"] == "CLIENT_DROPPED":
            rec["status"] = "DROPPED"
            rec["exit_week"] = week
            rec["events"].append((week, "DROP"))

    # --- Detect disappeared clients (safety net) ---
    active_ids = {c.id for c in engine.clients}
    for cid, rec in ledger.items():
        if rec["status"] == "ACTIVE" and cid not in active_ids:
            rec["status"] = "DROPPED"
            rec["exit_week"] = engine.week
            rec["events"].append((engine.week, "DROP"))


# ============================================================
# INPUT
# ============================================================

def handle_event(e):
    global scroll_offset
    if e.type == pygame.MOUSEWHEEL:
        scroll_offset -= e.y * 32
    scroll_offset = max(0, scroll_offset)


# ============================================================
# DRAW
# ============================================================

def draw(screen, font, small, rect, engine):
    ingest_engine_state(engine)

    x, y, w, h = rect
    pygame.draw.rect(screen, COL_PANEL, rect, border_radius=8)

    screen.blit(
        font.render("Client Ledger — Forensic Timeline", True, COL_TEXT),
        (x + PADDING, y + PADDING)
    )

    timeline_x = x + 300
    timeline_w = w - timeline_x - PADDING
    total_weeks = max(1, engine.week)

    y_cursor = y + 56 - scroll_offset

    for rec in sorted(ledger.values(), key=lambda r: r["intake_week"]):
        if y_cursor > y + h:
            break
        if y_cursor + ROW_HEIGHT < y:
            y_cursor += ROW_HEIGHT
            continue

        draw_row(
            screen,
            small,
            x + PADDING,
            y_cursor,
            w - PADDING * 2,
            rec,
            engine.week,
            timeline_x,
            timeline_w,
            total_weeks,
        )

        y_cursor += ROW_HEIGHT


# ============================================================
# ROW RENDER
# ============================================================

def draw_row(
    screen,
    font,
    x,
    y,
    w,
    rec,
    current_week,
    timeline_x,
    timeline_w,
    total_weeks,
):
    pygame.draw.rect(
        screen,
        COL_ROW,
        (x, y, w, ROW_HEIGHT - 6),
        border_radius=6
    )

    # --- Status ---
    status_col = COL_ACTIVE if rec["status"] == "ACTIVE" else COL_BAD
    end_week = rec["exit_week"] or current_week

    screen.blit(
        font.render(f"C{rec['id']}  {rec['status']}", True, status_col),
        (x + 10, y + 6)
    )

    screen.blit(
        font.render(
            f"W{rec['intake_week']} → W{end_week} ({end_week - rec['intake_week']}w)",
            True,
            COL_MUTED
        ),
        (x + 10, y + 28)
    )

    screen.blit(
        font.render(
            f"Sessions: {rec['sessions']}  No-shows: {rec['no_shows']}  Peak Plateau: {rec['max_plateau']}",
            True,
            COL_MUTED
        ),
        (x + 10, y + 48)
    )

    # --- Timeline base ---
    pygame.draw.rect(
        screen,
        COL_BAR_BG,
        (timeline_x, y + 34, timeline_w, BASE_BAR_HEIGHT),
        border_radius=4
    )

    start_px = timeline_x + int((rec["intake_week"] / total_weeks) * timeline_w)
    end_px   = timeline_x + int((end_week / total_weeks) * timeline_w)

    acu_delta = rec["last_acuity"] - rec["start_acuity"]
    bar_col = COL_BAD if rec["status"] == "DROPPED" else (
        COL_GOOD if acu_delta < -0.5 else COL_WARN
    )

    pygame.draw.rect(
        screen,
        bar_col,
        (
            start_px,
            y + 34 - 4,
            max(3, end_px - start_px),
            BASE_BAR_HEIGHT + 8,
        ),
        border_radius=4
    )

    # --- Event markers ---
    for wk, etype in rec["events"]:
        px = timeline_x + int((wk / total_weeks) * timeline_w)
        screen.blit(
            font.render(EVENT_GLYPH.get(etype, "·"), True, EVENT_COLOR.get(etype, COL_MUTED)),
            (px - 4, y + EVENT_Y)
        )

    # --- Right metrics ---
    screen.blit(
        font.render(
            f"A {rec['start_acuity']:.1f} → {rec['last_acuity']:.1f} ({acu_delta:+.1f})",
            True,
            COL_TEXT
        ),
        (timeline_x + timeline_w - 280, y + 6)
    )

    screen.blit(
        font.render(
            f"${rec['revenue']}",
            True,
            COL_TEXT
        ),
        (timeline_x + timeline_w - 280, y + 30)
    )
