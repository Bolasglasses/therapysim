import pygame
import random

# ============================================================
# CONFIG
# ============================================================

ROW_HEIGHT = 68
PADDING = 16
BASE_BAR_HEIGHT = 8
EVENT_MARKER_Y_OFFSET = 36

COL_BG     = (22, 22, 22)
COL_PANEL  = (34, 34, 34)
COL_TEXT   = (230, 230, 230)
COL_MUTED  = (145, 145, 145)
COL_GOOD   = (120, 180, 140)
COL_WARN   = (210, 160, 90)
COL_BAD    = (210, 80, 80)
COL_ACCENT = (120, 160, 220)
COL_BAR_BG = (60, 60, 60)

# ============================================================
# STATE
# ============================================================

clients = {}          # client_id -> record
scroll_offset = 0
last_recorded_week = None


# ============================================================
# INTERNAL HELPERS
# ============================================================

def acuity_color(delta):
    if delta <= -0.5:
        return COL_GOOD
    if delta >= 0.5:
        return COL_BAD
    return COL_WARN


def acuity_thickness(delta):
    return max(4, min(18, int(abs(delta) * 6)))


def event_color(event_type):
    return {
        "no_show": COL_WARN,
        "intervention": COL_ACCENT,
        "drop": COL_BAD,
        "graduate": COL_GOOD,
    }.get(event_type, COL_MUTED)


def event_glyph(event_type):
    return {
        "no_show": "◦",
        "intervention": "✚",
        "drop": "✖",
        "graduate": "★",
    }.get(event_type, "·")


# ============================================================
# RECORDING (WEEK-GATED)
# ============================================================

def ensure_client(c, week):
    if c.id not in clients:
        clients[c.id] = {
            "id": c.id,
            "intake_week": week,
            "exit_week": None,
            "exit_reason": None,

            "start_acuity": c.acuity,
            "last_acuity": c.acuity,

            "weeks_seen": 0,
            "revenue": 0,
            "last_week_billed": None,

            # forensic data
            "events": [],          # (week, type)
            "no_shows": 0,
            "interventions": 0,
            "max_plateau": 0,
        }


def update_from_engine(engine):
    global last_recorded_week

    if last_recorded_week == engine.week:
        return

    last_recorded_week = engine.week
    active_ids = set()

    for c in engine.clients:
        ensure_client(c, engine.week)
        rec = clients[c.id]

        rec["last_acuity"] = c.acuity
        rec["max_plateau"] = max(rec["max_plateau"], c.plateau)
        active_ids.add(c.id)

        # billing
        if rec["last_week_billed"] != engine.week:
            rec["weeks_seen"] += 1
            rec["revenue"] += 100
            rec["last_week_billed"] = engine.week

        # infer no-show (stress proxy)
        if c.plateau >= 4 and random.random() < 0.15:
            rec["no_shows"] += 1
            rec["events"].append((engine.week, "no_show"))

        # infer intervention
        if c.plateau <= 1 and rec["weeks_seen"] > 1:
            rec["interventions"] += 1
            rec["events"].append((engine.week, "intervention"))

    # detect exits
    for cid, rec in clients.items():
        if rec["exit_week"] is None and cid not in active_ids:
            rec["exit_week"] = engine.week
            rec["exit_reason"] = "dropped"
            rec["events"].append((engine.week, "drop"))


# ============================================================
# INPUT
# ============================================================

def handle_event(e):
    global scroll_offset
    if e.type == pygame.MOUSEWHEEL:
        scroll_offset -= e.y * 24
    elif e.type == pygame.KEYDOWN:
        if e.key == pygame.K_PAGEUP:
            scroll_offset -= 200
        elif e.key == pygame.K_PAGEDOWN:
            scroll_offset += 200

    scroll_offset = max(scroll_offset, 0)


# ============================================================
# DRAW
# ============================================================

def draw(screen, font, small, rect, engine):
    update_from_engine(engine)

    x, y, w, h = rect
    pygame.draw.rect(screen, COL_PANEL, rect, border_radius=8)

    screen.blit(
        font.render("Client Roster — Forensic Ledger", True, COL_TEXT),
        (x + PADDING, y + PADDING)
    )

    timeline_x = x + 260
    timeline_w = w - timeline_x - PADDING
    total_weeks = max(1, engine.week)

    y_cursor = y + 56 - scroll_offset

    for rec in sorted(clients.values(), key=lambda r: r["intake_week"]):
        if y_cursor > y + h:
            break
        if y_cursor + ROW_HEIGHT < y:
            y_cursor += ROW_HEIGHT
            continue

        draw_client_row(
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
# ROW
# ============================================================

def draw_client_row(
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
        COL_BG,
        (x, y, w, ROW_HEIGHT - 6),
        border_radius=6
    )

    # status
    if rec["exit_week"] is None:
        status = "ACTIVE"
        status_col = COL_MUTED
        end_week = current_week
    else:
        status = rec["exit_reason"].upper()
        status_col = COL_BAD
        end_week = rec["exit_week"]

    screen.blit(
        font.render(f"C{rec['id']}  {status}", True, status_col),
        (x + 8, y + 6)
    )

    screen.blit(
        font.render(
            f"W{rec['intake_week']} → W{end_week}  ({end_week - rec['intake_week']}w)",
            True,
            COL_MUTED
        ),
        (x + 8, y + 26)
    )

    screen.blit(
        font.render(
            f"Peak Plateau: {rec['max_plateau']} | No-shows: {rec['no_shows']} | Interventions: {rec['interventions']}",
            True,
            COL_MUTED
        ),
        (x + 8, y + 46)
    )

    # timeline
    pygame.draw.rect(
        screen,
        COL_BAR_BG,
        (timeline_x, y + 30, timeline_w, BASE_BAR_HEIGHT),
        border_radius=4
    )

    start_px = timeline_x + int((rec["intake_week"] / total_weeks) * timeline_w)
    end_px   = timeline_x + int((end_week / total_weeks) * timeline_w)

    acu_delta = rec["last_acuity"] - rec["start_acuity"]
    bar_col = COL_BAD if rec["exit_reason"] == "dropped" else acuity_color(acu_delta)
    bar_h = acuity_thickness(acu_delta)

    pygame.draw.rect(
        screen,
        bar_col,
        (
            start_px,
            y + 30 - (bar_h - BASE_BAR_HEIGHT) // 2,
            max(2, end_px - start_px),
            bar_h,
        ),
        border_radius=4
    )

    # event markers
    for wk, etype in rec["events"]:
        px = timeline_x + int((wk / total_weeks) * timeline_w)
        screen.blit(
            font.render(event_glyph(etype), True, event_color(etype)),
            (px - 4, y + EVENT_MARKER_Y_OFFSET)
        )

    # right metrics
    screen.blit(
        font.render(
            f"A {rec['start_acuity']:.1f} → {rec['last_acuity']:.1f} ({acu_delta:+.1f})",
            True,
            COL_TEXT
        ),
        (timeline_x + timeline_w - 260, y + 6)
    )

    screen.blit(
        font.render(
            f"${rec['revenue']}",
            True,
            COL_TEXT
        ),
        (timeline_x + timeline_w - 260, y + 30)
    )
