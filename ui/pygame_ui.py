import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
from engine import SimulationEngine, Phase
import pygame
from collections import deque
from engine import SimulationEngine
import hist_ui
import char_sheet
print("CHAR SHEET FILE:", char_sheet.__file__)


# ============================================================
# CONFIG
# ============================================================
WIDTH, HEIGHT = 1120, 720
FPS = 60
WEEK_DURATION = 2.5  # seconds per in-game week at 1x speed

COL_BG     = (16, 16, 16)
COL_PANEL  = (34, 34, 34)
COL_TEXT   = (230, 230, 230)
COL_MUTED  = (145, 145, 145)
COL_ACCENT = (120, 160, 220)
COL_WARN   = (210, 160, 90)
COL_DANGER = (210, 80, 80)
COL_GOOD   = (120, 180, 140)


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


intake_click_targets = []


engine = SimulationEngine()
char_sheet_ui = char_sheet.CharacterSheet(
    x=40,
    y=80,
    w=520,
    h=560,
    font=font,
    small=small,
    big=big,
    profile=engine.therapist.profile,
)
running = True



# ============================================================
# TIME (continuous glide)
# ============================================================
speed_levels = [1.0, 2.0, 4.0]
speed_index = 0
time_accumulator = 0.0


# ============================================================
# PRACTICE POSTURE (slow steering)
# ============================================================
POSTURES = {
    1: ("Hold Capacity", "Lower strain, slower progress."),
    2: ("Push Outcomes", "More movement, more burnout."),
    3: ("Protect Self", "Clamp burnout, softer outcomes."),
    4: ("Stabilize Reputation", "Reduce volatility."),
}
selected_posture = 1
effective_posture = 1.0
POSTURE_LERP = 0.05


# ============================================================
# CLIENT STANCES (per-client agency)
# ============================================================
CARE_STANCES = [
    ("Neutral",  "Default care stance."),
    ("Push",     "Lean toward movement; costs strain."),
    ("Protect",  "Contain strain; slows movement."),
]

client_stance = {}           # client_id -> stance index
client_effective = {}        # client_id -> inertial float
STANCE_LERP = 0.08
selected_client_index = 0


# ============================================================
# INTERVENTION (scarce + heavy)
# ============================================================
INTERVENTION_COOLDOWN = 8
last_intervention_week = -999


# ============================================================
# UI STATE
# ============================================================
show_history = False
show_char_sheet = False
event_feed = deque(maxlen=6)


# ============================================================
# HELPERS
# ============================================================
def draw_text(txt, x, y, col=COL_TEXT, f=font):
    screen.blit(f.render(str(txt), True, col), (x, y))

def panel(x, y, w, h):
    pygame.draw.rect(screen, COL_PANEL, (x, y, w, h), border_radius=6)

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def avg_acuity():
    if not engine.clients:
        return 0.0
    return sum(c.acuity for c in engine.clients) / len(engine.clients)

def current_client():
    if not engine.clients:
        return None
    idx = clamp(selected_client_index, 0, len(engine.clients) - 1)
    return engine.clients[idx]

def classify_client(c):
    if c.plateau >= 4:
        return "CRITICAL", COL_DANGER
    if c.plateau >= 3:
        return "STALLED", COL_WARN
    return "STABLE", COL_MUTED


# ============================================================
# DRAW — MAIN UI
# ============================================================
def draw_header():
    draw_text(f"Week {engine.week}", 40, 26, COL_TEXT, big)
    draw_text(
        f"{POSTURES[selected_posture][0]} | {speed_levels[speed_index]}x | H=History | SPACE=Speed",
        360, 34, COL_MUTED, small
    )

def draw_clients_panel():
    panel(40, 80, 700, 360)
    draw_text("Caseload", 56, 92, COL_MUTED)

    y = 126
    for i, c in enumerate(engine.clients):
        cid = c.id
        is_sel = (i == selected_client_index)

        label, col = classify_client(c)
        stance_idx = client_stance.get(cid, 0)
        stance_name = CARE_STANCES[stance_idx][0]

        if is_sel:
            pygame.draw.rect(screen, COL_ACCENT, (48, y - 2, 6, 20), border_radius=3)

        bar = int(140 * min(c.acuity / 10, 1))
        pygame.draw.rect(screen, COL_ACCENT, (60, y + 10, bar, 8))

        draw_text(f"C{cid}", 220, y, COL_MUTED, small)
        draw_text(f"A:{c.acuity:.1f}", 290, y, COL_TEXT, small)
        draw_text(f"P:{c.plateau}", 380, y, COL_TEXT, small)
        draw_text(label, 450, y, col, small)
        draw_text(stance_name, 560, y, COL_MUTED, small)

        y += 26

    draw_text("↑/↓ select   A=stance   I=intervene", 56, 420, COL_MUTED, small)


