# main_ui.py
# Mouse-first tabs + clickable week board + intervention menu
# Faithful version — ONLY fixes cooldown clarity, nothing else

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))

import pygame
from collections import deque

from engine import SimulationEngine
import hist_ui
import char_sheet
import intake_ui


# ============================================================
# CONFIG
# ============================================================

WIDTH, HEIGHT = 1120, 720
FPS = 60
WEEK_DURATION = 2.5

COL_BG     = (16, 16, 16)
COL_PANEL  = (34, 34, 34)
COL_TEXT   = (230, 230, 230)
COL_MUTED  = (145, 145, 145)
COL_ACCENT = (120, 160, 220)
COL_WARN   = (210, 160, 90)
COL_DANGER = (210, 80, 80)
COL_GOOD   = (120, 180, 140)


# ============================================================
# UI MODES
# ============================================================

UI_MAIN    = "main"
UI_INTAKE  = "intake"
UI_CHAR    = "char"
UI_HISTORY = "history"

ui_mode = UI_MAIN


# ============================================================
# TABS
# ============================================================

TAB_HEIGHT = 36
TAB_WIDTH  = 140

TABS = [
    ("Main", UI_MAIN),
    ("Intake", UI_INTAKE),
    ("Profile", UI_CHAR),
    ("History", UI_HISTORY),
]


# ============================================================
# INIT
# ============================================================

pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Therapy Practice — Continuous Simulation")
clock = pygame.time.Clock()

font  = pygame.font.SysFont("consolas", 16)
small = pygame.font.SysFont("consolas", 14)
big   = pygame.font.SysFont("consolas", 24)

engine = SimulationEngine()

char_sheet_ui = char_sheet.CharacterSheet(
    x=40, y=80, w=520, h=560,
    font=font, small=small, big=big,
    profile=engine.therapist.profile,
)

event_feed = deque(maxlen=7)
running = True


# ============================================================
# TIME
# ============================================================

speed_levels = [1.0, 2.0, 4.0]
speed_index = 0
time_accumulator = 0.0
paused = False   # 🔑 NEW


# ============================================================
# PRACTICE POSTURE
# ============================================================

POSTURES = {
    1: ("Hold Capacity", "Lower strain, slower progress."),
    2: ("Push Outcomes", "More movement, more burnout."),
    3: ("Protect Self", "Clamp burnout, softer outcomes."),
    4: ("Stabilize Reputation", "Reduce volatility."),
}
selected_posture = 1


# ============================================================
# CLIENT STATE
# ============================================================

CARE_STANCES = [
    ("Neutral", "Default care stance."),
    ("Push", "Lean toward movement."),
    ("Protect", "Contain strain."),
]


selected_client_id = None


# ============================================================
# INTERVENTION
# ============================================================

INTERVENTION_COOLDOWN = 8
last_intervention_week = -999


# ============================================================
# HITBOXES
# ============================================================

tab_hitboxes = []
client_hitboxes = []
intervention_hitboxes = []


# ============================================================
# HELPERS
# ============================================================

def draw_text(txt, x, y, col=COL_TEXT, f=font):
    screen.blit(f.render(str(txt), True, col), (x, y))

def panel(x, y, w, h):
    pygame.draw.rect(screen, COL_PANEL, (x, y, w, h), border_radius=6)

def current_client():
    if selected_client_id is None:
        return None
    for c in engine.clients:
        if c.id == selected_client_id:
            return c
    return None

def classify_client(c):
    if c.plateau >= 4:
        return "CRITICAL", COL_DANGER
    if c.plateau >= 3:
        return "STALLED", COL_WARN
    return "STABLE", COL_MUTED

def can_intervene():
    return (engine.week - last_intervention_week) >= INTERVENTION_COOLDOWN


def satisfaction_face(c):
    if c.satisfaction >= 0.75:
        return ":)", COL_GOOD
    elif c.satisfaction >= 0.45:
        return ":|", COL_MUTED
    else:
        return ":(", COL_DANGER



# ============================================================
# DRAW TABS
# ============================================================

