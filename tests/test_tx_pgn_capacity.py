"""Exercise Apply with a simulated selection and no serial port or display."""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch


SOURCE = Path(__file__).resolve().parents[1] / "openplotterCan"


@unittest.skipUnless(importlib.util.find_spec("wx"), "requires wxPython")
class TXCapacityTest(unittest.TestCase):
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
        cls.can.wx = Mock(OK=1, ICON_INFORMATION=2)

    def apply_selection(self, enabled, selected):
        dialog = Mock()
        dialog.PGN_list = sorted(enabled)
        dialog.list_N2K_txt = [[str(pgn)] for pgn in range(65001, 65033)]
        # Feed the same selection to the mixin and native checkbox APIs.
        dialog.list_N2K.IsChecked.side_effect = lambda row: int(dialog.list_N2K_txt[row][0]) in selected
        dialog.list_N2K.IsItemChecked = dialog.list_N2K.IsChecked
        self.can.openPGNs.apply(dialog, None)
        dialog.check.assert_called_once_with(0)
        return dialog.sendTX_PGN.call_args_list, self.can.wx.MessageBox.call_args[0][0]

    def test_replace_at_capacity(self):
        enabled = set(range(65001, 65031))
        writes, message = self.apply_selection(enabled, (enabled - {65001}) | {65031})
        self.assertEqual(writes, [call(65001, 0), call(65031, 1)])
        self.assertNotIn("30 PGNs", message)

    def test_no_room_for_an_extra_message(self):
        enabled = set(range(65001, 65031))
        writes, message = self.apply_selection(enabled, enabled | {65031})
        self.assertEqual(writes, [])
        self.assertIn("30 PGNs", message)
        self.assertNotIn("65031", message)

    def test_only_one_replacement_fits(self):
        enabled = set(range(65001, 65031))
        selected = (enabled - {65001}) | {65031, 65032}
        writes, message = self.apply_selection(enabled, selected)
        self.assertEqual(writes, [call(65001, 0), call(65031, 1)])
        self.assertIn("30 PGNs", message)
        self.assertNotIn("65032", message)

    def test_unlisted_message_still_uses_a_slot(self):
        visible = set(range(65001, 65030))
        writes, message = self.apply_selection(visible | {129284}, visible | {65030})
        self.assertEqual(writes, [])
        self.assertIn("30 PGNs", message)
