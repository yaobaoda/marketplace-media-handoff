from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class AssetState(StrEnum):
    UPLOADING = "uploading"
    READY = "ready"


@dataclass(frozen=True)
class OrderHandoff:
    order_id: str
    asset_state: AssetState
    buyer_revision: int
    ready_for_handoff: bool
    object_key: str | None = None


@dataclass
class OrderRecord:
    order_id: str
    seller_id: str
    upload_id: str
    object_key: str
    asset_state: AssetState = AssetState.UPLOADING
    buyer_revision: int = 0


class HandoffLedger:
    def __init__(self) -> None:
        self._orders: dict[str, OrderRecord] = {}

    def begin(self, order: OrderRecord) -> None:
        self._orders[order.order_id] = order

    def get(self, order_id: str) -> OrderRecord:
        return self._orders[order_id]

    def mark_asset_ready(self, order_id: str) -> OrderHandoff:
        self.get(order_id).asset_state = AssetState.READY
        return self.status(order_id)

    def apply_buyer_update(self, order_id: str, revision: int) -> OrderHandoff:
        order = self.get(order_id)
        order.buyer_revision = max(order.buyer_revision, revision)
        return self.status(order_id)

    def status(self, order_id: str) -> OrderHandoff:
        order = self.get(order_id)
        ready = order.asset_state == AssetState.READY and order.buyer_revision > 0
        return OrderHandoff(
            order_id=order.order_id,
            asset_state=order.asset_state,
            buyer_revision=order.buyer_revision,
            ready_for_handoff=ready,
            object_key=order.object_key if ready else None,
        )

    def incomplete_upload_ids(self) -> list[str]:
        return [
            order.upload_id
            for order in self._orders.values()
            if order.asset_state == AssetState.UPLOADING
        ]