def draw_tabs():
    hits = []
    x = 0
    for label, mode in TABS:
        rect = pygame.Rect(x, 0, TAB_WIDTH, TAB_HEIGHT)
        pygame.draw.rect(
            screen,
            COL_ACCENT if ui_mode == mode else COL_PANEL,
            rect
        )
        pygame.draw.rect(screen, COL_BG, rect, 1)
        draw_text(label, rect.x + 24, rect.y + 10, COL_TEXT, small)
        hits.append((rect, mode))
        x += TAB_WIDTH
    return hits

def draw_header():
    draw_text(f"Week {engine.week}", 40, 46, COL_TEXT, big)

    status = "PAUSED" if paused else f"{speed_levels[speed_index]}x"
    col = COL_WARN if paused else COL_MUTED

    draw_text(
        f"{POSTURES[selected_posture][0]}  |  {status}",
        360, 54, col, small
    )

# ============================================================
# MAIN VIEW
# ============================================================

def draw_clients_panel():
    global client_hitboxes
    client_hitboxes.clear()

    panel(40, 80, 700, 360)
    draw_text("This Week", 56, 92, COL_MUTED)

    y = 130
    for c in engine.clients:
        rect = pygame.Rect(56, y, 660, 44)
        client_hitboxes.append((rect, c))

        active = (c.id == selected_client_id)
        label, col = classify_client(c)

        # background
        pygame.draw.rect(
            screen,
            COL_ACCENT if active else COL_PANEL,
            rect,
            border_radius=6,
        )
        pygame.draw.rect(screen, COL_BG, rect, 1, border_radius=6)

        # acuity bar
        bar = int(140 * min(c.acuity / 10, 1))
        pygame.draw.rect(
            screen,
            COL_GOOD,
            (rect.x + 12, rect.y + 28, bar, 6)
        )

        # core stats
        draw_text(f"C{c.id}", rect.x + 12, rect.y + 6, COL_TEXT, small)
        draw_text(f"A:{c.acuity:.1f}", rect.x + 90, rect.y + 6, COL_TEXT, small)
        draw_text(f"P:{c.plateau}", rect.x + 170, rect.y + 6, COL_TEXT, small)
        draw_text(label, rect.x + 250, rect.y + 6, col, small)

        # stance (quiet, secondary)
        stance_name = getattr(c, "stance", "Neutral")
        draw_text(
            stance_name,
            rect.x + 360,
            rect.y + 6,
            COL_MUTED,
            small,
        )
        # satisfaction (affective signal)
        face, face_col = satisfaction_face(c)
        draw_text(
            face,
            rect.x + 430,
            rect.y + 4,
            face_col,
            big,
        )

        y += 54



def draw_intervention_panel():
    global intervention_hitboxes
    intervention_hitboxes.clear()

    c = current_client()
    if not c:
        return

    enabled = can_intervene()

    panel(760, 80, 320, 260)
    draw_text(f"Client C{c.id}", 776, 92, COL_TEXT)
    draw_text("Intervention", 776, 118, COL_MUTED, small)

    options = [
        ("Stabilize", "stabilize"),
        ("Push", "push"),
        ("Contain", "contain"),
    ]

    y = 150
    for label, action in options:
        rect = pygame.Rect(776, y, 288, 36)

        pygame.draw.rect(
            screen,
            COL_ACCENT if enabled else COL_MUTED,
            rect,
            border_radius=6,
        )
        pygame.draw.rect(screen, COL_BG, rect, 1, border_radius=6)

        draw_text(label, rect.x + 12, rect.y + 8, COL_TEXT)
        if enabled:
            intervention_hitboxes.append((rect, action))

        y += 48


def draw_state_panel():
    panel(760, 360, 320, 180)
    draw_text("Practice State", 776, 372, COL_MUTED)
    draw_text(f"Burnout: {engine.state.burnout:.1f}", 776, 410)
    draw_text(f"Cash: ${engine.state.cash}", 776, 438)
    draw_text(f"Rating: {engine.practice_rating:.2f}", 776, 466)


def draw_footer():
    panel(40, 460, 700, 120)
    draw_text("Click a client. Apply weight deliberately.", 60, 492, COL_TEXT)
    y = 526
    for line in event_feed:
        draw_text(line, 60, y, COL_MUTED, small)
        y += 18


# ============================================================
# INTERVENTION LOGIC (unchanged)
# ============================================================

