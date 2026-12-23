import copy
import unittest
from unittest.mock import patch

import node_reader as reader


def page(names, anchor=0, first=0, marked=None):
    return dict(rows=[dict(label=name, marked=name == marked) for name in names],
                anchor=anchor, first=first, pitch=10, connected=True, panel=["A"])


class TestPreview(unittest.TestCase):
    def setUp(self):
        self.pages = [page(["A", "B", "C", "D", "E"], marked="A"),
                      page(["C", "D", "E", "5", "5+"], anchor=-20)]

    def read(self):
        return reader.preview({"pages": copy.deepcopy(self.pages)})

    def test_overlap_with_distinct_suffixes(self):
        result = self.read()
        self.assertEqual(result["active"], 0)
        self.assertFalse(result["partial"])
        self.assertEqual([x["label"] for x in result["rows"]], list("ABCDE") + ["5", "5+"])

    def test_real_layout_and_unreadable_row(self):
        names = list("ABCDEFGHIJKLMNOPQ")
        self.pages = [page(names[:12], 277, 277, "A"), page(names[3:], 9, 189)]
        for p in self.pages:
            p["pitch"] = 60
        self.pages[1]["rows"][1]["label"] = ""
        self.pages[1]["rows"][5]["label"] = "other"
        result = self.read()
        self.assertEqual(len(result["rows"]), 17)
        self.assertEqual(result["rows"][4]["label"], "E")
        self.assertTrue(result["rows"][8]["uncertain"])
        self.assertTrue(result["partial"])
        self.assertIsNone(result["active"])

    def test_conflict_after_three_matching_labels(self):
        self.pages = [page(list("ABCDE"), marked="A"), page(list("ABCXYF"), marked="A")]
        self.assertTrue(self.read()["partial"])
        self.assertIsNone(self.read()["active"])

    def test_empty_label_cannot_hide_selection_change(self):
        self.pages = [page(list("ABCDE"), marked="A"), page(list("ABCDEF"))]
        self.pages[0]["rows"][0]["label"] = ""
        self.assertFalse(self.read()["ok"])

    def test_unknown_selection(self):
        for update in (dict(connected=False), dict(panel=[]), dict(panel=["B"])):
            with self.subTest(update=update):
                self.pages[-1].update(update)
                self.assertIsNone(self.read()["active"])

    def test_second_scale_supports_previous_label_only_with_same_suffix(self):
        self.pages = [page(["A", "B", "C", "D", "item 5+"], marked="A"),
                      page(["B", "C", "D", "typo 5+", "last"], anchor=-10)]
        row = self.pages[1]["rows"][3]
        row["alternate"] = "item 5"
        self.assertIsNone(self.read()["active"])
        row["alternate"] = "item 5+"
        self.assertEqual(self.read()["active"], 0)

    def test_alternate_visible_only_as_unverified(self):
        self.pages[1]["rows"][4].update(label="X 5+", alternate="B 5+")
        self.assertEqual(self.read()["rows"][-1], {"label": "B 5+", "uncertain": True})

    def test_ambiguous_marker(self):
        self.pages[1]["rows"][-1]["marked"] = True
        self.assertIsNone(self.read()["active"])
        self.pages[1]["rows"][-1].update(marked=False, label="A")
        self.assertIsNone(self.read()["active"])

    def test_mismatch_and_scroll_gap_are_partial(self):
        for offset in (-11, -16, -80):
            self.pages[1]["anchor"] = offset
            result = self.read()
            self.assertTrue(result["partial"])
            self.assertIsNone(result["active"])
            self.assertEqual(len(result["rows"]), 5)

    def test_single_frame(self):
        self.pages.pop()
        self.assertTrue(self.read()["partial"])
        self.assertIsNone(self.read()["active"])

    def test_redact_and_hide_internal_data(self):
        self.pages[0]["rows"][1]["label"] = "https://example.invalid/secret"
        result = self.read()
        self.assertNotIn("secret", str(result))
        self.assertNotIn("panel", result)
        self.assertTrue(result["rows"][1]["uncertain"])
        self.assertNotIn("secret", str(reader.preview({"error": "secret"})))

    def test_changed_marker(self):
        self.pages[1]["rows"][0]["marked"] = True
        self.assertFalse(self.read()["ok"])

    @patch.object(reader.os, "name", "nt")
    def test_concurrent_read_rejected(self):
        with reader._LOCK:
            self.assertEqual(reader.read_nodes(), reader._error("BUSY"))
