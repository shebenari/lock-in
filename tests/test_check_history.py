import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from check_history import History, LIMIT
from main import Api


def sample():
    return dict(target=dict(mode="proxy", port=10809, proxy_url="private"),
                ip_info=dict(ip="private", success=True, country="NL", latency=27),
                dns_info=dict(status="OK", resolver="private", detail="private"),
                results=[dict(id="demo", status="OK", fallback_url="private", error="private")])


class HistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.history = History(Path(tmp.name) / "checks.sqlite3")
        self.api = Api(history=self.history)

    def test_persistence_and_allowlist(self):
        self.history.append(sample())
        item, = History(self.history.path).entries()
        self.assertNotIn("private", str(item))
        self.assertEqual(item["country"], "NL")
        self.assertEqual(item["services"][0]["id"], "demo")

    def test_service_selection_survives_clear_and_restart(self):
        self.assertTrue(all(s["enabled"] for s in self.api.get_service_settings()["services"]))
        self.assertTrue(self.api.save_service_settings(["youtube"])["ok"])
        self.api.clear_history()
        restored = Api(history=History(self.history.path))
        self.assertEqual([s["id"] for s in restored._enabled_services()], ["youtube"])
        for invalid in ("youtube", ["missing"], ["youtube", "youtube"], [None]):
            self.assertFalse(restored.save_service_settings(invalid)["ok"])
        self.assertFalse(restored.retest_service("openai")["ok"])

    def test_disabled_services_are_never_scheduled(self):
        with patch("main.Checker.get_ip_info", return_value={"success": True}), \
                patch("main.Checker.check_dns", return_value={"success": True}), \
                patch("main.Checker.check_service", return_value={"id": "claude", "success": False}) as probe:
            self.api.save_service_settings(["claude"])
            self.api.run_check()
            self.assertEqual([call.args[0]["id"] for call in probe.call_args_list], ["claude"])
            self.api.save_service_settings([])
            restarted = Api(history=History(self.history.path))
            self.assertEqual(restarted.run_check()["results"], [])
            probe.assert_called_once()
            self.assertEqual(self.history.entries()[0]["services"], [])

    def test_unavailable_settings_block_probes(self):
        api = Api(history=History(None))
        self.assertTrue(api.get_service_settings()["error"])
        self.assertEqual(api._enabled_services(), [])
        self.assertFalse(api.save_service_settings(["youtube"])["ok"])

    def test_rename_retention_clear(self):
        for _ in range(LIMIT + 2):
            self.history.append(sample())
        entries = self.api.get_history()["entries"]
        self.assertEqual(len(entries), LIMIT)
        self.assertEqual(entries[-1]["id"], 3)
        key = entries[0]["id"]
        self.assertTrue(self.api.rename_history(key, "  Test '1' ")["ok"])
        self.assertFalse(self.api.rename_history(key, "x" * 61)["ok"])
        self.assertEqual(self.history.entries()[0]["label"], "Test '1'")
        self.assertTrue(self.api.clear_history()["ok"])
        self.assertEqual(self.history.entries(), [])

    def test_complete_not_cancelled(self):
        def offline(service):
            return {"id": service["id"], "name": service["name"], "success": False}

        with patch("main.Checker.get_ip_info", return_value={"success": True, "country": "NL"}), \
                patch("main.Checker.check_dns", return_value={"success": True}), \
                patch("main.Checker.check_service", side_effect=offline):
            run = self.api.run_check()
            self.assertTrue(run["results"])
            self.api.retest_service(run["results"][0]["id"])
            with patch("main.Checker.get_ip_info", side_effect=lambda: (
                    self.api.cancel_check() and {"success": False})):
                self.api.run_check()
        item, = self.history.entries()
        self.assertEqual(item["country"], "NL")
        self.assertEqual(len(item["services"]), len(run["results"]))

    @patch("main.Checker")
    def test_storage_failure_is_not_check_failure(self, checker):
        checker.return_value.closed = False
        with patch.object(self.api, "_run_check", return_value=sample()), \
                patch.object(self.history, "append", side_effect=OSError), \
                self.assertLogs("lockin", "WARNING"):
            result = self.api.run_check()
        self.assertTrue(result["history_error"])
        self.assertTrue(result["ip_info"]["success"])
