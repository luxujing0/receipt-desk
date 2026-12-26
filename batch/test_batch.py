"""Run with python -X utf8 -B batch/test_batch.py."""
import csv
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import batch

BASE = Path(__file__).resolve().parent


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class BatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.src, self.dest = root / "input", root / "output"
        batch.example(self.src)

    def change(self, name, edit):
        path = self.src / (name + ".csv")
        data = rows(path)
        edit(data)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=batch.HEADERS[name])
            writer.writeheader()
            writer.writerows(data)

    def test_cli(self):
        before = {p: p.read_bytes() for p in self.src.iterdir()}
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(BASE / "batch.py"),
                                 "manual", str(self.src), str(self.dest)], check=True,
                                capture_output=True, text=True)
        self.assertIn("16 jobs, 18 messages, 1 duplicate", result.stdout)
        expected = json.loads((batch.ROOT / "fixtures/expected.json").read_bytes())
        items = rows(self.dest / "followup.csv")
        self.assertEqual({r["job"]: r["state"] for r in items}, expected["routes"])
        self.assertEqual({r["source"] for r in items}, {"manual"})
        self.assertEqual({r["unit"]: r["matched"] for r in rows(self.dest / "totals.csv")},
                         {"CNY": "299.00", "USD": "45.00", "USDC": "7.50", "sats": "2000"})
        with self.assertRaises(FileExistsError):
            batch.run(self.src, self.dest)
        with self.assertRaises(FileExistsError):
            batch.example(self.src)
        self.assertEqual(before, {p: p.read_bytes() for p in self.src.iterdir()})

    def test_collision_and_wrong_currency(self):
        self.change("statement", lambda data: data.extend([
            dict(data[0], job="J05"), dict(data[0], job="J09", ref="NEW")]))
        batch.run(self.src, self.dest)
        by_job = {r["job"]: r for r in rows(self.dest / "followup.csv")}
        for job in ("J02", "J05", "J09"):
            self.assertEqual(by_job[job]["state"], "REVIEW")
            self.assertEqual(float(by_job[job]["matched"]), 0)

    def test_latest_and_csv(self):
        text = '\u200b\t ＝SUM(1,2)\n"测试"'
        self.change("messages", lambda data: data.insert(0, dict(
            id="EXTRA", job="J02", at="2099-01-01T00:00:00+08:00", text=text)))
        self.change("labels", lambda data: data.append(dict(id="EXTRA", label="DECLINED")))
        batch.run(self.src, self.dest)
        item = next(r for r in rows(self.dest / "followup.csv") if r["job"] == "J02")
        self.assertEqual((item["state"], item["message"], item["text"], item["at"]),
                         ("REVIEW", "EXTRA", "'" + text, "2099-01-01T00:00:00+08:00"))
        for char in "=+-@＝＋－＠":
            self.assertTrue(batch.safe("\r \ufeff" + char + "X").startswith("'"))

    def view(self):
        html = (self.dest / "followup.html").read_text(encoding="utf-8")
        self.assertIn("connect-src 'none'", html)
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("localStorage", html)
        self.assertNotRegex(html.replace('<link rel="icon" href="data:,">', ''),
                            r"<(?:img|script|link|iframe)\b[^>]+(?:src|href)=")
        payload = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(payload)
        self.assertNotIn("<", payload.group(1))
        return json.loads(payload.group(1))

    def test_html_export(self):
        batch.run(self.src, self.dest)
        data = self.view()
        original = rows(self.dest / "followup.csv")
        self.assertEqual(data["columns"], list(original[0]))
        self.assertEqual(data["rows"], original)
        self.assertEqual(data["rows"][13]["matched"], "0.00")
        self.assertEqual(data["rows"][13]["refs"], "BANK-09")
        self.assertEqual(data["rows"][13]["evidence"], "100.00")

    def test_html_escape(self):
        value = '=1+2</script><script>alert(1)</script>\n& “简报”'
        self.change("orders", lambda data: data[0].update(title=value))
        self.change("messages", lambda data: data[-1].update(text=value))
        batch.run(self.src, self.dest)
        data = self.view()
        self.assertEqual(data["rows"][0]["title"], value)
        self.assertEqual(data["rows"][-1]["text"], value)
        self.assertEqual(rows(self.dest / "followup.csv")[0]["title"], "'" + value)

    def test_spark_view_adapter(self):
        # No inference here. Exercise export against the archived V2 queue.
        folder = batch.ROOT / "holdout/revised"
        inbox, report = (json.loads((folder / name).read_bytes())
                         for name in ("inbox.json", "queue.json"))
        self.dest.mkdir()
        batch.export(self.dest, inbox, report, "spark-v2")
        data = self.view()
        self.assertEqual(len(data["rows"]), 60)
        self.assertEqual({r["source"] for r in data["rows"]}, {"spark-v2"})
        self.assertEqual({r["job"]: r["state"] for r in data["rows"]},
                         {r["job"]: r["state"] for r in report["rows"]})

    def test_validation(self):
        for name, field, value in [("orders", "due", "1.0"), ("statement", "amount", "-1"),
                                    ("statement", "ref", ""), ("statement", "job", "UNKNOWN"),
                                    ("messages", "at", "2026-01-01"), ("labels", "label", "PAID"),
                                    ("labels", "id", "UNKNOWN"), ("statement", "status", "OK")]:
            with self.subTest(field=field):
                path = self.src / (name + ".csv")
                original = path.read_bytes()
                self.change(name, lambda data: data[0].update({field: value}))
                with self.assertRaises(ValueError):
                    batch.run(self.src, self.dest)
                self.assertFalse(self.dest.exists())
                path.write_bytes(original)
        (self.src / "orders.csv").write_text("id,title,unit,due\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            batch.run(self.src, self.dest)

    def test_stage_without_labels(self):
        (self.src / "labels.csv").write_text("INVALID", encoding="utf-8")
        inbox, statement, _ = batch.inputs(self.src, manual=False)
        self.dest.mkdir()
        batch.stage(self.dest, inbox, statement)
        files = self.dest / "fixtures"
        self.assertEqual({f.name for f in files.iterdir()}, {"inbox.json", "statement.json", "expected.json"})
        self.assertEqual(json.loads((files / "expected.json").read_bytes()), {})
        self.assertEqual(json.loads((files / "inbox.json").read_bytes()), inbox)
        self.assertIn(b"host-full-message", (self.dest / "run.mjs").read_bytes())


if __name__ == "__main__":
    unittest.main()
