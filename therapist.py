# therapist.py

from enum import Enum


class Posture(Enum):
    CONTAINMENT = "containment"


class Therapist:
    def __init__(self, posture: Posture):
        self.posture = posture

    def train(self, cost: int):
        pass
