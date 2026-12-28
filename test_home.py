"""Recompute the homepage scenarios from the archived Spark signals, offline."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import unittest

import contrast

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

    def test_paired_notice_sources(self):
        scores, pairs, rows, _ = contrast.report()
        self.assertEqual([(s["label_ok"], s["route_ok"], s["found"], len(s["extra"]))
                          for s in scores.values()], [(28, 36, 15, 2), (52, 54, 12, 0), (55, 55, 13, 0)])
        self.assertEqual(scores["sent"]["extra"], ["H21", "H24"])
        self.assertEqual(scores["spark"]["missed"], ["H01", "H19", "H31", "H59"])
        self.assertEqual(pairs["sent"]["lost"], ["H01", "H19"])
        self.assertEqual(len(pairs["sent"]["fixed"]), 21)
        self.assertEqual(pairs["rule"]["fixed"], ["H29", "H57"])
        self.assertEqual(pairs["rule"]["lost"], ["H23"])
        self.assertEqual(len(pairs["rule"]["both_right"]), 53)
        self.assertEqual(len(pairs["rule"]["both_wrong"]), 4)
        home = (HERE / "index.html").read_text(encoding="utf8")
        signals = json.loads((HERE / "holdout/revised/signals.json").read_bytes())
        delta = {j for j, r in rows["spark"].items() if r["state"] != rows["rule"][j]["state"]}
        self.assertEqual(delta, {"H29", "H57", "H23"})
        for job in delta:
            row = rows["spark"][job]
            trace = next(s for s in signals if s["id"] == row["message"])
            card = home.split('href="batch/example.html#' + job + '"', 1)[1].split("</a>", 1)[0]
            self.assertIn(row["text"], card)
            self.assertIn(f"{trace['ms']} ms · {trace['label']}", card)

    def test_review_budget(self):
        batch = runpy.run_path(str(HERE / "batch/batch.py"))
        home = (HERE / "index.html").read_text(encoding="utf8")
        script, = re.findall(r"<script>(.*?)</script>", home, re.S)
        digest = b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", home)
        self.assertIn('id="budget" type="range" min="0" max="28" value="7"', home)
        example = json.loads(re.search(r"const batches = (.*?);", script, re.S)[1])
        self.assertEqual(set(example), {"holdout", "validation"})
        for group, counts in (("holdout", (28, 7, 1, 4)), ("validation", (20, 6, 0, 2))):
            with self.subTest(group=group):
                folder = HERE / group / "revised"
                inbox, lines, signals, queue = [json.loads((folder / (name + ".json")).read_bytes())
                                                for name in ("inbox", "statement", "signals", "queue")]
                self.assertEqual(batch["ENGINE"]["compare"](inbox, lines, signals), queue)
                lanes = batch["review_lanes"](inbox, lines, queue)
                reviews = {r["job"] for r in queue["rows"] if r["state"] == "REVIEW"}
                order = [r["job"] for r in inbox["orders"] if r["job"] in reviews]
                first = [j for j in order if lanes[j]["lane"] == "priority"]
                ranked = first + [j for j in order if j not in first]
                # Both orders must be fixed before the reference answers are opened.
                truth = json.loads((folder.parent / "expected.json").read_bytes())
                missed = {r["job"]: [r["unit"], truth["matched_minor"][r["job"]]]
                          for r in queue["rows"] if r["state"] != "MATCH" and truth["routes"][r["job"]] == "MATCH"}
                self.assertEqual(example[group], dict(order=order, priority=first, missed=missed))
                self.assertEqual((len(order), len(first), len(set(order[:7]) & missed.keys()),
                                  len(set(ranked[:7]) & missed.keys())), counts)
                self.assertEqual(set(missed) - set(first), set())

    def test_destinations(self):
        home = (HERE / "index.html").read_text(encoding="utf8")
        for link in re.findall('href="([^"]+)"', home):
            if link.startswith("#"):
                self.assertIn('id="' + link[1:] + '"', home)
                continue
            path = link.split("#")[0]
            if not path.startswith(("data:", "https://")):
                self.assertTrue((HERE / path).is_file(), "Missing local link " + path)


if __name__ == "__main__":
    unittest.main()
