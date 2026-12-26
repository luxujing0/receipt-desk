"""Paired, fixed-configuration validation. No model or network for the default check."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent / "validation"
sys.path.insert(0, str(DEV))
from candidate import classifier_host
from measure import digest, freeze, run
from score import score

PIN = {
    "inbox.json": "5dd2f2215b27b1495b8899e9705d0e1bb942ef037a70ec53d9b84fd9a99154ff",
    "statement.json": "199b59572d5e1c280f8d75161fafcb0a3bcb331000ce7f51a68ae2ee8e0dd778",
    "expected.json": "7fdd7e60577e1a8b03ea2521b936a57584cbed03996891323a0b42a3d6654570",
    "PROTOCOL.md": "c6af8efe8da3328c08730d897e3a81245f59aae5bdf88ac63a1b79d6a6da42af",
}
CLASSIFIER = "94ce160544c6989dee8cbecd0d70917734522678c871e2367f74278f2a50ec8b"


def locked():
    freeze(HERE, PIN)
    if (hashlib.sha256(classifier_host(HERE.parent / "run.mjs")).hexdigest() != CLASSIFIER
            or digest(DEV / "selection.json") != "33dde70542fe951c154953f0f1ec62ec0646d116f942970dbbbf0203dd37dc17"):
        raise ValueError("The selected host or development comparison changed")


def paired(folder=HERE):
    locked()
    independent = folder.resolve() != HERE
    results = {name: score(folder / name, dataset=HERE, pins=PIN, candidate=(name == "revised"),
                           independent=independent) for name in ("results", "revised")}
    if independent:
        original, revised = (result.get("reproduction") for result in results.values())
        if not original or not revised:
            raise ValueError("Do not mix archived and independent results")
        if original["environment"] != revised["environment"]:
            raise ValueError("The two versions ran in different environments")
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", type=Path, metavar="LAB", help="Run both frozen versions locally")
    cli.add_argument("--output", type=Path, help="Independent rerun directory, new for --run or existing to rescore")
    args = cli.parse_args()
    locked()
    if args.run:
        if not args.output:
            cli.error("Supply a new directory with --output")
        args.output.mkdir()
        for name in ("results", "revised"):
            run(args.run, args.output / name, HERE, PIN, candidate=(name == "revised"))
    results = paired(args.output or HERE)
    for name, result in results.items():
        print(name, json.dumps({k: v for k, v in result.items() if k != "baseline"}, ensure_ascii=False))
    sys.exit(0 if results["revised"]["passed"] else 2)
