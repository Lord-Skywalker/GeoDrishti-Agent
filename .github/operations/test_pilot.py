import unittest
from unittest.mock import patch
import pilot


class Tests(unittest.TestCase):
    def setUp(self):
        self.customer = dict(isTrialing=True, trialDaysRemaining=1, hasExhaustedFreePlan=False)
        self.w = dict(plan="FREE", customer=self.customer)
        self.d = dict(status="SLEEPING", id=pilot.RELEASE)

    def test_active(self):
        self.assertEqual(pilot.action(self.w, "trial", self.d), "monitor")
        self.customer["trialDaysRemaining"] = 0
        self.assertEqual(pilot.action(self.w, "trial", self.d), "monitor")

    def test_expired(self):
        self.customer.update(isTrialing=False, trialDaysRemaining=0)
        self.assertEqual(pilot.action(self.w, "trial", self.d), "free")
        self.assertEqual(pilot.action(self.w, "free", self.d), "monitor")
        self.d["status"] = "REMOVED"
        self.assertEqual(pilot.action(self.w, "free", self.d), "recover")
        self.d["id"] = "another"
        self.assertEqual(pilot.action(self.w, "free", self.d), "monitor")

    def test_no_paid_or_exhausted(self):
        self.customer.update(isTrialing=False, hasExhaustedFreePlan=True)
        with self.assertRaises(ValueError):
            pilot.action(self.w, "free", self.d)
        self.w["plan"] = "PRO"
        with self.assertRaises(ValueError):
            pilot.action(self.w, "trial", self.d)

    def test_sleep(self):
        with patch.object(pilot, "status", return_value=(self.w, "trial", self.d)), patch.object(pilot, "request") as req:
            pilot.railway(pilot.END)
            req.assert_not_called()
