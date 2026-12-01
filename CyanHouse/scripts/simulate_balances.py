"""Made-up history for the Balances tab's charts, to see them before real
history has piled up.

    python -m scripts.simulate_balances            # 10 days before the real history
    python -m scripts.simulate_balances --days 20
    python -m scripts.simulate_balances --clear    # remove it again

Hourly samples, ending where the real history starts (or now, with none)
and arriving at its first figures, so the two join. Each provider gets a
top-up on the way, to see one is not counted as spending. Every row is
marked `sim` = 1: the tab says so while any is in view, and --clear
deletes exactly those. A second run replaces the first.
"""
import argparse
import random
import time

from api.services import balances

HOUR = 3600


def _first_real(conn, provider: str, metric: str, default: float) -> tuple[float, float]:
    row = conn.execute("SELECT ts, value FROM samples WHERE provider = ? AND metric = ? AND sim = 0 "
                       "ORDER BY ts LIMIT 1", (provider, metric)).fetchone()
    return (row["ts"], row["value"]) if row else (time.time(), default)


def simulate(days: int) -> int:
    rng = random.Random(42)
    rows = []
    with balances.connect() as conn:
        # Walked backwards from the first real figure: each hour before it
        # had spent a little less.
        end, used = _first_real(conn, "openrouter", "used_usd", 13.0)
        _, balance = _first_real(conn, "openrouter", "balance_usd", 7.0)
        total = used + balance
        topup_at = end - 7 * 86400
        for h in range(days * 24):
            ts = end - (h + 1) * HOUR
            used = max(0.0, used - rng.uniform(0, 0.05) * (1 if 8 <= time.localtime(ts).tm_hour <= 23 else 0.2))
            if ts < topup_at:
                total_then = total - 5.0  # before the top-up
            else:
                total_then = total
            rows += [(ts, "openrouter", "used_usd", used), (ts, "openrouter", "balance_usd", total_then - used)]

        end, balance = _first_real(conn, "nanogpt", "balance_usd", 0.9)
        topup_at = end - 4 * 86400
        for h in range(days * 24):
            ts = end - (h + 1) * HOUR
            balance += rng.uniform(0, 0.012)
            if abs(ts - topup_at) < HOUR / 2:
                balance -= 1.0  # before the top-up, a dollar less
            rows.append((ts, "nanogpt", "balance_usd", max(0.0, balance)))

        end, pct = _first_real(conn, "chatgpt", "used_pct_43200", 1.0)
        for h in range(days * 24):
            ts = end - (h + 1) * HOUR
            if rng.random() < 0.15:
                pct = max(0.0, pct - rng.choice([0.0, 0.1, 0.2]))
            rows.append((ts, "chatgpt", "used_pct_43200", round(pct, 1)))

        conn.execute("DELETE FROM samples WHERE sim = 1")
        conn.executemany("INSERT INTO samples(ts, provider, metric, value, sim) VALUES(?, ?, ?, ?, 1)", rows)
    return len(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--days", type=int, default=10)
    p.add_argument("--clear", action="store_true", help="remove the simulated history")
    args = p.parse_args()
    balances.init_db()
    if args.clear:
        with balances.connect() as conn:
            n = conn.execute("DELETE FROM samples WHERE sim = 1").rowcount
        print(f"removed {n} simulated samples")
    else:
        print(f"wrote {simulate(args.days)} simulated samples ({args.days} days)")


if __name__ == "__main__":
    main()
