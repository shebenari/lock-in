import unittest
from unittest.mock import patch, Mock

import node_checks as nodes


class NodeChecks(unittest.TestCase):
    def setUp(self):
        def replace(name):
            p = patch.object(nodes, name)
            self.addCleanup(p.stop)
            return p.start()
        self.reader = replace("node_reader")
        self.snapshot = {"ok": True, "active": 0, "rows": [{"label": "A", "uncertain": False}]}
        self.reader.read_nodes.return_value = self.snapshot
        self.target = replace("proxy_target")
        self.target.return_value = dict(port=10809, port_open=True, proxy_url="http://127.0.0.1:10809")
        self.factory = replace("Checker")
        self.checker = self.factory.return_value
        self.fmt = Mock(return_value={"status": "OK", "badge": "badge-success"})

    def test_selection(self):
        self.checker.check_service.return_value = {"latency_ms": 42}
        result = nodes.run("A", ["openai"], 10809, self.fmt)
        self.assertEqual(list(result["results"]), ["openai"])
        self.assertEqual(self.checker.check_service.call_args.args[0]["id"], "openai")
        self.fmt.assert_called_once_with({"latency_ms": 42}, None)
        self.checker.get_ip_info.assert_not_called()
        self.checker.check_dns.assert_not_called()
        self.checker.close.assert_called_once()
        self.assertEqual(self.reader.read_nodes.call_count, 2)

    def test_reject(self):
        for args in [("B", ["dns"], 10809), ("A", [], 10809), ("A", ["unknown"], 10809),
                     ("A", ["ip", "ip"], 80), ("A", ["ip"], 0), ("A", ["dns"], True)]:
            self.assertFalse(nodes.run(*args, self.fmt)["ok"])
        self.target.assert_not_called()
        self.factory.assert_not_called()

    def test_never_fallback(self):
        self.target.return_value["port_open"] = False
        self.assertFalse(nodes.run("A", ["ip"], 10809, self.fmt)["ok"])
        self.factory.assert_not_called()

    def test_unconfirmed_after(self):
        self.reader.read_nodes.side_effect = [self.snapshot, {"ok": False}]
        self.checker.check_dns.return_value = {"success": True}
        result = nodes.run("A", ["dns"], 10809, self.fmt)
        self.assertNotIn("results", result)
        self.checker.close.assert_called_once()

    def test_isolated_failures(self):
        self.checker.get_ip_info.side_effect = ValueError("private data")
        self.checker.check_dns.return_value = {"success": True, "status": "OK"}
        result = nodes.run("A", ["ip", "dns"], 10809, self.fmt)
        self.assertTrue(result["results"]["dns"]["ok"])
        self.assertFalse(result["results"]["ip"]["ok"])
        self.assertNotIn("private data", str(result))
        self.checker.check_service.assert_not_called()
