import importlib.util
import sys
import tempfile
import types
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_module(relative, stubs=None, name="tested_module"):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, stubs or {}):
        spec.loader.exec_module(module)
    return module


def settings_stubs():
    settings = types.ModuleType("openplotterSettings")
    for name in ("conf", "platform", "language"):
        setattr(settings, name, types.SimpleNamespace())
    return {"openplotterSettings": settings, "ujson": json}


class CANDetectionTest(unittest.TestCase):
    def make_checker(self, interfaces, configured=()):
        stubs = settings_stubs()
        stubs["openplotterSettings"].language.Language = mock.Mock()
        module = load_module("openplotterCan/startup.py", stubs)
        module._ = lambda text: text
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        module.platform.Platform = lambda: types.SimpleNamespace(
            skDir=directory.name, isRPI=False
        )
        providers = []
        for name in configured:
            options = {"type": "canbus-canboatjs", "interface": name}
            providers.append({"pipeElements": [{"options": {"subOptions": options}}]})
        settings = Path(directory.name) / "settings.json"
        settings.write_text(json.dumps({"pipedProviders": providers}))

        with mock.patch.object(
            module.subprocess,
            "check_output",
            return_value=json.dumps(interfaces).encode(),
        ):
            return module.Check(mock.Mock(), "en")

    def test_renamed_can_is_detected_and_ethernet_is_not(self):
        interfaces = [
            {"ifname": "nmea0", "link_type": "can"},
            {"ifname": "can-monitor", "link_type": "ether"},
            {"ifname": "can0", "link_type": "can"},
        ]
        checker = self.make_checker(interfaces)
        self.assertEqual(checker.canList, ["nmea0", "can0"])

    def test_configured_renamed_adapter_has_no_warning(self):
        checker = self.make_checker(
            [{"ifname": "nmea0", "link_type": "can"}], configured=["nmea0"]
        )
        result = checker.check()
        self.assertEqual(result["black"], "nmea0")
        self.assertEqual(result["red"], "")

    def test_only_unconfigured_can_adapter_gets_a_warning(self):
        checker = self.make_checker(
            [
                {"ifname": "can0", "link_type": "can"},
                {"ifname": "nmea0", "link_type": "can"},
                {"ifname": "can-monitor", "link_type": "ether"},
            ],
            configured=["can0"],
        )
        result = checker.check()
        self.assertEqual(result["black"], "can0")
        self.assertEqual(result["red"], "There is no Signal K connection for interface: nmea0")

    def test_ethernet_alone_does_not_trigger_a_can_check(self):
        checker = self.make_checker([{"ifname": "can-monitor", "link_type": "ether"}])
        self.assertEqual(checker.initialMessage, "")
        self.assertEqual(checker.check()["red"], "")


if __name__ == "__main__":
    unittest.main()
