"""Local blind comparisons. No network, no dispatch and no write-back to source files."""

import argparse
import hashlib
import json
import os
import random
import secrets
from collections import Counter
from io import BytesIO
from pathlib import Path

ROLES = ("original", "candidate")
AXES = ("art", "task", "overall")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with Path(path).open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def png(path):
    from PIL import Image

    with Image.open(path) as im:
        require(
            not getattr(im, "is_animated", False),
            "Export corresponding stills separately",
        )
        require(
            not im.info.get("icc_profile"),
            "Convert profiled images to untagged sRGB before comparing",
        )
        raw = im.convert("RGBA")
        clean = Image.frombytes("RGBA", im.size, raw.tobytes())
        stream = BytesIO()
        clean.save(stream, format="PNG")
        return stream.getvalue(), im.size


def prepare(dest, original, candidate, a, b, seats, task):
    dest = Path(dest).resolve()
    require(not dest.exists(), "Choose a new directory")
    require(type(seats) is int and 1 <= seats <= 100, "Use 1 to 100 seats")
    require(
        len(a) == len(b) > 0 and task.strip(),
        "Need a task and matching image sequences",
    )
    sources = [Path(x).resolve(strict=True) for x in (original, candidate)]
    require(
        not sources[0].samefile(sources[1]), "Preserve both source files separately"
    )
    rng = random.SystemRandom()
    ids = list(map(str, rng.sample(range(101, 1000), 2)))
    runs = {}
    for i, paths in enumerate(zip(a, b), 1):
        frames = [png(p) for p in paths]
        require(frames[0][1] == frames[1][1], "Mismatch in corresponding frame sizes")
        for name, (data, _) in zip(ids, frames):
            runs[f"{name}-{i}.png"] = data
    code = secrets.token_hex(8)
    key = dict(
        case=code,
        task=task,
        seats=seats,
        mapping=dict(zip(ROLES, ids)),
        sources={
            role: dict(file=os.path.relpath(p, dest), sha256=digest(p))
            for role, p in zip(ROLES, sources)
        },
        packets={},
    )
    orders = list(range(seats))
    rng.shuffle(orders)
    offset = rng.randrange(2)
    dest.mkdir(parents=True, exist_ok=False)
    for seat, value in enumerate(orders, 1):
        folder = dest / f"seat-{seat}"
        folder.mkdir()
        order = ids[::-1] if (value + offset) % 2 else list(ids)
        filenames = [f"{name}-{i}.png" for name in order for i in range(1, len(a) + 1)]
        prompt = (
            task + "\n请按下列顺序查看，每个编号对应一件作品。\n" + "\n".join(filenames)
        )
        prompt += "\nart 美术 / task 读者任务 / overall 综合。填编号字符串、tie 或 none。proof 逐件写出视觉证据，reason 说明取舍。\n"
        ballot = dict(
            case=code,
            seat=seat,
            art="",
            task="",
            overall="",
            proof={name: "" for name in order},
            reason="",
        )
        files = {f: runs[f] for f in filenames}
        files.update(
            {"readme.txt": prompt.encode(), "ballot.json": encode(ballot).encode()}
        )
        for name, buf in files.items():
            (folder / name).write_bytes(buf)
        key["packets"][str(seat)] = dict(
            order=order, files={f: sha(buf) for f, buf in files.items()}
        )
    payload = encode(key).encode()
    (dest / "private.json").write_bytes(payload)
    (dest / "private.sha256").write_text(sha(payload) + "\n", encoding="ascii")
    return dict(case=code, seats=seats, fingerprint=sha(payload))


def validate(dest):
    dest = Path(dest)
    path = dest / "private.json"
    require(
        digest(path) == (dest / "private.sha256").read_text().strip(), "Key changed"
    )
    key = read(path)
    require(
        set(key["mapping"]) == set(ROLES) and len(set(key["mapping"].values())) == 2,
        "Bad mapping",
    )
    require(
        set(key["packets"]) == {str(i + 1) for i in range(key["seats"])},
        "Seat count changed",
    )
    for role in ROLES:
        item = key["sources"][role]
        require(
            digest(dest / item["file"]) == item["sha256"], "Source changed: " + role
        )
    for seat, data in key["packets"].items():
        folder = dest / f"seat-{seat}"
        require(set(data["order"]) == set(key["mapping"].values()), "Mismatched codes")
        for f, h in data["files"].items():
            require(digest(folder / f) == h, f"Packet changed: {seat}/{f}")
    return key


def recommendation(results, status):
    primary = results["overall"]
    if primary == "none" or all(status[k] == "fail" for k in ROLES):
        return "revise"
    if "unknown" in status.values():
        return "pending"
    if (
        primary == "candidate"
        and results["art"] == "candidate"
        and results["task"] in ("candidate", "tie")
        and status["candidate"] == "pass"
    ):
        return "candidate"
    if status["original"] == "pass":
        return "original"
    return "revise"


def nonempty(item):
    return isinstance(item, str) and item.strip()


def tally(dest, votes, checks=None):
    key = validate(dest)
    ids = {v: k for k, v in key["mapping"].items()}
    seen = set()
    counts = {axis: Counter() for axis in AXES}
    require(isinstance(votes, list), "Expected a list of ballots")
    for vote in votes:
        seat = vote["seat"]
        require(
            type(seat) is int and str(seat) in key["packets"] and seat not in seen,
            "Unknown or duplicate seat",
        )
        require(vote["case"] == key["case"], "Case mismatch")
        require(
            nonempty(vote["reason"])
            and isinstance(vote["proof"], dict)
            and set(vote["proof"]) == set(ids)
            and all(map(nonempty, vote["proof"].values())),
            "Missing evidence",
        )
        for axis in AXES:
            value = vote[axis]
            require(value in (*ids, "tie", "none"), "Invalid choice")
            counts[axis][ids.get(value, value)] += 1
        seen.add(seat)
    if checks is None:
        checks = {k: dict(status="unknown", evidence="unverified") for k in ROLES}
    require(set(checks) == set(ROLES), "Need quality evidence for both sources")
    status = {}
    for role in ROLES:
        item = checks[role]
        require(
            item["status"] in ("pass", "fail", "unknown")
            and nonempty(item["evidence"]),
            "Missing check evidence",
        )
        status[role] = item["status"]
    results = {
        axis: next(
            (k for k, n in votes_for_axis.items() if n * 2 > key["seats"]),
            "no-majority",
        )
        for axis, votes_for_axis in counts.items()
    }
    return dict(
        case=key["case"],
        planned=key["seats"],
        received=len(seen),
        counts=counts,
        majority=results,
        checks=checks,
        recommendation=recommendation(results, status),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="operation", required=True)
    start = subs.add_parser("prepare")
    start.add_argument("dest")
    for arg in (*ROLES, "task"):
        start.add_argument("--" + arg, required=True)
    for arg in ("a", "b"):
        start.add_argument("--" + arg, nargs="+", required=True)
    start.add_argument("--seats", type=int, default=3)
    end = subs.add_parser("tally")
    end.add_argument("dest")
    end.add_argument("votes")
    end.add_argument("--checks")
    args = vars(cli.parse_args())
    try:
        if args.pop("operation") == "prepare":
            result = prepare(**args)
        else:
            result = tally(
                args["dest"],
                read(args["votes"]),
                read(args["checks"]) if args["checks"] else None,
            )
        print(encode(result), end="")
    except (ImportError, OSError, ValueError, KeyError, TypeError, IndexError) as e:
        cli.error(str(e))


if __name__ == "__main__":
    main()
