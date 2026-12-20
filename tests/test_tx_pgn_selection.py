"""Run with xvfb-run -a python3 -m unittest discover -s tests -v."""

import importlib.util
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

try:
    import wx
except ImportError:
    wx = None


SOURCE = Path(__file__).resolve().parents[1] / "openplotterCan"


@unittest.skipUnless(wx and os.environ.get("DISPLAY"), "needs wxPython and a display")
class TXSelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("can_dialog", SOURCE / "openplotterCan.py")
        cls.can = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {
            "openplotterSettings": Mock(), "version": Mock(), "serial": Mock(), "ujson": Mock()
        }):
            spec.loader.exec_module(cls.can)
        cls.can._ = lambda text: text
        cls.can.time = Mock()
        cls.app = wx.GetApp() or wx.App()

    def setUp(self):
        self.enabled = [127250]  # Vessel heading
        self.changes = []

        def read_adapter(dialog):
            dialog.PGN_list = self.enabled.copy()
            dialog.work = False

        def change(pgn, enable):
            self.changes.append((pgn, enable))
            if enable:
                self.enabled.append(pgn)
            else:
                self.enabled.remove(pgn)

        adapter = patch.object(self.can.openPGNs, "getCharfromSerial", read_adapter)
        adapter.start()
        self.addCleanup(adapter.stop)
        parent = SimpleNamespace(conf=None, currentdir=str(SOURCE))
        self.dialog = self.can.openPGNs(parent, "simulated", 115200)
        self.addCleanup(self.dialog.Destroy)
        self.dialog.timer.Stop()
        self.dialog.sendTX_PGN = change
        self.pgns = [int(row[0]) for row in self.dialog.list_N2K_txt]
        self.control = self.dialog.list_N2K

    def apply(self):
        with patch.object(wx, "MessageBox") as message:
            self.dialog.apply(None)
        return message.call_args[0][0]

    def test_change_one_message_and_apply_again(self):
        navigation = self.pgns.index(129284)
        self.control.CheckItem(navigation, True)
        self.apply()
        self.assertEqual(self.changes, [(129284, 1)])
        self.assertTrue(self.control.IsItemChecked(navigation))
        self.assertTrue(self.control.IsItemChecked(self.pgns.index(127250)))

        self.changes.clear()
        self.apply()
        self.assertEqual(self.changes, [])

        self.control.CheckItem(navigation, False)
        self.apply()
        self.assertEqual(self.changes, [(129284, 0)])
        self.assertEqual(self.enabled, [127250])

    def test_refresh_clears_stale_selection(self):
        self.control.CheckItem(self.pgns.index(129284), True)
        self.dialog.check(None)
        self.assertFalse(self.control.IsItemChecked(self.pgns.index(129284)))
        self.apply()
        self.assertEqual(self.changes, [])

    def test_thirtieth_message_is_accepted_but_not_a_thirty_first(self):
        self.enabled = self.pgns[:29]
        self.dialog.check(None)
        self.control.CheckItem(29, True)
        self.apply()
        self.assertEqual(self.changes, [(self.pgns[29], 1)])
        self.assertEqual(self.enabled, self.pgns[:30])

        self.changes.clear()
        self.control.CheckItem(30, True)
        self.assertIn("30 PGNs", self.apply())
        self.assertEqual(self.changes, [])
        self.assertFalse(self.control.IsItemChecked(30))
        self.assertEqual(self.enabled, self.pgns[:30])

    def test_reuse_a_slot_after_applying_a_removal(self):
        self.enabled = self.pgns[:30]
        self.dialog.check(None)
        self.control.CheckItem(2, False)
        self.apply()
        self.assertEqual(self.changes, [(self.pgns[2], 0)])

        self.changes.clear()
        self.control.CheckItem(30, True)
        self.apply()
        self.assertEqual(self.changes, [(self.pgns[30], 1)])
        self.assertCountEqual(self.enabled, self.pgns[:2] + self.pgns[3:31])
