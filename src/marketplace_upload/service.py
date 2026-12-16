from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from .infrai_storage import InfraiError, InfraiStorage
from .order_handoff import (
    HandoffLedger,
    OrderHandoff,
    OrderRecord,
)
from .schemas import (
    BuyerUpdateRequest,
    CompleteUploadRequest,
    PartUploadTarget,
    SellerAssetRequest,
    UploadTicket,
)

BUCKET = os.environ.get("MARKETPLACE_MEDIA_BUCKET", "marketplace-media")
ledger = HandoffLedger()
infrai: InfraiStorage | None = None


def storage() -> InfraiStorage:
    if infrai is None:
        raise RuntimeError("storage client is not initialized")
    return infrai


@asynccontextmanager
async def lifespan(_: FastAPI):
    global infrai
    infrai = InfraiStorage()
    infrai.create_bucket(BUCKET)
    try:
        yield
    finally:
        for upload_id in ledger.incomplete_upload_ids():
            try:
                infrai.abort_multipart(upload_id)
            except InfraiError:
                pass
        infrai.close()
        infrai = None


app = FastAPI(title="Marketplace media handoff", lifespan=lifespan)


@app.exception_handler(InfraiError)
async def infrai_rejection(_, exc: InfraiError):
    from fastapi.responses import JSONResponse

    client_status = exc.status_code if 400 <= exc.status_code < 500 else 502
    return JSONResponse(status_code=client_status, content={"code": exc.code, "detail": exc.detail})


def object_key(asset: SellerAssetRequest) -> str:
    clean_name = re.sub(r"[^A-Za-z0-9._-]+", "-", asset.filename).strip("-")
    if not clean_name:
        raise HTTPException(status_code=422, detail="filename needs a visible character")
    return f"orders/{asset.order_id}/seller/{asset.seller_id}/{clean_name}"


@app.post("/orders/{order_id}/seller-asset", response_model=UploadTicket, status_code=201)
def start_seller_asset(order_id: str, asset: SellerAssetRequest) -> UploadTicket:
    if order_id != asset.order_id:
        raise HTTPException(status_code=409, detail="path and body order IDs differ")
    key = object_key(asset)
    created = storage().create_multipart(BUCKET, key, asset.content_type)
    ledger.begin(OrderRecord(order_id, asset.seller_id, created["upload_id"], key))
    return UploadTicket(order_id=order_id, **created)


@app.post("/orders/{order_id}/parts/{part_number}", response_model=PartUploadTarget)
def sign_part(order_id: str, part_number: int) -> PartUploadTarget:
    order = ledger.get(order_id)
    signed = storage().presign_part(order.upload_id, part_number)
    return PartUploadTarget(part_number=part_number, url=signed["url"])


@app.post("/orders/{order_id}/complete", response_model=OrderHandoff)
def complete_asset(order_id: str, request: CompleteUploadRequest) -> OrderHandoff:
    order = ledger.get(order_id)
    storage().complete_multipart(order.upload_id, [part.model_dump() for part in request.parts])
    return ledger.mark_asset_ready(order_id)


@app.put("/orders/{order_id}/buyer-update", response_model=OrderHandoff)
def record_buyer_update(order_id: str, request: BuyerUpdateRequest) -> OrderHandoff:
    return ledger.apply_buyer_update(order_id, request.revision)


@app.get("/orders/{order_id}/handoff", response_model=OrderHandoff)
def handoff(order_id: str) -> OrderHandoff:
    return ledger.status(order_id)
