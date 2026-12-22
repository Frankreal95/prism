"""Strict per-cell matching for native tables against a separately prepared manifest."""

import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def extract(pptx, slide, table):
    with zipfile.ZipFile(pptx) as doc:
        root = ET.fromstring(doc.read("ppt/slides/slide%d.xml" % slide))
    node = root.findall(".//{*}tbl")[table - 1]

    def text(cell):
        if any(cell.get(x, "1") != "1" for x in ("rowSpan", "gridSpan")) or any(
            cell.get(x, "0") != "0" for x in ("hMerge", "vMerge")
        ):
            raise ValueError("Merged cells are unsupported")
        return "".join(el.text or "" for el in cell.findall(".//{*}t")).strip()

    return [
        [text(c) for c in row.findall("./{*}tc")] for row in node.findall("./{*}tr")
    ]


def bind(data):
    if len(data) < 2 or len(data[0]) < 2 or any(len(r) != len(data[0]) for r in data):
        raise ValueError("Missing or irregular matrix")
    col = data[0][1:]
    row = [r[0] for r in data[1:]]
    if any(len(x) != len(set(x)) or not all(x) for x in (col, row)):
        raise ValueError("Empty or duplicated headers")
    return {
        (r[0], c): str(v).strip().replace("−", "-")
        for r in data[1:]
        for c, v in zip(col, r[1:])
    }


def diff(target, actual):
    x = bind(target)
    y = bind(actual)
    return [
        {"key": k, "want": x.get(k), "got": y.get(k)}
        for k in sorted(set(x) | set(y))
        if x.get(k) != y.get(k)
    ]


def audit(file, manifest):
    results = []
    if not manifest:
        raise ValueError("No tables specified")
    for doc in manifest:
        s, t = doc["slide"], doc["table"]
        if s < 1 or t < 1 or not doc["source"]:
            raise ValueError("Invalid location or source")
        results.append(
            dict(
                slide=s,
                table=t,
                source=doc["source"],
                errors=diff(doc["cells"], extract(file, s, t)),
            )
        )
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx")
    parser.add_argument("manifest")
    args = parser.parse_args()
    try:
        res = audit(
            args.pptx, json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        sys.exit(int(any(m["errors"] for m in res)))
    except (
        ET.ParseError,
        zipfile.BadZipFile,
        OSError,
        ValueError,
        TypeError,
        ArithmeticError,
        IndexError,
        KeyError,
    ) as e:
        parser.error(str(e))
