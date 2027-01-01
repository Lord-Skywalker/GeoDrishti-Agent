import unittest
from unittest.mock import patch
import pilot


class Tests(unittest.TestCase):
    def setUp(self):
        self.customer = dict(isTrialing=True, trialDaysRemaining=1, hasExhaustedFreePlan=False)
        self.w = dict(plan="HOBBY", customer=self.customer)
        self.d = dict(status="SLEEPING", id=pilot.RELEASE)

    def test_active(self):
        self.assertEqual(pilot.action(self.w, "trial", self.d), "monitor")
        self.customer["trialDaysRemaining"] = 0
        self.assertEqual(pilot.action(self.w, "trial", self.d), "monitor")

    def test_expired(self):
        self.customer.update(isTrialing=False, trialDaysRemaining=0)
        self.assertEqual(pilot.action(self.w, "trial", self.d), "free")
        self.w["plan"] = "FREE"
        self.assertEqual(pilot.action(self.w, "free", self.d), "monitor")
        self.d["status"] = "REMOVED"
        self.assertEqual(pilot.action(self.w, "free", self.d), "recover")
        self.d["id"] = "another"
        self.assertEqual(pilot.action(self.w, "free", self.d), "monitor")

    def test_no_paid_or_exhausted(self):
        self.customer.update(isTrialing=False, hasExhaustedFreePlan=True)
        with self.assertRaises(ValueError):
            pilot.action(self.w, "hobby", self.d)
        self.w["plan"] = "FREE"
        with self.assertRaises(ValueError):
            pilot.action(self.w, "free", self.d)
        self.w["plan"] = "PRO"
        with self.assertRaises(ValueError):
            pilot.action(self.w, "trial", self.d)

    @patch.dict("os.environ", RAILWAY_WORKSPACE_TOKEN="test")
    def test_sleep(self):
        with patch.object(pilot, "status", return_value=(self.w, "trial", self.d)), patch.object(pilot, "request") as req:
            pilot.railway(dt_before_end())
            req.assert_not_called()

    @patch.dict("os.environ", RAILWAY_WORKSPACE_TOKEN="temporary")
    def test_transition_then_restore(self):
        self.customer.update(id="customer", isTrialing=False, trialDaysRemaining=0)
        self.d["status"] = "REMOVED"
        free = dict(self.w, plan="FREE")
        with patch.object(pilot, "status", side_effect=[
                (self.w, "trial", self.d), (free, "free", self.d)]), \
                patch.object(pilot, "api", side_effect=[
                    {"customerCreateFreePlanSubscription": True}, {}]) as api, \
                patch.object(pilot.time, "sleep"), patch.object(pilot, "health"), \
                patch.object(pilot, "reviewer_route") as route:
            pilot.railway(dt_before_end())
            self.assertEqual([call.kwargs["id"] for call in api.call_args_list],
                             ["customer", pilot.RELEASE])
            route.assert_called_once()

    @patch.dict("os.environ", RAILWAY_WORKSPACE_TOKEN="temporary")
    def test_rejected_transition_stops(self):
        self.customer.update(id="customer", isTrialing=False, trialDaysRemaining=0)
        with patch.object(pilot, "status", return_value=(self.w, "trial", self.d)), \
                patch.object(pilot, "api", return_value={"customerCreateFreePlanSubscription": False}) as api:
            with self.assertRaises(ValueError):
                pilot.railway(dt_before_end())
            self.assertEqual(api.call_count, 1)

    @patch.dict("os.environ", RAILWAY_WORKSPACE_TOKEN="temporary")
    def test_free_sleep_probes_reviewer(self):
        self.customer.update(isTrialing=False)
        self.w["plan"] = "FREE"
        with patch.object(pilot, "status", return_value=(self.w, "free", self.d)), \
                patch.object(pilot, "health") as health, patch.object(pilot, "reviewer_route") as route:
            pilot.railway(dt_before_end())
            health.assert_called_once()
            route.assert_called_once()

    def test_after_expiry_outage_fails_without_token(self):
        with patch.object(pilot, "health", side_effect=TimeoutError), patch.object(pilot, "api") as api:
            with self.assertRaises(TimeoutError):
                pilot.railway(pilot.END + pilot.dt.timedelta(days=1))
            api.assert_not_called()

    @patch.dict("os.environ", RAILWAY_WORKSPACE_TOKEN="temporary")
    def test_unconfirmed_final_plan_fails(self):
        with patch.object(pilot, "status", return_value=(self.w, "trial", self.d)), \
                patch.object(pilot.dt, "datetime") as clock, patch.object(pilot, "retire_token") as retire:
            clock.now.return_value.hour = 17
            with self.assertRaisesRegex(ValueError, "Free transition unconfirmed"):
                pilot.railway(pilot.END)
            retire.assert_called_once()

    def test_no_other_token_cleanup(self):
        with patch.object(pilot, "api", return_value={
                "workspaceApiTokens": {"edges": [{"node": {
                    "name": "another token", "workspaceId": pilot.WORKSPACE}}]}}) as api:
            with self.assertRaises(ValueError):
                pilot.retire_token()
            self.assertEqual(api.call_count, 1)


def dt_before_end():
    return pilot.END - pilot.dt.timedelta(days=1)
