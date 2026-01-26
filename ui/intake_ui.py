import pygame

COL_BG     = (16, 16, 16)
COL_PANEL  = (34, 34, 34)
COL_TEXT   = (230, 230, 230)
COL_MUTED  = (145, 145, 145)
COL_ACCENT = (120, 160, 220)
COL_WARN   = (210, 160, 90)
COL_DANGER = (210, 80, 80)
COL_GOOD   = (120, 180, 140)

CLICK_TARGETS = []


def panel(screen, x, y, w, h):
    pygame.draw.rect(screen, COL_PANEL, (x, y, w, h), border_radius=6)


def draw_text(screen, text, x, y, font, col=COL_TEXT):
    screen.blit(font.render(str(text), True, col), (x, y))


# ============================================================
# DRAW
# ============================================================

def draw(screen, engine, font, small, big):
    CLICK_TARGETS.clear()

    panel(screen, 40, 40, 1040, 640)

    draw_text(screen, f"Intake — Week {engine.week}", 60, 56, big)
    draw_text(
        screen,
        "You are deciding which clients enter the practice.",
        60, 92,
        small,
        COL_MUTED,
    )

    y = 140

    for lead in engine.intake_leads:
        draw_lead_card(
            screen,
            lead,
            x=60,
            y=y,
            w=980,
            font=font,
            small=small,
        )
        y += 140


def draw_lead_card(screen, lead, x, y, w, font, small):
    card = pygame.Rect(x, y, w, 120)
    pygame.draw.rect(screen, COL_BG, card, border_radius=6)
    pygame.draw.rect(screen, COL_MUTED, card, 1, border_radius=6)

    d = lead.draft

    # --- Header ---
    draw_text(screen, d.archetype.title(), x + 12, y + 10, font)
    draw_text(
        screen,
        f"Expires in {lead.expires_in}w",
        x + w - 160,
        y + 12,
        small,
        COL_WARN if lead.expires_in <= 1 else COL_MUTED,
    )

    # --- Insight / Clarity ---
    if lead.clarity > 0.75:
        clarity = "Clear signal"
        col = COL_GOOD
    elif lead.clarity > 0.45:
        clarity = "Partial signal"
        col = COL_WARN
    else:
        clarity = "Vague signal"
        col = COL_MUTED

    draw_text(screen, clarity, x + 12, y + 36, small, col)

    # --- Locked info preview ---
    draw_text(
        screen,
        "Some information remains unclear.",
        x + 12,
        y + 58,
        small,
        COL_MUTED,
    )

    # --- Action buttons ---
    btn_y = y + 86
    accept = pygame.Rect(x + 12, btn_y, 100, 26)
    wait   = pygame.Rect(x + 124, btn_y, 120, 26)
    refer  = pygame.Rect(x + 260, btn_y, 100, 26)

    draw_button(screen, accept, "Accept", small)
    draw_button(screen, wait, "Waitlist", small)
    draw_button(screen, refer, "Refer", small, danger=True)

    CLICK_TARGETS.append((accept, lead, "accept"))
    CLICK_TARGETS.append((wait, lead, "waitlist"))
    CLICK_TARGETS.append((refer, lead, "refer"))


def draw_button(screen, rect, label, font, danger=False):
    col = COL_DANGER if danger else COL_ACCENT
    pygame.draw.rect(screen, col, rect, border_radius=4)
    pygame.draw.rect(screen, COL_PANEL, rect, 1, border_radius=4)
    txt = font.render(label, True, COL_TEXT)
    screen.blit(
        txt,
        (
            rect.x + (rect.w - txt.get_width()) // 2,
            rect.y + 4,
        ),
    )


# ============================================================
# INPUT
# ============================================================

def handle_intake_click(event, engine, event_feed):
    if event.button != 1:
        return

    for rect, lead, action in CLICK_TARGETS:
        if rect.collidepoint(event.pos):
            if action == "accept":
                engine.accept_intake(lead)
                event_feed.appendleft("Accepted new client.")

            elif action == "waitlist":
                lead.decision = "waitlisted"
                engine.waitlisted_leads.append(lead)
                event_feed.appendleft("Lead waitlisted.")

            elif action == "refer":
                lead.decision = "referred"
                engine.practice_rating -= 0.05
                event_feed.appendleft("Lead referred.")

            engine.intake_leads.remove(lead)
            break
