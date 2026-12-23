import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from requests import Response

from check_history import History
from checker import Checker
from custom_sites import site
from main import Api


class CustomSitesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = History(Path(tmp.name) / "checks.sqlite3")
        self.api = Api(history=self.db)

    def test_normalization(self):
        self.assertEqual(site(" Example.COM "), site("https://example.com/"))
        self.assertEqual(site("пример.рф")["url"], "https://xn--e1afmkfd.xn--p1ai/")
        self.assertEqual(site("http://example.com")["name"], "http://example.com")

    def test_bad_input(self):
        for value in (None, {}, "", "localhost", "a.local", "127.0.0.1", "127.1", "[::1]",
                      "https://example.com:3030", "file:///test", "example.com/private",
                      "a@b.com", "x.com?token=secret", "x.com#private", "xx.abc\n.net",
                      "user:pass@example.com", "-bad.org", "a..org", "a\\b.org"):
            with self.subTest(value=value):
                self.assertFalse(self.api.preview_site(value)["ok"])

    def test_atomic_save_disable_delete(self):
        item = site("example.com")
        self.assertTrue(self.api.save_service_settings([item["id"]], [item["url"]])["ok"])
        self.assertFalse(self.api.save_service_settings([], ["example.com", item["url"]])["ok"])
        self.assertFalse(self.api.save_service_settings([], ["bad"])["ok"])
        restored = Api(history=self.db)
        self.assertEqual(restored._enabled_services(), [item])
        self.assertTrue(restored.save_service_settings([], [item["url"]])["ok"])
        self.assertFalse(restored.retest_service(item["id"])["ok"])
        self.assertTrue(restored.get_service_settings()["services"][-1]["custom"])
        self.assertTrue(restored.save_service_settings([], [])["ok"])
        self.assertFalse(any(s["custom"] for s in Api(history=self.db).get_service_settings()["services"]))

    def test_full_check_retest_and_history(self):
        item = site("example.com")
        self.api.save_service_settings([item["id"]], [item["url"]])
        response = Response()
        response.status_code = 200
        response.url = item["url"]
        response._content = b"ok"
        with patch.object(Checker, "get_ip_info", return_value={"success": True}), \
                patch.object(Checker, "check_dns", return_value={"success": True}), \
                patch.object(Checker, "_request", return_value=response) as request:
            run = self.api.run_check()
            self.assertEqual(run["results"][0]["badge"], "badge-success")
            self.assertEqual(request.call_args.args[1], item["url"])
            self.assertFalse(request.call_args.kwargs["allow_redirects"])
            response.status_code = 302
            result = self.api.retest_service(item["id"])
            self.assertEqual(result["service"]["code"], 302)
            self.assertEqual(request.call_count, 2)
        self.api.save_service_settings([], [])
        self.assertEqual(self.db.entries()[0]["services"][0]["code"], 200)
