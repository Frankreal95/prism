"""One-sided exact lower bound illustration. Requires independent, preregistered binary tasks."""

import json
from math import ceil, exp, fsum, lgamma, log, log1p, log10


def tail(n, k, p):
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    return fsum(
        exp(
            lgamma(n + 1)
            - lgamma(i + 1)
            - lgamma(n - i + 1)
            + i * log(p)
            + (n - i) * log1p(-p)
        )
        for i in range(k, n + 1)
    )


def lower(n, k, alpha=0.05):
    if (
        not isinstance(n, int)
        or not isinstance(k, int)
        or n < 1
        or not 0 <= k <= n
        or not 0 < alpha < 1
    ):
        raise ValueError
    if k == 0:
        return 0.0
    if k == n:
        return alpha ** (1 / n)
    l, r = 0.0, 1.0
    for _ in range(60):
        x = (l + r) / 2
        if tail(n, k, x) >= alpha:
            r = x
        else:
            l = x
    return l


def record(n, k):
    p = lower(n, k)
    return dict(
        n=n,
        wins=k,
        point=k / n,
        lower95=p,
        lower_odds=p / (1 - p),
        win_loss_odds=(k / (n - k) if k < n else None),
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("n", type=int)
    cli.add_argument("wins", type=int)
    cli.add_argument("--target", type=float, default=100)
    args = cli.parse_args()
    target = args.target
    if not (0 < target <= 1e9 and 0 <= args.wins <= args.n and 1 <= args.n <= 100000):
        cli.error("Use 1..100000 trials, 0..n wins, 0 < target <= 1e9")
    probability = target / (1 + target)
    print(
        json.dumps(
            dict(
                record=record(args.n, args.wins),
                target=target,
                win_probability=probability,
                rating_gap=400 * log10(target),
                minimum_all_successes=ceil(log(0.05) / log(probability)),
            ),
            indent=2,
        )
    )
