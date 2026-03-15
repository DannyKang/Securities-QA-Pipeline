"""Agent tool – RDB query (Source of Truth)."""

from __future__ import annotations

from typing import Any


def query_rdb(
    rdb_client: Any,
    ksd_fund_code: str,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    """Query RDB for ETF master data by ksd_fund_code.

    Returns product info, and optionally holdings/performance/distributions.
    """
    product = rdb_client.get_product_by_code(ksd_fund_code)
    if not product:
        return {"error": f"Product not found: {ksd_fund_code}"}

    result: dict[str, Any] = {"product": product}

    if fields:
        for field in fields:
            if field == "holdings":
                result["holdings"] = rdb_client.get_holdings(ksd_fund_code)
            elif field == "performance":
                result["performance"] = rdb_client.get_performance(ksd_fund_code)
            elif field == "daily_price":
                result["daily_price"] = rdb_client.get_daily_price(ksd_fund_code)
            elif field == "distributions":
                result["distributions"] = rdb_client.get_distributions(ksd_fund_code)

    return result
