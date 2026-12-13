"""Questions a food-delivery team asks, answered from the raw tables strata loaded.

python -m food_delivery.report duckdb:///$PWD/food.duckdb
"""

from __future__ import annotations

import sys

from strata.engine import connect

QUERIES: dict[str, tuple[str, str]] = {
    "Orders by city": (
        "city orders delivered cancelled revenue_inr",
        """
        WITH latest AS (
            SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY status_at DESC) AS rn
            FROM raw.food__order_event_v1
        )
        SELECT city,
               count(*)                                          AS orders,
               count(*) FILTER (WHERE status = 'DELIVERED')      AS delivered,
               count(*) FILTER (WHERE status = 'CANCELLED')      AS cancelled,
               sum(amount_inr) FILTER (WHERE status = 'DELIVERED') AS revenue_inr
        FROM latest WHERE rn = 1
        GROUP BY city ORDER BY revenue_inr DESC
    """,
    ),
    "Delivery time, minutes (placed to delivered)": (
        "city p50 p90",
        """
        SELECT city,
               round(quantile_cont(mins, 0.5), 1)  AS p50,
               round(quantile_cont(mins, 0.9), 1)  AS p90
        FROM (
            SELECT city, order_id,
                   date_diff('second', min(status_at) FILTER (WHERE status = 'PLACED'),
                                       max(status_at) FILTER (WHERE status = 'DELIVERED')) / 60.0
                   AS mins
            FROM raw.food__order_event_v1
            GROUP BY city, order_id
        )
        WHERE mins IS NOT NULL
        GROUP BY city ORDER BY p50
    """,
    ),
    "Top restaurants by delivered revenue": (
        "restaurant cuisine rating orders revenue_inr",
        """
        SELECT r.name, r.cuisine, r.rating, count(*) AS orders, sum(o.amount_inr) AS revenue_inr
        FROM raw.food__order_event_v1 o
        JOIN raw.food__restaurant_v1 r USING (restaurant_id)
        WHERE o.status = 'DELIVERED'
        GROUP BY ALL ORDER BY revenue_inr DESC LIMIT 5
    """,
    ),
    "Cancellation reasons": (
        "reason orders",
        """
        SELECT cancel_reason, count(*) AS orders
        FROM raw.food__order_event_v1 WHERE status = 'CANCELLED'
        GROUP BY 1 ORDER BY 2 DESC
    """,
    ),
    "Rider tracking coverage": (
        "riders pings orders_tracked",
        """
        SELECT count(DISTINCT rider_id) AS riders, count(*) AS pings,
               count(DISTINCT order_id) AS orders_tracked
        FROM raw.food__rider_ping_v1
    """,
    ),
}


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "duckdb:///food.duckdb"
    with connect(url) as warehouse:
        for title, (header, sql) in QUERIES.items():
            print(f"\n{title}")
            for row in [header.split(), *warehouse.query(sql)]:
                print("  " + "".join(f"{value!s:<22}" for value in row).rstrip())


if __name__ == "__main__":
    main()
