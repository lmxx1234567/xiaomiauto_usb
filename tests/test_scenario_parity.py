import json
from pathlib import Path
import tempfile
import unittest

from bench.scenario_parity import run


class TestScenarioParity(unittest.TestCase):
    def test_original_scenarios(self):
        scenarios = Path(__file__).resolve().parents[1]/"scenarios"
        for name in ("recovery.json","integrity.json"):
            with self.subTest(scenario=name), tempfile.TemporaryDirectory() as root:
                report = run(root,json.loads((scenarios/name).read_text()),bytes(range(200)))
                for adapter,result in report["adapters"].items():
                    self.assertEqual(result["trace"],report["reference"])
                    self.assertEqual(len(result["restored"]),1)
                    self.assertTrue(any(r["result"]=="partial" and r["sent"]==128 for r in result["trace"]))
                    offsets = [call["offsets"] for detail in result["detail"] for call in detail.get("calls",[])
                               if "offsets" in call]
                    self.assertTrue(any(128 in values.values() for values in offsets),adapter)
                    if name=="recovery.json":
                        self.assertEqual(result["restored"].keys(),{"one"})
                        self.assertTrue(any(d.get("lost_receipt") for d in result["detail"]))
                        self.assertEqual(result["trace"][-1]["sent"],400)
                    else:
                        self.assertEqual(result["restored"].keys(),{"two"})
                        self.assertEqual(result["trace"][-1]["sent"],400)