def apply_intervention(action):
    global last_intervention_week

    c = current_client()
    if not c or not can_intervene():
        return

    if action == "stabilize":
        c.plateau = max(0, c.plateau - 2)
        engine.state.burnout += 0.4
        msg = "Stabilized"

    elif action == "push":
        c.acuity = max(0.0, c.acuity - 0.4)
        engine.state.burnout += 0.6
        msg = "Pushed"

    elif action == "contain":
        engine.state.burnout = max(0.0, engine.state.burnout - 0.4)
        msg = "Contained"

    last_intervention_week = engine.week
    event_feed.appendleft(f"{msg} C{c.id}")

# ============================================================
# MAIN LOOP
# ============================================================

while running:
    dt = clock.tick(FPS) / 1000.0
    time_accumulator += dt * speed_levels[speed_index]

    for e in pygame.event.get():

        # -------------------------
        # Quit
        # -------------------------
        if e.type == pygame.QUIT:
            running = False
            break

        # -------------------------
        # Keyboard
        # -------------------------
        elif e.type == pygame.KEYDOWN:

            if e.key == pygame.K_SPACE:
                if paused:
                    paused = False
                else:
                    speed_index = (speed_index + 1) % len(speed_levels)

            elif e.key == pygame.K_p:
                paused = not paused

            elif e.key == pygame.K_ESCAPE:
                selected_client_id = None

        # -------------------------
        # Mouse Clicks
        # -------------------------
        elif e.type == pygame.MOUSEBUTTONDOWN:
            handled = False

            # ---- Tabs (highest priority) ----
            for rect, mode in tab_hitboxes:
                if rect.collidepoint(e.pos):
                    ui_mode = mode
                    handled = True
                    break

            if handled:
                continue

            # ---- Main View ----
            if ui_mode == UI_MAIN:

                # 1️⃣ Client row interactions
                for rect, c in client_hitboxes:
                    if rect.collidepoint(e.pos):

                        # Left click → select client
                        if e.button == 1:
                            selected_client_id = c.id
                            handled = True
                            break

                        # Right click → cycle stance
                        if e.button == 3:
                            # cycle stance stored directly on client
                            current_name = getattr(c, "stance", "Neutral")
                            names = [s[0] for s in CARE_STANCES]

                            try:
                                idx = names.index(current_name)
                            except ValueError:
                                idx = 0

                            next_idx = (idx + 1) % len(names)
                            stance_name = names[next_idx]

                            c.stance = stance_name
                            event_feed.appendleft(f"C{c.id} stance → {stance_name}")

                            handled = True
                            break

                if handled:
                    continue

                # 2️⃣ Interventions (left click only)
                if selected_client_id is not None and e.button == 1:
                    for rect, action in intervention_hitboxes:
                        if rect.collidepoint(e.pos):
                            apply_intervention(action)
                            break

            # ---- Character Sheet ----
            elif ui_mode == UI_CHAR and e.button == 1:
                char_sheet_ui.handle_click(e.pos)

            # ---- Intake ----
            elif ui_mode == UI_INTAKE and e.button == 1:
                intake_ui.handle_intake_click(e, engine, event_feed)

        # -------------------------
        # Mouse Wheel (History)
        # -------------------------
        elif e.type == pygame.MOUSEWHEEL and ui_mode == UI_HISTORY:
            hist_ui.handle_event(e)

    # -------------------------
    # Time progression
    # -------------------------
    if not paused and time_accumulator >= WEEK_DURATION:
        engine.step()
        time_accumulator -= WEEK_DURATION

    # -------------------------
    # Draw
    # -------------------------
    screen.fill(COL_BG)
    tab_hitboxes = draw_tabs()

    if ui_mode == UI_HISTORY:
        hist_ui.draw(screen, big, small, pygame.Rect(40, 80, 1040, 560), engine)
    elif ui_mode == UI_CHAR:
        char_sheet_ui.draw(screen)
    elif ui_mode == UI_INTAKE:
        intake_ui.draw(screen, engine, font, small, big)
    else:
        draw_header()
        draw_clients_panel()
        draw_intervention_panel()
        draw_state_panel()
        draw_footer()

    pygame.display.flip()

pygame.quit()
