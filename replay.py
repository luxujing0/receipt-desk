"""Recheck the archived Spark runs and six workbooks using only Python's standard library."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
import sys
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parent
MANIFEST = "SHA256SUMS.txt"
# Commitment to the sorted relative paths in this release, not to a reviewer's local paths.
NAMES = "3d92bcea7733e189dd3dd3d7115752f05d418df3109b32833869bcbd2bb3a6e3"


def check_files():
    manifest = ROOT / MANIFEST
    if manifest.resolve() != manifest:
        raise ValueError(MANIFEST)
    lines = manifest.read_text(encoding="utf8").splitlines()
    items = [row.partition("  ") for row in lines]
    names = [name for _, _, name in items]
    if sha256("\n".join(names).encode()).hexdigest() != NAMES:
        raise ValueError(f"{MANIFEST} 文件列表与本次发布不符")
    for digest, _, name in items:
        path = ROOT / name
        if (not path.is_relative_to(ROOT) or path.resolve() != path or not path.is_file()
                or sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError(f"{name} 缺失或内容已变更，请用原始压缩包复核")
    return len(items)


def review_order(batch, folder):
    def load(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    queue = load("queue")
    lanes = batch["review_lanes"](load("inbox"), load("statement"), queue)
    original = [r["job"] for r in queue["rows"] if r["state"] == "REVIEW"]
    priority = sorted(original, key=lambda job: lanes[job]["lane"] != "priority")
    # The answer key scores the two fixed queues only after both have been ordered.
    truth = json.loads((folder.parent / "expected.json").read_bytes())["routes"]
    return {label: [job for job in jobs[:7] if truth[job] == "MATCH"]
            for label, jobs in (("original", original), ("priority", priority))}


def replay(output):
    checked = check_files()
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(ROOT), str(ROOT / "validation")]
    import check_decisions
    import contrast
    from report import dataset
    from verify import check, read

    with redirect_stdout(io.StringIO()):
        first, demo = check_decisions.evaluate(ROOT / "results")
        second, repeat = check_decisions.evaluate(ROOT / "repeat")
    check(first == second and demo == repeat, "16 单两轮运行记录不同")
    check(all(read(ROOT / d / "run.json")["mode"] == "local-inference" for d in ("results", "repeat")),
          "缺少原始本机推理记录")
    samples = dataset()["sets"]
    versions = [v for sample in samples for v in sample["versions"]]
    scores, _, _, _ = contrast.report()
    held = samples[0]["versions"][1]
    check(held["groups"]["all"]["routes"] == scores["spark"]["route_ok"]
          and held["controls"]["full"]["missing"] == scores["spark"]["missed"],
          "两种复算的封存组结果不一致")
    batch = runpy.run_path(str(ROOT / "batch/batch.py"))
    budget = {name: review_order(batch, ROOT / name / "revised") for name in ("holdout", "validation")}
    result = {
        "mode": "archived-replay", "files": checked, "workbooks": 2 + len(versions),
        "predictions": len(first) + len(second) + sum(v["metrics"]["messages"] for v in versions),
        "demo": {"jobs": len(demo["rows"]), "sent": sum(r["signal"] == "SENT" for r in demo["rows"]),
                 "matched": sum(r["state"] == "MATCH" for r in demo["rows"])},
        "routes_60": {k: v["route_ok"] for k, v in scores.items()},
        "found": scores["spark"]["found"], "expected": samples[0]["matches"],
        "missed": scores["spark"]["missed"], "extra": scores["spark"]["extra"],
        "passes_all_thresholds": held["passed"],
        "failed_checks": [k for k, passed in held["checks"].items() if not passed],
        "review_7": budget,
    }
    if output is not None:
        output.mkdir()
        folder = ROOT / "holdout/revised"
        with redirect_stdout(io.StringIO()):
            batch["export"](output, read(folder / "inbox.json"), read(folder / "queue.json"), "spark-v2",
                            statement=read(folder / "statement.json"), signals=read(folder / "signals.json"))
        check((output / "followup.html").read_bytes() == (ROOT / "batch/example.html").read_bytes(),
              "重建页面与发布样例不同，请勿使用本次输出")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--json", action="store_true", help="Print only machine-readable results")
    cli.add_argument("--output", type=Path, help="Also rebuild the 60-order page and CSVs in a new folder")
    options = cli.parse_args()
    try:
        r = replay(options.output)
    except FileExistsError:
        cli.exit(1, "未覆盖任何文件，请给 --output 指定一个尚不存在的新目录。\n")
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, ParseError, ImportError) as error:
        cli.exit(1, f"复核中止 / Verification stopped. {error}\n")
    if options.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    print(f"离线回放核验通过 · {r['files']} 项文件 · {r['workbooks']} 份工作簿 · {r['predictions']} 条保存的模型回答")
    print("仅复算虚构订单。本次没有运行模型、连接账户或确认真实收款。")
    d, routes = r["demo"], r["routes_60"]
    print(f"演示 {d['jobs']} 单，{d['sent']} 笔通知称已付，{d['matched']} 笔金额相符。")
    print(f"封存 60 单，全部设已付、关键词、本机 Spark 分流正确数依次为 "
          f"{routes['sent']}、{routes['rule']}、{routes['spark']}。")
    print(f"新版找回 {r['found']}/{r['expected']}，误列 {len(r['extra'])} 笔，漏配 " + "、".join(r["missed"]) + "。")
    for group, label in (("holdout", "封存组"), ("validation", "开发组")):
        b = r["review_7"][group]
        print(f"{label}只查 7 笔，原顺序可见 {len(b['original'])} 笔漏配，足额且无异常优先可见 "
              f"{len(b['priority'])} 笔。")
    if not r["passes_all_thresholds"]:
        print("模型未通过全部预设标准 · " + ", ".join(r["failed_checks"]))
    if options.output:
        print("已复建 60 单跟进页和两张 CSV ·", options.output / "followup.html")


if __name__ == "__main__":
    main()
