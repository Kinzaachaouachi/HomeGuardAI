
import unittest
from core.decision import SecurityEngine, SecurityMode


class TestSecurity(unittest.TestCase):

    def setUp(self):
        self.engine = SecurityEngine()

    def test_resident(self):
        result = self.engine.evaluate("resident", True, 2)
        self.assertEqual(result[0], "RESIDENT_RECOGNIZED")

    def test_passer(self):
        result = self.engine.evaluate("unknown", False, 2)
        self.assertEqual(result[0], "SURVEILLANCE")

    def test_intrusion(self):
        result = self.engine.evaluate(
            "unknown", True, 2, door_open=True
        )
        self.assertEqual(result[0], "INTRUSION")

    def test_night(self):
        self.engine.mode = SecurityMode.NIGHT
        result = self.engine.evaluate("unknown", True, 4)
        self.assertEqual(result[0], "PRESENCE_ALERT")

    def test_multiple(self):
        result = self.engine.evaluate(
            "resident", True, 2, person_count=2
        )
        self.assertEqual(result[0], "MULTIPLE_PERSONS")


if __name__ == "__main__":
    unittest.main()
