"""Replay three label sources on one immutable 60-order example. Python 3.11+, offline."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "holdout" / "revised"
CONTROL_HASH = "8a2485edc8c38d914382494b7503602de9b47437b083c79075d35dc9930a9529"
ROUTES = ("MATCH", "REVIEW", "WAIT", "CLOSED")


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Unexpected bytes in " + path.name)
    return data


def report():
    engine = runpy.run_path(str(HERE / "skill/reconcile.py"))
    archive = runpy.run_path(str(HERE / "second-look/build.py"))
    read = archive["read"]
    run = read(SAMPLE / "run.json", archive["RUN_HASH"])
    files = run["receipt"]
    inbox, lines, predictions = [read(SAMPLE / n, files["inputs"][n])
                                  for n in ("inbox.json", "statement.json", "signals.json")]
    original = read(SAMPLE / "queue.json", files["outputs"]["queue.json"])
    messages = engine["index"](inbox["messages"], "id")
    model = engine["index"](predictions, "id")
    if len(messages) != 60 or model.keys() != messages.keys():
        raise ValueError("Expected all 60 local predictions")
    for mid, m in messages.items():
        s = model[mid]
        if s["quote"] != m["text"] or json.loads(s["raw"]) != {"label": s["label"]}:
            raise ValueError("Unverified prediction " + mid)
    checked(HERE / "control.py", CONTROL_HASH)
    text_rule = runpy.run_path(str(HERE / "control.py"))["classify"]

    def replay(classify):
        signals = [{"id": mid, "quote": m["text"], "label": classify(m["text"])}
                   for mid, m in messages.items()]
        if any(s["label"] not in engine["LABELS"] for s in signals):
            raise ValueError("Invalid control label")
        return engine["compare"](inbox, lines, signals)

    runs = {"sent": replay(lambda text: "SENT"), "rule": replay(text_rule),
            "spark": engine["compare"](inbox, lines, predictions)}
    if runs["spark"] != original:
        raise ValueError("Spark replay is not the archived queue")
    # The reference labels are used only after all three routes have been produced.
    truth = read(SAMPLE.parent / "expected.json", archive["ANSWER_HASH"])
    routes, labels = truth["routes"], truth["labels"]
    if len(routes) != 60 or set(labels) != set(messages):
        raise ValueError("Reference set changed")
    expected = {j for j, route in routes.items() if route == "MATCH"}
    rows = {name: engine["index"](payload["rows"], "job") for name, payload in runs.items()}
    stats, pairs = {}, {}
    for name, group in rows.items():
        if set(group) != set(routes):
            raise ValueError("Order set changed")
        counts = Counter(r["state"] for r in group.values())
        matches = {j for j, r in group.items() if r["state"] == "MATCH"}
        stats[name] = dict(
            label_ok=sum(r["signal"] == labels[r["message"]] for r in group.values()),
            route_ok=sum(r["state"] == routes[j] for j, r in group.items()),
            orders={s: counts[s] for s in ROUTES}, found=len(matches & expected),
            extra=sorted(matches - expected), missed=sorted(expected - matches))
        if name == "spark":
            continue
        pair = {"both_right": [], "fixed": [], "lost": [], "both_wrong": []}
        for j, r in group.items():
            was = r["state"] == routes[j]
            now = rows["spark"][j]["state"] == routes[j]
            name_of_cell = ("both_right" if now else "lost") if was else ("fixed" if now else "both_wrong")
            pair[name_of_cell].append(j)
        pairs[name] = pair
    return stats, pairs, rows, routes


if __name__ == "__main__":
    stats, pairs, rows, truth = report()
    print(json.dumps({"scores": stats, "paired_vs_spark": pairs}, indent=2))
    print("job   always-sent       text-rule         Spark             reference")
    for job, target in truth.items():
        decisions = [rows[a][job] for a in ("sent", "rule", "spark")]
        cells = [f"{r['signal']}/{r['state']}" for r in decisions]
        print(job, *(x.ljust(17) for x in cells), target, sep=" ")
