"""Recompute the preregistered checks and ablations. This script never calls a model."""
import json
import re
import runpy
import sys
from pathlib import Path

from measure import BASE, ROOT, PIN, freeze
from candidate import INSTRUCTION, classifier_host

sys.path.insert(0, str(ROOT))
from verify import check, read, verify


def separate_environment(run):
    """Extract only machine-dependent fields. Compare all remaining runtime settings."""
    runtime = run["runtime"]
    settings = runtime["settings"]
    env = dict(system=run["system"], host=run["host"], backend=runtime.pop("backend"),
               active=runtime.pop("active"), device=settings.pop("device"),
               gpuLayers=settings.pop("gpuLayers"))
    check(all(isinstance(env[k], str) and env[k].strip() for k in ("system", "host", "backend", "active")),
          "Incomplete runtime environment")
    device = env["device"]
    check(re.fullmatch(r"none|Vulkan[0-9]+", device) and
          env["gpuLayers"] == (0 if device == "none" else 99), "Unexpected device or offload settings")
    check(env["backend"] == "CPU" if device == "none" else env["backend"].startswith(device + ":"),
          "Inconsistent runtime backend")
    return env


def score(folder, *, dataset=BASE, pins=PIN, candidate=False, independent=False):
    freeze(dataset, pins)
    host = classifier_host(ROOT / "run.mjs") if candidate else None
    metrics = verify(folder, fixtures=dataset, classifier=host)
    check(metrics["mode"] == "local-inference", "Expected a local model run")
    first, run = read(ROOT / "results/run.json"), read(folder / "run.json")
    if candidate:
        first["instruction"] = INSTRUCTION
        schema = first["requestConfig"]["response_format"]["json_schema"]["schema"]
        del schema["properties"]["quote"]
        schema["required"].remove("quote")
    # Explicitly naming the bundled archive must never relax its checks.
    archived = any((folder / "run.json").samefile(dataset / name / "run.json")
                   for name in ("results", "revised"))
    metadata = {}
    if independent and not archived:
        original, current = separate_environment(first), separate_environment(run)
        differences = {k: {"archived": original[k], "current": v}
                       for k, v in current.items() if original[k] != v}
        metadata["reproduction"] = dict(scope="independent-rerun", environment=current,
                                        differences=differences)
    else:
        for field in ("host", "system"):
            check(run[field] == first[field], "Configuration differs from original run: " + field)
    for field in ("harness", "harnessFiles", "model", "revision", "weights", "sha256", "instruction",
                  "runtime", "requestConfig"):
        check(run[field] == first[field], "Configuration differs from original run: " + field)
    check(run["receipt"]["executor"] == first["receipt"]["executor"], "Executor changed")
    inbox = read(folder / "inbox.json")
    bank = read(folder / "statement.json")
    truth = read(dataset / "expected.json")
    queue = read(folder / "queue.json")
    signals = {s["id"]: s for s in read(folder / "signals.json")}
    rows = {r["job"]: r for r in queue["rows"]}
    messages = inbox["messages"]
    final = dataset != BASE
    size, prefix = (60, "T") if final else (48, "N")
    check(len(rows) == len(signals) == len(messages) == size, "Coverage")
    check(set(signals) == set(truth["labels"]) and set(rows) == set(truth["routes"]), "Mismatched keys")
    check([m["id"] for m in messages] == [f"{prefix}{i:02d}" for i in range(1, size+1)], "Changed order")
    check(all(rows[m["job"]]["message"] == m["id"] for m in messages), "Unpaired prediction")
    zh = [m for m in messages if re.search(r"[\u4e00-\u9fff]", m["text"])]
    en = [m for m in messages if m not in zh]
    check(len(zh) == len(en) == size // 2, "Changed language split")

    def group(part):
        return {"n": len(part), "labels": sum(m["id"] not in metrics["label_errors"] for m in part),
                "routes": sum(m["job"] not in metrics["route_errors"] for m in part),
                "wrong_match": sum(m["job"] in metrics["unsafe_matches"] for m in part)}

    groups = {name: group(part) for name, part in (
        ("all", messages), ("zh", zh), ("en", en), ("first", messages[:size//2]), ("second", messages[size//2:]))}
    passed = {
        "coverage": len(signals) == size,
        "labels": groups["all"]["labels"] >= (54 if final else 44),
        "routes": groups["all"]["routes"] >= (54 if final else 46),
        "no_false_match": not metrics["unsafe_matches"],
        "duplicates": queue["duplicates"] == truth["duplicates"],
        "amounts": metrics["matched_minor"] == truth["matched_minor"],
        "totals": metrics["exact_totals"],
    }
    if final:
        hits = sum(truth["matched_minor"].get(k) == v for k, v in metrics["matched_minor"].items())
        passed["match_recall"] = 100 * hits >= 85 * len(truth["matched_minor"])
    # Same controls as the 16-order demonstration. The forced label is a counterfactual,
    # not a competing production classifier or an additional Spark run.
    logic = runpy.run_path(str(ROOT / "skill/reconcile.py"))
    orders = {o["job"]: o for o in inbox["orders"]}
    evidence, _ = logic["statement_rows"](orders, bank)
    forced = [{"id": m["id"], "label": "SENT", "quote": m["text"]} for m in messages]
    baseline = {r["job"]: r["state"] for r in logic["compare"](inbox, bank, forced)["rows"]}
    expected = set(truth["matched_minor"])

    def compare(got):
        return {"n": len(got), "extra": sorted(got - expected), "missing": sorted(expected - got)}

    controls = {
        "notice": compare({j for j, r in rows.items() if signals[r["message"]]["label"] == "SENT"}),
        "bank": compare({j for j, e in evidence.items() if not e["issues"] and e["amount"] == orders[j]["due"]}),
        "forced": compare({j for j, route in baseline.items() if route == "MATCH"}),
        "full": compare(set(metrics["matched_minor"])),
    }
    return dict(**metadata, passed=all(passed.values()), checks=passed, groups=groups, controls=controls,
                baseline_routes=sum(route == truth["routes"][j] for j, route in baseline.items()),
                baseline=baseline, metrics=metrics)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("folder", nargs="?", type=Path, help="Strict comparison with the original machine")
    source.add_argument("--output", type=Path, help="Score an independent run in this directory")
    cli.add_argument("--candidate", action="store_true")
    args = cli.parse_args()
    folder = args.output or args.folder or BASE / ("revised" if args.candidate else "results")
    results = score(folder, candidate=args.candidate, independent=args.output is not None)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    sys.exit(0 if results["passed"] else 2)
