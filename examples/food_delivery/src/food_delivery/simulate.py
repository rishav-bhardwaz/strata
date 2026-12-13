"""Publish one evening of a food-delivery platform through strata's producer SDK.

    python -m food_delivery.simulate --landing .landing

Three producers publish independently, the way separate services would:
the catalog sends restaurants, the order service sends status changes in
15-minute batches, and the rider app sends GPS pings. A few things go wrong
on purpose, so the warehouse has something to catch:

- one order has a negative amount: rejected at publish, never landed;
- one batch is delivered twice: loaded once.
"""

from __future__ import annotations

import argparse
import datetime as dt
import random
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from food_delivery.contracts import OrderEventV1, RestaurantV1, RiderPingV1
from strata.sdk import LandingSink, Producer, Publisher
from strata.storage.base import Storage
from strata.storage.local import LocalStorage

CITIES = {"Pune": (18.52, 73.85), "Bengaluru": (12.97, 77.59), "Delhi": (28.61, 77.21)}
CUISINES = {
    "North Indian": ["Paneer Tikka", "Dal Makhani", "Butter Naan", "Chole Bhature"],
    "South Indian": ["Masala Dosa", "Idli Vada", "Filter Coffee", "Pongal"],
    "Chinese": ["Hakka Noodles", "Veg Manchurian", "Chilli Paneer", "Fried Rice"],
    "Biryani": ["Chicken Biryani", "Veg Biryani", "Raita", "Mirchi Ka Salan"],
}
CANCEL_REASONS = ["restaurant_closed", "customer_changed_mind", "no_rider_available"]
EVENING = dt.datetime(2026, 12, 13, 18, 0, tzinfo=dt.UTC)


@dataclass(frozen=True)
class Summary:
    restaurants: int
    order_events: int
    pings: int
    rejected: int


def _restaurants(rng: random.Random) -> list[dict[str, Any]]:
    rows = []
    for city in CITIES:
        for n in range(4):
            cuisine = rng.choice(list(CUISINES))
            rows.append(
                {
                    "restaurant_id": f"R-{city[:3].upper()}-{n}",
                    "name": f"{rng.choice(['Spice', 'Tadka', 'Wok', 'Dum'])} {city} {n}",
                    "city": city,
                    "cuisine": cuisine,
                    "rating": round(rng.uniform(3.4, 4.8), 1),
                    "updated_at": EVENING - dt.timedelta(days=1),
                }
            )
    return rows


def _order_lifecycle(
    rng: random.Random, n: int, restaurant: dict[str, Any]
) -> Iterator[dict[str, Any]]:
    placed = EVENING + dt.timedelta(minutes=rng.uniform(0, 240))
    base = {
        "order_id": f"O-{n:04d}",
        "restaurant_id": restaurant["restaurant_id"],
        "customer_id": f"C-{rng.randint(1, 120):03d}",
        "city": restaurant["city"],
        "amount_inr": float(rng.choice([149, 249, 349, 499, 699, 899])),
        "items": rng.sample(CUISINES[restaurant["cuisine"]], k=rng.randint(1, 3)),
    }
    yield {**base, "status": "PLACED", "status_at": placed}
    if rng.random() < 0.08:  # cancelled before the restaurant accepts
        reason = rng.choice(CANCEL_REASONS)
        cancelled = placed + dt.timedelta(minutes=rng.uniform(1, 6))
        yield {**base, "status": "CANCELLED", "status_at": cancelled, "cancel_reason": reason}
        return
    accepted = placed + dt.timedelta(minutes=rng.uniform(1, 4))
    rider = f"RD-{restaurant['city'][:3].upper()}-{rng.randint(1, 6)}"
    picked = accepted + dt.timedelta(minutes=rng.uniform(10, 25))
    delivered = picked + dt.timedelta(minutes=rng.uniform(8, 30))
    yield {**base, "status": "ACCEPTED", "status_at": accepted}
    yield {**base, "status": "PICKED_UP", "status_at": picked, "rider_id": rider}
    yield {**base, "status": "DELIVERED", "status_at": delivered, "rider_id": rider}


def _pings(rng: random.Random, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A ping every two minutes between pickup and delivery."""
    by_order: dict[str, dict[str, dict[str, Any]]] = {}
    for event in events:
        by_order.setdefault(event["order_id"], {})[event["status"]] = event
    pings = []
    for order_id, states in by_order.items():
        if "DELIVERED" not in states:
            continue
        start, end = states["PICKED_UP"]["status_at"], states["DELIVERED"]["status_at"]
        lat, lon = CITIES[states["PLACED"]["city"]]
        at = start
        while at <= end:
            lat, lon = lat + rng.uniform(-0.002, 0.002), lon + rng.uniform(-0.002, 0.002)
            rider = states["DELIVERED"]["rider_id"]
            pings.append(
                {"rider_id": rider, "pinged_at": at, "lat": lat, "lon": lon, "order_id": order_id}
            )
            at += dt.timedelta(minutes=2)
    return pings


def simulate(storage: Storage, orders: int = 300, seed: int = 7) -> Summary:
    rng = random.Random(seed)
    sink = LandingSink(storage)
    catalog = Publisher(sink, Producer("catalog-service", "2.3.1"))
    order_service = Publisher(sink, Producer("order-service", "4.2.0"))
    rider_app = Publisher(sink, Producer("rider-app", "7.0.4"))

    restaurants = _restaurants(rng)
    catalog.publish(RestaurantV1, restaurants, partition={"snapshot": "daily"})

    events = [e for n in range(orders) for e in _order_lifecycle(rng, n, rng.choice(restaurants))]
    events.append({**events[0], "order_id": "O-BAD", "amount_inr": -50.0})  # a buggy client
    events.sort(key=lambda e: e["status_at"])

    published = rejected = 0
    windows: dict[dt.datetime, list[dict[str, Any]]] = {}
    for event in events:
        at = event["status_at"]
        window = at.replace(minute=at.minute - at.minute % 15, second=0, microsecond=0)
        windows.setdefault(window, []).append(event)
    for window, batch in sorted(windows.items()):
        report = order_service.publish(
            OrderEventV1, batch, partition={"window": window.strftime("%H%M")}
        )
        published += report.accepted
        rejected += report.rejected
    first_window = min(windows)  # the network blipped and the service retried a batch
    order_service.publish(
        OrderEventV1, windows[first_window], partition={"window": first_window.strftime("%H%M")}
    )

    pings = _pings(rng, events)
    for start in range(0, len(pings), 500):
        rider_app.publish(RiderPingV1, pings[start : start + 500], partition={"stream": "gps"})

    return Summary(len(restaurants), published, len(pings), rejected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=Path(".landing"))
    parser.add_argument("--orders", type=int, default=300)
    args = parser.parse_args()
    summary = simulate(LocalStorage(args.landing), orders=args.orders)
    print(
        f"published {summary.restaurants} restaurants, {summary.order_events} order events, "
        f"{summary.pings} rider pings; {summary.rejected} rejected at publish"
    )


if __name__ == "__main__":
    main()
