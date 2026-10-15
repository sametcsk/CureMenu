"""AI cost report from recorded llm_usage telemetry.

Computes per-feature average cost/tokens PER INTERACTION (grouping model calls by
request_id, since one interaction — e.g. a CureBot turn through the graph — can be
several model calls), then projects light/normal/heavy per-user monthly cost and
simulates N active users.

Scenarios are configurable (do NOT hard-code business truth): pass --scenarios
<json> to override the defaults below. Costs are None until verified prices are
in config/pricing.json — token usage is always shown.

Usage:
    python -m scripts.cost_report
    python -m scripts.cost_report --scenarios my_scenarios.json --users 10 50 100
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from statistics import median, quantiles

from src.database import _ensure_db, get_connection
from src.pricing import estimate_cost, price_for

# Configurable working assumptions — interactions per active user per month.
DEFAULT_SCENARIOS = {
    "light": {"curebot": 6, "menu_analysis": 2, "weekly_plan": 1, "fridge_analysis": 2, "shopping_list": 1},
    "normal": {"curebot": 20, "menu_analysis": 8, "weekly_plan": 4, "fridge_analysis": 10, "shopping_list": 4},
    "heavy": {"curebot": 60, "menu_analysis": 20, "weekly_plan": 8, "fridge_analysis": 25, "shopping_list": 10},
}
DEFAULT_USER_COUNTS = [350, 700, 1000]


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    if len(values) < 20:
        return float(max(values))
    return float(quantiles(values, n=20, method="inclusive")[-1])


def fiyatsiz_modeller() -> list[str]:
    """llm_usage'ta görünen ama fiyatı tanımsız modeller (maliyet n/a'ya düşer)."""
    _ensure_db()
    with get_connection(None) as conn:
        rows = conn.execute("SELECT DISTINCT model FROM llm_usage").fetchall()
    eksik = []
    for (model,) in rows:
        fiyat = price_for(str(model or ""))
        if fiyat.input_price is None or fiyat.output_price is None:
            eksik.append(str(model or "?"))
    return sorted(eksik)


def per_feature_averages() -> dict[str, dict]:
    """Average cost/tokens/model-calls per INTERACTION (request_id), by feature."""
    _ensure_db()
    with get_connection(None) as conn:
        rows = conn.execute(
            """
            SELECT feature, request_id, model, estimated_cost,
                   input_tokens, output_tokens, cached_tokens, total_tokens,
                   image_count, latency_ms
            FROM llm_usage
            """
        ).fetchall()
    by_interaction: dict[tuple[str, str], dict] = {}
    for feature, request_id, model, recorded_cost, input_tokens, output_tokens, cached_tokens, total_tokens, image_count, latency_ms in rows:
        key = (str(feature or "unknown"), str(request_id or ""))
        item = by_interaction.setdefault(key, {
            "cost": 0.0,
            "unpriced": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "tokens": 0,
            "latency_sum": 0.0,
            "calls": 0,
        })
        input_tokens = int(input_tokens or 0)
        output_tokens = int(output_tokens or 0)
        cached_tokens = int(cached_tokens or 0)
        image_count = int(image_count or 0)
        if recorded_cost is None:
            computed_cost, _currency = estimate_cost(
                str(model or ""),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=cached_tokens,
                image_count=image_count,
            )
        else:
            computed_cost = float(recorded_cost)
        if computed_cost is None:
            item["unpriced"] += 1
        else:
            item["cost"] += float(computed_cost)
        item["input_tokens"] += input_tokens
        item["output_tokens"] += output_tokens
        item["cached_tokens"] += cached_tokens
        item["tokens"] += int(total_tokens or (input_tokens + output_tokens))
        item["latency_sum"] += float(latency_ms or 0)
        item["calls"] += 1

    per_feature: dict[str, list] = defaultdict(list)
    for (feature, _request_id), item in by_interaction.items():
        calls = int(item["calls"] or 0)
        per_feature[feature].append({
            "cost": item["cost"],
            "unpriced": item["unpriced"],
            "input_tokens": item["input_tokens"],
            "output_tokens": item["output_tokens"],
            "cached_tokens": item["cached_tokens"],
            "tokens": item["tokens"],
            "latency_ms": item["latency_sum"] / calls if calls else 0,
            "calls": calls,
        })
    result: dict[str, dict] = {}
    for feature, interactions in per_feature.items():
        n = len(interactions)
        any_unpriced = any(item["unpriced"] for item in interactions)
        costs = [item["cost"] for item in interactions]
        tokens = [item["tokens"] for item in interactions]
        latencies = [item["latency_ms"] for item in interactions]
        avg_cost = None if any_unpriced else round(sum(costs) / n, 8)
        result[feature] = {
            "interactions": n,
            "avg_cost": avg_cost,
            "min_cost": None if any_unpriced else round(min(costs), 8),
            "median_cost": None if any_unpriced else round(float(median(costs)), 8),
            "p95_cost": None if any_unpriced else round(_p95(costs), 8),
            "avg_input_tokens": round(sum(item["input_tokens"] for item in interactions) / n, 1),
            "avg_output_tokens": round(sum(item["output_tokens"] for item in interactions) / n, 1),
            "avg_cached_tokens": round(sum(item["cached_tokens"] for item in interactions) / n, 1),
            "avg_tokens": round(sum(tokens) / n, 1),
            "min_tokens": int(min(tokens)),
            "median_tokens": round(float(median(tokens)), 1),
            "p95_tokens": round(_p95(tokens), 1),
            "avg_latency_ms": round(sum(latencies) / n, 1),
            "median_latency_ms": round(float(median(latencies)), 1),
            "p95_latency_ms": round(_p95(latencies), 1),
            "avg_model_calls": round(sum(item["calls"] for item in interactions) / n, 2),
        }
    return result


def user_monthly_cost(scenario: dict[str, int], averages: dict[str, dict]) -> tuple[float | None, int]:
    total_cost, total_tokens, priced = 0.0, 0, True
    for feature, count in scenario.items():
        stats = averages.get(feature)
        if not stats:
            continue
        total_tokens += int(stats["avg_tokens"] * count)
        if stats["avg_cost"] is None:
            priced = False
        elif priced:
            total_cost += stats["avg_cost"] * count
    return (round(total_cost, 6) if priced else None), total_tokens


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", help="JSON file overriding light/normal/heavy scenarios")
    parser.add_argument("--users", nargs="*", type=int, default=DEFAULT_USER_COUNTS)
    args = parser.parse_args()

    scenarios = DEFAULT_SCENARIOS
    if args.scenarios:
        scenarios = json.loads(open(args.scenarios, encoding="utf-8").read())

    for model in fiyatsiz_modeller():
        print(f"UYARI: '{model}' modelinin fiyatı config/pricing.json'da yok; maliyet n/a.")
    averages = per_feature_averages()
    print("=== Per-feature averages (per interaction) ===")
    if not averages:
        print("  No llm_usage data yet. Exercise the app, then re-run.")
    for feature, stats in sorted(averages.items()):
        cost = "n/a (pricing not configured)" if stats["avg_cost"] is None else f"{stats['avg_cost']}"
        print(
            f"  {feature:16} interactions={stats['interactions']:4} "
            f"avg_calls={stats['avg_model_calls']:<4} "
            f"avg_input={stats['avg_input_tokens']:8} avg_output={stats['avg_output_tokens']:8} "
            f"avg_cached={stats['avg_cached_tokens']:8} avg_total={stats['avg_tokens']:8} "
            f"avg_latency_ms={stats['avg_latency_ms']:8} avg_cost={cost}"
        )
        print(
            f"  {'':16} min/median/p95 tokens={stats['min_tokens']}/"
            f"{stats['median_tokens']}/{stats['p95_tokens']} "
            f"latency_ms={stats['median_latency_ms']}/{stats['p95_latency_ms']} "
            f"cost={stats['min_cost']}/{stats['median_cost']}/{stats['p95_cost']}"
        )

    print("\n=== Per active user / month (A. VARIABLE AI COST) ===")
    per_user: dict[str, float | None] = {}
    for name, scenario in scenarios.items():
        cost, tokens = user_monthly_cost(scenario, averages)
        per_user[name] = cost
        cost_str = "n/a" if cost is None else f"{cost}"
        print(f"  {name:7} tokens/mo={tokens:9}  AI_cost/mo={cost_str}")

    print("\n=== Fleet simulation (VARIABLE AI COST only) ===")
    print("  NOTE: This is AI (A) cost only. Fixed/semi-fixed infra (B) and other")
    print("  variable infra (C) are separate; do NOT linearly divide Railway RAM per user.")
    for name, cost in per_user.items():
        if cost is None:
            print(f"  {name:7}: n/a until pricing configured")
            continue
        line = "  ".join(f"{u}u={round(cost * u, 2)}" for u in args.users)
        print(f"  {name:7}: {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
