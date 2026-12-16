from marketplace_upload.order_handoff import AssetState, HandoffLedger, OrderRecord


def test_handoff_waits_for_asset_and_buyer_revision() -> None:
    ledger = HandoffLedger()
    ledger.begin(OrderRecord("order-42", "seller-7", "upload-9", "orders/order-42/demo.mov"))

    after_upload = ledger.mark_asset_ready("order-42")
    assert after_upload.asset_state == AssetState.READY
    assert after_upload.ready_for_handoff is False
    assert after_upload.object_key is None

    after_buyer_update = ledger.apply_buyer_update("order-42", revision=3)
    assert after_buyer_update.ready_for_handoff is True
    assert after_buyer_update.buyer_revision == 3
    assert after_buyer_update.object_key == "orders/order-42/demo.mov"
