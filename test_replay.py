"""Exercise the same offline command a reviewer can run on a clean unzipped copy."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
MANIFEST = "SHA256SUMS.txt"


class OfflineRelease(unittest.TestCase):
    def setUp(self):
        # Only copy the files declared by the release, no .git or personal work files.
        scratch = tempfile.TemporaryDirectory(dir=ROOT.parent)
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        self.site = self.work / "离线 演示"
        self.site.mkdir()
        listing = (ROOT / MANIFEST).read_text(encoding="utf8").splitlines()
        for name in [MANIFEST, *(line.split("  ", 1)[1] for line in listing)]:
            source = ROOT / name
            self.assertTrue(source.resolve().is_relative_to(ROOT) and source.resolve() == source)
            target = self.site / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, target)

    def replay(self, *flags, code=0):
        attempt = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8",
                                  str(self.site / "replay.py"), *flags],
                                 cwd=self.work, capture_output=True, encoding="utf8", timeout=35)
        self.assertEqual(attempt.returncode, code, attempt.stderr + attempt.stdout)
        self.assertNotIn("Traceback", attempt.stderr)
        return attempt.stdout if code == 0 else attempt.stderr

    def test_read_only_and_export(self):
        def tree():
            return {p: hashlib.sha256(p.read_bytes()).digest() for p in self.site.rglob("*") if p.is_file()}
        before = tree()
        result = json.loads(self.replay("--json"))
        self.assertEqual(result["mode"], "archived-replay")
        self.assertEqual(result["workbooks"], 6)
        self.assertEqual(result["predictions"], 252)
        self.assertEqual(result["demo"], {"sent": 9, "matched": 4, "jobs": 16})
        self.assertEqual(result["routes_60"], {"sent": 36, "rule": 54, "spark": 55})
        self.assertFalse(result["passes_all_thresholds"])
        self.assertEqual(result["missed"], ["H01", "H19", "H31", "H59"])
        self.assertEqual(result["review_7"]["holdout"]["original"], ["H01"])
        self.assertEqual(result["review_7"]["holdout"]["priority"], result["missed"])
        self.assertEqual(result["review_7"]["validation"]["priority"], ["V27", "V39"])
        self.assertEqual(tree(), before)
        dest = self.work / "回放 输出"
        summary = self.replay("--output", str(dest))
        self.assertIn("13/17", summary)
        self.assertIn("未通过", summary)
        self.assertEqual(sorted(p.name for p in dest.iterdir()), ["followup.csv", "followup.html", "totals.csv"])
        self.assertEqual((dest / "followup.html").read_bytes(), (self.site / "batch/example.html").read_bytes())
        self.assertEqual(tree(), before)
        (dest / "followup.csv").write_text("keep", encoding="utf8")
        self.replay("--output", str(dest), code=1)
        self.assertEqual((dest / "followup.csv").read_text(encoding="utf8"), "keep")

    def test_integrity_and_independent_check(self):
        signals = self.site / "holdout/revised/signals.json"
        original = signals.read_bytes()
        signals.write_bytes(original + b" ")
        self.assertIn("signals.json", self.replay("--output", "new", code=1))
        self.assertFalse((self.work / "new").exists())
        # A changed checksum beside the modified file must not bypass the run receipt.
        manifest = self.site / MANIFEST
        old = manifest.read_text(encoding="utf8")
        manifest.write_text(old.replace(hashlib.sha256(original).hexdigest(),
                                        hashlib.sha256(signals.read_bytes()).hexdigest()), encoding="utf8")
        self.assertIn("signals.json", self.replay(code=1))

    def test_manifest_does_not_read_outside_or_accept_missing_rows(self):
        manifest = self.site / MANIFEST
        rows = manifest.read_text(encoding="utf8").splitlines()
        for changed in (rows[:-1], rows[:-1] + rows[:1], rows[:-1] + ["0"*64 + "  ../outside"]):
            manifest.write_text("\n".join(changed) + "\n", encoding="utf8")
            self.assertIn(MANIFEST, self.replay(code=1))


if __name__ == "__main__":
    unittest.main()
