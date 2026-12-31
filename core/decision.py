
from enum import Enum


class SecurityMode(Enum):
    HOME = "Maison"
    AWAY = "Absence"
    NIGHT = "Nuit"


class SecurityEngine:

    def __init__(self):
        self.mode = SecurityMode.HOME
        self.camera_active = True
        self.internet_active = True
        self.access_granted = False

    def evaluate(self, person, in_zone, duration,
                 door_open=False, person_count=1):

        if door_open and not self.access_granted:
            return "INTRUSION", "RED", "ALARM"

        if not self.camera_active:
            return "CAMERA_OFFLINE", "ORANGE", "WAIT"

        if not in_zone:
            return "SURVEILLANCE", "GREEN", "NONE"

        if person_count > 1:
            return "MULTIPLE_PERSONS", "ORANGE", "VERIFY"

        if person == "resident":
            return "RESIDENT_RECOGNIZED", "GREEN", "VERIFY"

        if person == "unknown":

            threshold = {
                SecurityMode.HOME: 10,
                SecurityMode.AWAY: 5,
                SecurityMode.NIGHT: 3
            }[self.mode]

            if duration >= threshold:
                return "PRESENCE_ALERT", "ORANGE", "NOTIFY"

            return "UNKNOWN_VISITOR", "ORANGE", "VERIFY"

        return "MONITORING", "BLUE", "NONE"

    def authorize(self):
        self.access_granted = True

    def revoke(self):
        self.access_granted = False
