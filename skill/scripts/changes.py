"""A narrow idea generator: exact additive decompositions across two periods.
Inputs must be in the same units, exclusive, exhaustive and use comparable accounting.
No cross-country causal, margin, market-size or sales conclusions are permissible.
"""

import itertools
import json
from decimal import Decimal as D
from pathlib import Path


def derive(spec):
    terms = spec["components"]
    total = spec["total"]
    if (
        not terms
        or len(set(terms)) != len(terms)
        or total in terms
        or len(set(spec["periods"])) != 2
        or len(spec["periods"]) != 2
    ):
        raise ValueError("Bad schema")
    if not spec["unit"] or not spec["source"] or len(spec["records"]) < 2:
        raise ValueError("Missing metadata")
    start, end = spec["periods"]
    diff = {}
    rows = spec["records"]
    for obj, t in rows.items():
        for yr in (start, end):
            if set(t[yr]) != set([*terms, total]):
                raise ValueError("Missing or unexpected component")
            if sum(D(str(t[yr][k])) for k in terms) != D(str(t[yr][total])):
                raise ValueError(f"Inconsistent total {obj}/{yr}")
        diff[obj] = {
            k: D(str(t[end][k])) - D(str(t[start][k])) for k in [*terms, total]
        }
    for a, b in itertools.combinations(diff, 2):
        gaps = {k: diff[a][k] - diff[b][k] for k in [*terms, total]}
        if sum(gaps[k] for k in terms) != gaps[total]:
            raise ArithmeticError
        yield {
            "a": a,
            "b": b,
            "periods": [start, end],
            "unit": spec["unit"],
            "source": spec["source"],
            "change": {a: diff[a], b: diff[b]},
            "a_minus_b": gaps,
            "leaders_reversed": [k for k in terms if gaps[k] * gaps[total] < 0],
        }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                list(derive(json.loads(Path(args.spec).read_text(encoding="utf-8")))),
                default=str,
                ensure_ascii=False,
                indent=2,
            )
        )
    except (OSError, ValueError, TypeError, ArithmeticError, IndexError, KeyError) as e:
        parser.error(str(e))