def draw_button(rect, label, enabled=True):
    col = COL_ACCENT if enabled else COL_MUTED
    pygame.draw.rect(screen, col, rect, border_radius=4)
    pygame.draw.rect(screen, COL_PANEL, rect, 1, border_radius=4)
    txt = small.render(label, True, COL_TEXT)
    screen.blit(
        txt,
        (
            rect.x + (rect.w - txt.get_width()) // 2,
            rect.y + (rect.h - txt.get_height()) // 2,
        ),
    )

def draw_intake_panel():
    panel(760, 80, 320, 460)
    draw_text("Incoming Leads", 776, 92, COL_MUTED)

    y = 130
    for lead in engine.intake_leads:
        d = lead.draft

        # --- Card ---
        card = pygame.Rect(776, y, 288, 90)
        pygame.draw.rect(screen, COL_PANEL, card, border_radius=6)
        pygame.draw.rect(screen, COL_MUTED, card, 1, border_radius=6)

        # --- Text ---
        draw_text(
            f"{d.archetype.title()}",
            card.x + 10,
            card.y + 8,
            COL_TEXT,
            small,
        )

        clarity_label = (
            "Clear" if lead.clarity > 0.7
            else "Partial" if lead.clarity > 0.4
            else "Vague"
        )

        draw_text(
            f"Signal: {clarity_label}",
            card.x + 10,
            card.y + 28,
            COL_MUTED,
            small,
        )

        draw_text(
            f"Expires in {lead.expires_in}w",
            card.x + 10,
            card.y + 48,
            COL_WARN if lead.expires_in <= 1 else COL_MUTED,
            small,
        )



        y += 104
   

def draw_state_panel():
    panel(760, 80, 320, 180)
    draw_text("Practice State", 776, 92, COL_MUTED)
    draw_text(f"Burnout: {engine.state.burnout:.1f}", 776, 130, COL_TEXT, small)
    draw_text(f"Cash: ${engine.state.cash}", 776, 158, COL_TEXT, small)
    draw_text(f"Rating: {engine.practice_rating:.2f}", 776, 186, COL_TEXT, small)

def draw_posture_panel():
    panel(760, 280, 320, 260)
    draw_text("Practice Posture", 776, 292, COL_MUTED)

    y = 326
    for pid, (name, _) in POSTURES.items():
        col = COL_ACCENT if pid == selected_posture else COL_MUTED
        draw_text(f"{pid}. {name}", 776, y, col, small)
        y += 26

    name, desc = POSTURES[selected_posture]
    draw_text("Selected:", 776, 450, COL_MUTED, small)
    draw_text(name, 870, 450, COL_TEXT, small)
    draw_text(desc, 776, 476, COL_MUTED, small)

def draw_footer():
    panel(40, 460, 700, 120)
    draw_text("Time flows continuously.", 60, 492, COL_TEXT, big)
    draw_text("Steer posture and client stances. Consequences drift.", 60, 526, COL_MUTED)

    y = 560
    for line in event_feed:
        draw_text(line, 60, y, COL_MUTED, small)
        y += 18


# ============================================================
# SNAPSHOT + EVENT CAPTURE
# ============================================================
def snapshot():
    return {
        "week": engine.week,
        "burnout": engine.state.burnout,
        "avg_acuity": avg_acuity(),
        "clients": len(engine.clients),
        "cash": engine.state.cash,
        "rating": engine.practice_rating,
        "posture": selected_posture,
    }

def tally_events(events):
    counts = {}
    for e in events:
        t = e.get("type", "UNKNOWN")
        counts[t] = counts.get(t, 0) + 1

    if t == "INSIGHT_FIRED":
        msg = e.get("data", {}).get("message")
        if msg:
            event_feed.appendleft(msg)
    return counts


# ============================================================
# POST-STEP POLICY NUDGES (NO ENGINE MODS)
# ============================================================
def apply_post_step_effects():
    # posture-level nudges
    if selected_posture == 1:
        engine.state.burnout = max(0.0, engine.state.burnout - 0.08)
    elif selected_posture == 2:
        engine.state.burnout += 0.10
        for c in engine.clients:
            c.acuity = max(0.0, c.acuity - 0.03)
    elif selected_posture == 3:
        engine.state.burnout = max(0.0, engine.state.burnout - 0.14)
    elif selected_posture == 4:
        engine.practice_rating *= 0.995

    # client stance nudges
    for c in engine.clients:
        cid = c.id
        si = client_stance.get(cid, 0)
        eff = client_effective.get(cid, float(si))
        eff += (si - eff) * STANCE_LERP
        client_effective[cid] = eff

        if si == 1:
            c.acuity = max(0.0, c.acuity - 0.04)
            engine.state.burnout += 0.02
        elif si == 2:
            engine.state.burnout = max(0.0, engine.state.burnout - 0.03)


