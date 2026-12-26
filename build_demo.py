"""Bundle checked, synthetic run evidence and its workbook into a portable offline page."""
import base64
import json
import sys
from pathlib import Path

from zipfile import ZipFile

from verify import HERE, read, read_sheet, verify


def build(folder, dest):
    metrics = verify(folder)
    if metrics["mode"] != "local-inference":
        raise ValueError("A replay cannot be presented as a local model run")
    bundle = {key: read(folder / (key + ".json")) for key in ("inbox", "statement", "run", "queue", "signals")}
    bundle["metrics"] = metrics
    bundle["expected"] = read(HERE / "fixtures" / "expected.json")
    # Read the workbook back. The evidence panel shows cells, not a second
    # presentation of the JSON report that originally generated the workbook.
    with ZipFile(folder / "receipt-desk.xlsx") as book:
        detail = read_sheet(book, 2)
        bundle["sheet"] = {
            detail[f"A{n}"]: {"row": n, "values": [detail[f"{col}{n}"] for col in "ABCDEFGIJK"]}
            for n in range(5, len(bundle["queue"]["rows"]) + 5)
        }
    data = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    source = (HERE / "demo_template.html").read_text(encoding="utf-8")
    book = base64.b64encode((folder / "receipt-desk.xlsx").read_bytes()).decode("ascii")
    dest.write_text(source.replace("__BOOK__", book).replace("__RUN__", data), encoding="utf-8")
    print(dest.name, dest.stat().st_size)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
