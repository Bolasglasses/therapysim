import pygame

COL_PANEL  = (34, 34, 34)
COL_TEXT   = (230, 230, 230)
COL_MUTED  = (140, 140, 140)
COL_ACCENT = (120, 160, 220)
COL_WARN   = (210, 160, 90)
COL_LOCKED = (90, 90, 90)

MAX_TRAININGS = 2

STAT_ORDER = [
    ("capacity", "Capacity"),
    ("depth", "Depth"),
    ("stability", "Stability"),
    ("assessment", "Assessment"),
    ("specialization", "Specialization"),
    ("adaptability", "Adaptability"),
    ("luck", "Luck"),
    ("admin", "Admin"),
]


class CharacterSheet:
    """
    RPG therapist character sheet.
    """

    def __init__(self, x, y, w, h, font, small, big, profile):
        self.rect = pygame.Rect(x, y, w, h)
        self.font = font
        self.small = small
        self.big = big
        self.profile = profile

        self._stat_hitboxes = []
        self._training_hitboxes = []

        self.trainings = [
            {
                "id": "assessment",
                "name": "Assessment Fundamentals",
                "desc": "Reveals deeper client signal during intake.",
                "req": lambda p: p.assessment >= 2,
                "active": False,
            },
            {
                "id": "trauma",
                "name": "Trauma-Informed Practice",
                "desc": "Improves outcomes for complex clients.",
                "req": lambda p: p.depth >= 3,
                "active": False,
            },
            {
                "id": "systems",
                "name": "Systems & Case Management",
                "desc": "Improves retention and stability.",
                "req": lambda p: p.admin >= 4,
                "active": False,
            },
            {
                "id": "sustainability",
                "name": "Self-Regulation & Sustainability",
                "desc": "Reduces burnout accumulation.",
                "req": lambda p: p.capacity >= 3,
                "active": False,
            },
        ]

    # ----------------------------------------------------
    # DRAW
    # ----------------------------------------------------

    def draw(self, screen):
        pygame.draw.rect(screen, COL_PANEL, self.rect, border_radius=6)

        x, y = self.rect.topleft
        pad = 20
        y += pad

        screen.blit(self.big.render("Therapist Profile", True, COL_TEXT), (x + pad, y))
        y += 46

        y = self._draw_identity(screen, x + pad, y)
        y = self._draw_stats(screen, x + pad, y + 12)
        y = self._draw_trainings(screen, x + pad, y + 18)

    def _draw_identity(self, screen, x, y):
        screen.blit(self.small.render("Identity", True, COL_MUTED), (x, y))
        y += 22
        screen.blit(
            self.font.render(f"Level {self.profile.level}", True, COL_TEXT),
            (x, y)
        )
        y += 20

        needed = self.profile.LEVEL_XP.get(self.profile.level)
        if needed:
            xp_text = f"XP: {self.profile.xp:.1f} / {needed}"
        else:
            xp_text = f"XP: {self.profile.xp:.1f}"

        screen.blit(
            self.small.render(xp_text, True, COL_MUTED),
            (x, y)
        )
        y += 18

        screen.blit(
            self.font.render(
                f"Stat Points: {self.profile.stat_points}",
                True,
                COL_WARN if self.profile.stat_points > 0 else COL_MUTED,
            ),
            (x, y),
        )
        return y + 24


    def _draw_stats(self, screen, x, y):
        screen.blit(self.small.render("Attributes", True, COL_MUTED), (x, y))
        y += 24
        self._stat_hitboxes.clear()

        for key, label in STAT_ORDER:
            val = getattr(self.profile, key)
            screen.blit(self.font.render(f"{label}: {val}", True, COL_TEXT), (x, y))

            plus = pygame.Rect(x + 220, y, 22, 18)
            can_spend = self.profile.stat_points > 0

            pygame.draw.rect(
                screen,
                COL_ACCENT if can_spend else COL_LOCKED,
                plus,
                border_radius=3,
            )
            screen.blit(self.small.render("+", True, COL_TEXT), (plus.x + 6, plus.y + 1))

            if can_spend:
                self._stat_hitboxes.append((plus, key))

            y += 26

        return y

    def _draw_trainings(self, screen, x, y):
        screen.blit(self.small.render("Trainings (max 2)", True, COL_MUTED), (x, y))
        y += 24
        self._training_hitboxes.clear()

        active_count = sum(t["active"] for t in self.trainings)

        for t in self.trainings:
            req_met = t["req"](self.profile)
            is_active = t["active"]

            box = pygame.Rect(x, y, 420, 48)
            pygame.draw.rect(screen, COL_MUTED, box, 1, border_radius=4)

            if req_met and not is_active and active_count < MAX_TRAININGS:
                self._training_hitboxes.append((box, t))

            screen.blit(
                self.font.render(t["name"], True, COL_ACCENT if is_active else COL_TEXT),
                (x + 10, y + 6),
            )
            screen.blit(self.small.render(t["desc"], True, COL_MUTED), (x + 10, y + 26))

            if not req_met:
                screen.blit(self.small.render("Locked", True, COL_WARN), (x + 330, y + 16))
            elif not is_active and active_count >= MAX_TRAININGS:
                screen.blit(self.small.render("Full", True, COL_WARN), (x + 330, y + 16))

            y += 56

        return y

    # ----------------------------------------------------
    # INPUT
    # ----------------------------------------------------

    def handle_click(self, pos):
        for box, stat in self._stat_hitboxes:
            if box.collidepoint(pos):
                self.profile.stat_points -= 1
                setattr(self.profile, stat, getattr(self.profile, stat) + 1)
                return True

        for box, training in self._training_hitboxes:
            if box.collidepoint(pos):
                training["active"] = not training["active"]
                return True

        return False
