"""Three contracts, three shapes of data a warehouse usually sees.

- `food.restaurant`  a dimension: the current state of a thing, re-sent on change.
- `food.order_event` an event stream: one row per status change of an order.
- `food.rider_ping`  high-volume telemetry: small rows, many of them.
"""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import Field

from strata.contracts import Contract, ContractSpec

OrderStatus = Literal["PLACED", "ACCEPTED", "PICKED_UP", "DELIVERED", "CANCELLED"]


class RestaurantV1(Contract):
    spec = ContractSpec(
        name="food.restaurant",
        version=1,
        key=("restaurant_id",),
        event_time="updated_at",
        owner="catalog-service",
        description="A restaurant as the catalog sees it; re-published when it changes.",
        volatile=("rating",),
    )

    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float = Field(ge=0, le=5)
    is_open: bool = True
    updated_at: dt.datetime


class OrderEventV1(Contract):
    spec = ContractSpec(
        name="food.order_event",
        version=1,
        key=("order_id", "status"),
        event_time="status_at",
        owner="order-service",
        description="An order moved to a new status. One order produces several events.",
    )

    order_id: str
    restaurant_id: str
    customer_id: str
    city: str
    status: OrderStatus
    status_at: dt.datetime
    amount_inr: float = Field(ge=0)
    items: list[str] = []
    rider_id: str | None = None
    cancel_reason: str | None = None


class RiderPingV1(Contract):
    spec = ContractSpec(
        name="food.rider_ping",
        version=1,
        key=("rider_id", "pinged_at"),
        event_time="pinged_at",
        owner="rider-app",
        description="A rider's GPS position.",
    )

    rider_id: str
    pinged_at: dt.datetime
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    order_id: str | None = None


CONTRACTS = (RestaurantV1, OrderEventV1, RiderPingV1)
