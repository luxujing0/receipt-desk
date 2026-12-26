"""Run the frozen 48 cases with the unchanged first-round host, without the answer key."""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
PIN = {
    "inbox.json": "ba3a39bcaacb5314fe2a9e5be24147f2eddb8323afda1224206cd637037872d8",
    "statement.json": "b39892a2299f35557626fab50683b6a02976f3349a9c7d3af94e9e0f452610d3",
    "expected.json": "e81c6a0aeb23201e5896e073e848e6adaa89152baf0e124e4fc751d3b5c0720b",
    "PROTOCOL.md": "8600296bd6a1de5758dc9d92abfdf1237e2b075478df0ddcdae3ea3d8c6660b2",
}
HOST = {
    "run.mjs": "5037077067cd7259bfafe581adc10cdefe2591899b03e1924fdd68479cc8c4dd",
    "skill/operations.json": "1d3f1a762bbe3f061d5ed00ffa3c5a2cfaa275254efaee4da366d3e9655a387a",
    "skill/reconcile.py": "f2a30487f0ff8905fd950f770fa488363a763cc47de966da6fdc419aa385575f",
    "skill/workbook.py": "8f7c38e2afb8008944272dacab98961a7875d1e4f4f6cb233b50531223499ea3",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(dataset=BASE, pins=PIN):
    for root, files in [(dataset, pins), (ROOT, HOST)]:
        for name, expected in files.items():
            if digest(root / name) != expected:
                raise ValueError("Frozen file changed: " + name)


def stage(folder, dataset=BASE, pins=PIN, *, candidate=False):
    freeze(dataset, pins)
    (folder / "skill").mkdir()
    (folder / "fixtures").mkdir()
    for name in HOST:
        shutil.copyfile(ROOT / name, folder / name)
    if candidate:
        from candidate import classifier_host
        (folder / "run.mjs").write_bytes(classifier_host(ROOT / "run.mjs"))
    for name in ("inbox.json", "statement.json"):
        shutil.copyfile(dataset / name, folder / "fixtures" / name)
    # run.mjs hashes a third file but never passes it to Spark or to the skill.
    # Give it only a commitment. No labels, amounts or reference routes are staged.
    (folder / "fixtures/expected.json").write_bytes(json.dumps(pins["expected.json"]).encode())


def run(lab, out, dataset=BASE, pins=PIN, *, candidate=False):
    lab, out = lab.resolve(strict=True), out.resolve()
    if out.exists() or not out.parent.is_dir():
        raise ValueError("Choose a new output folder under an existing directory.")
    with tempfile.TemporaryDirectory(dir=lab, prefix="held-out-") as tmp:
        stage(Path(tmp), dataset, pins, candidate=candidate)
        subprocess.run(["node", "run.mjs", str(lab), str(out)], cwd=tmp, check=True)
    print("Locked model responses", digest(out / "signals.json"))
    print("Locked queue", digest(out / "queue.json"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("lab", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--candidate", action="store_true", help="Use label-only output and attach the original text")
    args = cli.parse_args()
    run(args.lab, args.output, candidate=args.candidate)
