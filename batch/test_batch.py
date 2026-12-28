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

    def test_batch_key_covers_unseen_messages_and_original_statement(self):
        batch.run(self.src, self.dest)
        first = self.view()
        self.assertRegex(first["batch"], r"^[0-9a-f]{64}$")
        self.assertEqual(first["audit"]["J14"]["lane"], "priority")
        for name, edit in [
            ("messages", lambda data: data.append(dict(data[0], id="OLD",
                 at="1999-01-01T00:00:00Z", text="Old status"))),
            ("statement", lambda data: data.append(dict(data[0]))),
        ]:
            self.change(name, edit)
            if name == "messages":
                self.change("labels", lambda data: data.append(dict(id="OLD", label="REVIEW")))
            self.dest = self.dest.with_name(name)
            batch.run(self.src, self.dest)
            other = self.view()
            self.assertEqual(other["rows"], first["rows"])
            self.assertNotEqual(other["batch"], first["batch"])
            first = other

    def test_equal_amount_with_bad_statement_is_held_apart(self):
        self.change("statement", lambda rows: rows.extend([
            dict(ref="NEW-C", job="J14", unit="USD", amount="10000", status="REVERSED"),
            dict(ref="NEW-D", job="J14", unit="CNY", amount="7500", status="CREDIT"),
        ]))
        batch.run(self.src, self.dest)
        view = self.view()
        self.assertEqual(view["rows"][13]["evidence"], "100.00")
        trace = view["audit"]["J14"]
        self.assertEqual(trace["lane"], "blocked")
        self.assertEqual(len(trace["lines"]), 3)
        self.assertIn("REVERSED", [line["status"] for line in trace["lines"]])
        self.assertIn("CNY", [line["unit"] for line in trace["lines"]])

    def test_spark_view_adapter(self):
        # No inference here. Exercise export against the archived V2 queue.
        folder = batch.ROOT / "holdout/revised"
        inbox, report = (json.loads((folder / name).read_bytes())
                         for name in ("inbox.json", "queue.json"))
        self.dest.mkdir()
        statement = json.loads((folder / "statement.json").read_bytes())
        signals = json.loads((folder / "signals.json").read_bytes())
        batch.export(self.dest, inbox, report, "spark-v2", statement=statement, signals=signals)
        data = self.view()
        self.assertEqual(len(data["rows"]), 60)
        self.assertEqual({r["source"] for r in data["rows"]}, {"spark-v2"})
        self.assertEqual({r["job"]: r["state"] for r in data["rows"]},
                         {r["job"]: r["state"] for r in report["rows"]})
        groups = data["audit"]
        self.assertEqual([job for job, g in groups.items() if g["lane"] == "priority"],
                         ["H01", "H19", "H21", "H24", "H28", "H31", "H59"])
        self.assertEqual([job for job, g in groups.items() if g["lane"] == "blocked"],
                         ["H32", "H41", "H50", "H55"])
        self.assertEqual([line["amount"] for line in groups["H19"]["lines"]], ["100.00", "198.00"])
        self.assertEqual(sum(r["state"] in ("REVIEW", "WAIT") for r in data["rows"]), 42)
        self.assertEqual(sum(r["state"] == "REVIEW" for r in data["rows"]), 28)
        self.assertEqual([job for job, g in groups.items() if g.get("contrast")], ["H23", "H29", "H57"])
        self.assertEqual(groups["H23"]["contrast"], {"label": "REVIEW", "route": "WAIT"})
        self.assertEqual(groups["H29"]["contrast"], {"label": "UNCLEAR", "route": "REVIEW"})
        self.assertEqual(groups["H57"]["contrast"], {"label": "UNCLEAR", "route": "REVIEW"})
        self.assertEqual((self.dest / "followup.html").read_bytes(),
                         (BASE / "example.html").read_bytes())

    def test_archived_report_cannot_borrow_other_evidence(self):
        cases, statement, signals, report = batch.inputs(self.src, manual=True)
        statement[0]["amount"] += 1
        self.dest.mkdir()
        with self.assertRaisesRegex(ValueError, "evidence"):
            batch.export(self.dest, cases, report, "manual", statement=statement, signals=signals)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_archive_matches_notifications_and_totals_before_writing(self):
        folder = batch.ROOT / "holdout/revised"
        self.dest.mkdir()
        for field in ("text", "title", "time", "signal", "totals"):
            with self.subTest(field=field):
                inbox, statement, signals, report = (
                    json.loads((folder / (name + ".json")).read_bytes())
                    for name in ("inbox", "statement", "signals", "queue"))
                row = next(r for r in report["rows"] if r["job"] == "H19")
                message = next(m for m in inbox["messages"] if m["id"] == row["message"])
                if field == "text":
                    message["text"] = "Replacement"
                elif field == "title":
                    inbox["orders"][0]["title"] = "Replacement"
                elif field == "time":
                    inbox["messages"].append(dict(message, id="NEW", at="2099-01-01T00:00:00Z"))
                    signals.append(dict(id="NEW", label="SENT", quote=message["text"]))
                elif field == "signal":
                    next(s for s in signals if s["id"] == row["message"])["label"] = "SENT"
                else:
                    report["totals"]["CNY"] += 100
                with self.assertRaisesRegex(ValueError, "evidence"):
                    batch.export(self.dest, inbox, report, "spark-v2", statement=statement, signals=signals)
                self.assertEqual(list(self.dest.iterdir()), [])

    def test_rule_cli_needs_no_labels_and_does_not_claim_inference(self):
        (self.src / "labels.csv").unlink()
        subprocess.run([sys.executable, "-X", "utf8", "-B", str(BASE / "batch.py"),
                        "rules", str(self.src), str(self.dest)], check=True, capture_output=True)
        view = self.view()
        self.assertEqual({r["source"] for r in view["rows"]}, {"rules"})
        self.assertFalse(any("contrast" in g for g in view["audit"].values()))
        self.assertFalse((self.dest / "inference").exists())
        self.assertEqual(len(view["rows"]), 16)
        self.assertEqual(view["rows"][3]["matched"], "0.00")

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
        inbox, statement, _, _ = batch.inputs(self.src, manual=False)
        self.dest.mkdir()
        batch.stage(self.dest, inbox, statement)
        files = self.dest / "fixtures"
        self.assertEqual({f.name for f in files.iterdir()}, {"inbox.json", "statement.json", "expected.json"})
        self.assertEqual(json.loads((files / "expected.json").read_bytes()), {})
        self.assertEqual(json.loads((files / "inbox.json").read_bytes()), inbox)
        self.assertIn(b"host-full-message", (self.dest / "run.mjs").read_bytes())


if __name__ == "__main__":
    unittest.main()
