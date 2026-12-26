"""Recompute the homepage scenarios from the archived Spark signals, offline."""
import json
from pathlib import Path
import re
import runpy
import unittest

HERE = Path(__file__).resolve().parent


def read(stem):
    return json.loads((HERE / "results" / (stem + ".json")).read_text(encoding="utf8"))


class TestHome(unittest.TestCase):
    def test_bank_only(self):
        engine = runpy.run_path(str(HERE / "skill/reconcile.py"))
        inbox, signals, baseline = read("inbox"), read("signals"), read("queue")
        home = (HERE / "index.html").read_text(encoding="utf8")
        self.assertEqual(engine["compare"](inbox, read("statement"), signals), baseline)
        self.assertEqual(sum(row["signal"] == "SENT" for row in baseline["rows"]), 9)
        self.assertEqual(sum(row["state"] == "MATCH" for row in baseline["rows"]), 4)
        for i, (unit, status, matched) in enumerate((
                ("USD", "CREDIT", 0), ("USDC", "CREDIT", 1800), ("USDC", "REVERSED", 0)), 1):
            with self.subTest(unit=unit, status=status):
                entries = read("statement")
                bank, = [e for e in entries if e["ref"] == "BANK-02"]
                bank.update(unit=unit, status=status)
                report = engine["compare"](inbox, entries, signals)
                row, = [r for r in report["rows"] if r["job"] == "J04"]
                self.assertIn(row["text"], home)
                self.assertEqual(row["matched"], matched)
                self.assertEqual(row["signal"], "SENT")
                self.assertEqual(report["totals"]["USDC"], 750 + matched)
                self.assertEqual([r for r in report["rows"] if r["job"] != "J04"],
                                 [r for r in baseline["rows"] if r["job"] != "J04"])
                panel = home.split(f'class="outcome o{i}"', 1)[1].split("</p>", 1)[0]
                self.assertEqual(re.findall("<b>([^<]+)</b>", panel),
                                 [f"18.00 {unit}", f"{matched / 100:.2f} USDC"])
                self.assertIn("已入账" if status == "CREDIT" else "已冲正", panel)
                self.assertIn(f"#s{i}:checked~.scenarios .o{i}", home)

    def test_destinations(self):
        home = (HERE / "index.html").read_text(encoding="utf8")
        for link in re.findall('href="([^"]+)"', home):
            path = link.split("#")[0]
            if not path.startswith(("data:", "https://")):
                self.assertTrue((HERE / path).is_file(), "Missing local link " + path)


if __name__ == "__main__":
    unittest.main()