# ============================================================
# INTERVENTION
# ============================================================
def can_intervene():
    return (engine.week - last_intervention_week) >= INTERVENTION_COOLDOWN

def intervene():
    global last_intervention_week
    c = current_client()
    if not c:
        return

    if not can_intervene():
        event_feed.appendleft("Intervention unavailable (cooldown).")
        return

    before = c.plateau
    c.plateau = max(0, c.plateau - 2)
    c.acuity = max(0.0, c.acuity - 0.2)

    engine.state.burnout += 0.45
    engine.practice_rating = max(0.0, engine.practice_rating - 0.02)

    last_intervention_week = engine.week
    event_feed.appendleft(f"Intervention on C{c.id}: P {before}→{c.plateau}")


# ============================================================
# MAIN LOOP
# ============================================================
last_snapshot = None

while running:
    dt = clock.tick(FPS) / 1000.0
    time_accumulator += dt * speed_levels[speed_index]

    # -------- INPUT --------
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False

        # 👉 forward scroll events to history when open
        if show_history:
            hist_ui.handle_event(e)
            
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                running = False

            elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                selected_posture = int(e.unicode)

            elif e.key == pygame.K_SPACE:
                speed_index = (speed_index + 1) % len(speed_levels)

            elif e.key == pygame.K_h:
                show_history = not show_history

            elif e.key == pygame.K_c:
                show_char_sheet = not show_char_sheet
                show_history = False   

            elif e.key == pygame.K_UP:
                selected_client_index = max(0, selected_client_index - 1)

            elif e.key == pygame.K_DOWN:
                selected_client_index = min(len(engine.clients) - 1, selected_client_index + 1)

            elif e.key == pygame.K_a:
                c = current_client()
                if c:
                    client_stance[c.id] = (client_stance.get(c.id, 0) + 1) % len(CARE_STANCES)
                    event_feed.appendleft(f"C{c.id} stance → {CARE_STANCES[client_stance[c.id]][0]}")

            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if show_char_sheet:
                    if char_sheet_ui.handle_click(e.pos):
                        event_feed.appendleft("Profile updated.")
            elif e.type == pygame.MOUSEBUTTONDOWN:
                for rect, lead in intake_click_targets:
                    if rect.collidepoint(e.pos):
                        mods = pygame.key.get_mods()

                        if e.button == 1 and not (mods & pygame.KMOD_SHIFT):
                            engine.accept_intake(lead)
                            event_feed.appendleft("Accepted new client.")

                        elif e.button == 1 and (mods & pygame.KMOD_SHIFT):
                            lead.decision = "waitlisted"
                            engine.waitlisted_leads.append(lead)
                            event_feed.appendleft("Lead waitlisted.")

                        elif e.button == 3:
                            lead.decision = "referred"
                            engine.practice_rating -= 0.05  # marketing hit
                            event_feed.appendleft("Lead referred.")

                        engine.intake_leads.remove(lead)
                        break


                        

            elif e.key == pygame.K_i:
                intervene()

    # -------- ADVANCE SIM --------
    if time_accumulator >= WEEK_DURATION:
        prev = snapshot()
        events = engine.step() or []
        ev_counts = tally_events(events)

        apply_post_step_effects()

        curr = snapshot()
        if last_snapshot is None:
            last_snapshot = prev



        time_accumulator -= WEEK_DURATION

    # -------- DRAW --------
    screen.fill(COL_BG)

    intake_click_targets.clear()  # always clear at frame start

    if show_history:
        hist_ui.draw(
            screen=screen,
            font=big,
            small=small,
            rect=pygame.Rect(40, 80, 1040, 560),
            engine=engine,
        )

    elif show_char_sheet:
        char_sheet_ui.draw(screen)


    else:
        draw_header()
        if engine.clients:
            selected_client_index = clamp(selected_client_index, 0, len(engine.clients) - 1)
        draw_clients_panel()
        draw_state_panel()
        draw_posture_panel()
        draw_intake_panel()
        draw_footer()

    pygame.display.flip()


pygame.quit()
