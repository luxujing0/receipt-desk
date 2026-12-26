"""Offline regression tests using copies of the archived evidence, never new inference."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
HOLDOUT = BASE.parent / "holdout"
sys.path.insert(0, str(HOLDOUT))
import paired
from score import score


def cpu(run):
    run.update(system="win32 10.0.26100 x64", host="v24.25.0")
    run["runtime"].update(backend="CPU", active="none")
    run["runtime"]["settings"].update(device="none", gpuLayers=0)


def edit(folder, change):
    path = folder / "run.json"
    run = json.loads(path.read_bytes())
    change(run)
    path.write_text(json.dumps(run), encoding="utf8")


def cli(script, *args):
    return subprocess.run([sys.executable, "-X", "utf8", "-B", str(script), *args],
                          capture_output=True, text=True, encoding="utf8")


class ReproductionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("results", "revised"):
            edit(shutil.copytree(HOLDOUT / name, self.root / name), cpu)

    def test_saved_pair_and_explicit_archive_remain_strict(self):
        saved = paired.paired()
        self.assertEqual(saved, paired.paired(HOLDOUT / "." / "results" / ".."))
        self.assertNotIn("reproduction", saved["results"])
        self.assertEqual(saved["revised"]["groups"]["all"]["labels"], 55)
        self.assertFalse(saved["revised"]["passed"])
        with self.assertRaisesRegex(ValueError, "Configuration differs"):
            score(self.root / "results", dataset=HOLDOUT, pins=paired.PIN)

    def test_independent_pair_reports_changes_and_preserves_failure_exit(self):
        result = cli(HOLDOUT / "paired.py", "--output", self.root)
        self.assertEqual(result.returncode, 2, result.stderr)
        lines = [json.loads(line.split(" ", 1)[1]) for line in result.stdout.splitlines()]
        self.assertEqual(len(lines), 2)
        a, b = [item["reproduction"] for item in lines]
        self.assertEqual(a, b)
        self.assertEqual(a["scope"], "independent-rerun")
        self.assertEqual(a["differences"]["backend"]["current"], "CPU")
        self.assertEqual(a["differences"]["host"]["current"], "v24.25.0")
        self.assertEqual(a["differences"]["gpuLayers"]["current"], 0)
        self.assertFalse(lines[1]["checks"]["match_recall"])

    def test_same_device_copy_stays_separate_from_archive(self):
        for name in ("results", "revised"):
            shutil.copyfile(HOLDOUT / name / "run.json", self.root / name / "run.json")
        rerun = paired.paired(self.root)
        for item in rerun.values():
            self.assertEqual(item["reproduction"]["scope"], "independent-rerun")
            self.assertEqual(item["reproduction"]["differences"], {})
        archive = score(BASE / "results", independent=True)
        self.assertNotIn("reproduction", archive)

    def test_mixed_environments_are_rejected(self):
        for field, change in [
            ("system", lambda r: r.update(system="another machine")),
            ("host", lambda r: r.update(host="v24.26.0")),
            ("active", lambda r: r["runtime"].update(active="Vulkan0")),
        ]:
            with self.subTest(field=field):
                edit(self.root / "revised", cpu)
                edit(self.root / "revised", change)
                with self.assertRaisesRegex(ValueError, "different environments"):
                    paired.paired(self.root)

    def test_both_runs_cannot_change_fixed_settings(self):
        for field, change in [
            ("threads", lambda r: r["runtime"]["settings"].update(threads=8)),
            ("runtime", lambda r: r["runtime"].update(commit="unknown")),
            ("seed", lambda r: r["requestConfig"].update(seed=84)),
            ("model", lambda r: r.update(revision="different")),
            ("gpuLayers", lambda r: r["runtime"]["settings"].update(gpuLayers=7)),
        ]:
            with self.subTest(field=field):
                for name in ("results", "revised"):
                    shutil.copyfile(HOLDOUT / name / "run.json", self.root / name / "run.json")
                    edit(self.root / name, cpu)
                    edit(self.root / name, change)
                with self.assertRaises(ValueError):
                    paired.paired(self.root)

    def test_dev_rerun_and_strict_original(self):
        dev = shutil.copytree(BASE / "revised", self.root / "dev")
        edit(dev, cpu)
        result = cli(BASE / "score.py", "--candidate", "--output", dev)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)["reproduction"]["scope"], "independent-rerun")
        with self.assertRaisesRegex(ValueError, "Configuration differs"):
            score(dev, candidate=True)
        self.assertNotIn("reproduction", score(BASE / "revised", candidate=True))
        (dev / "queue.json").write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "Digest mismatch"):
            score(dev, candidate=True, independent=True)


if __name__ == "__main__":
    unittest.main()
