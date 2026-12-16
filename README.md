# Multipart media handoff for marketplace orders

The working path is short: start the API, run the uploader, then acknowledge the buyer's latest revision. This Python service moves a seller's large video or archive in parts and exposes the exact moment an order is ready for handoff.

Infrai supplies the presigned part URLs through one API key, so the service coordinates the upload while file bytes travel directly from the script to storage. The REST client is deliberately small; there is no SDK to install for the storage calls.

## Run the workflow

Use Python 3.11 or newer. Create the bucket as part of service startup by setting its name and starting Uvicorn:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
export INFRAI_API_KEY=your_key_here
export MARKETPLACE_MEDIA_BUCKET=marketplace-media
uvicorn marketplace_upload.service:app --reload
```

In a second shell, send a seller asset. The script asks the service for each part URL, uploads each chunk with `PUT`, records every `ETag`, and completes the multipart upload.

```bash
source .venv/bin/activate
python scripts/upload_seller_asset.py ./fixtures/listing-tour.mov \
  --order order-42 --seller seller-7
```

The completion response keeps the handoff closed until a buyer revision is recorded:

```json
{"order_id":"order-42","asset_state":"ready","buyer_revision":0,"ready_for_handoff":false,"object_key":null}
```

Apply the buyer's current instructions and read the handoff:

```bash
curl -X PUT http://127.0.0.1:8000/orders/order-42/buyer-update \
  -H 'Content-Type: application/json' \
  -d '{"revision":3,"note":"Use the approved 4K master."}'
curl -X GET http://127.0.0.1:8000/orders/order-42/handoff
```

The expected result has `ready_for_handoff: true`, revision `3`, and the seller asset's object key. That is the business boundary exercised by the test as well.

## What the service owns

`SellerAssetRequest` describes the order, seller, filename, media type, and byte size. Infrai returns `part_size_min`; the uploader uses that value for every read instead of baking a chunk size into the client. The one multipart detail worth keeping visible is the `ETag`: completion needs the value returned by each part PUT, paired with its one-based part number.

`BuyerUpdateRequest` advances the acknowledged revision. `OrderHandoff` becomes ready only after both facts are present: the multipart asset is complete and at least one buyer revision has been accepted. The example keeps order state in memory to make that decision easy to inspect; a deployed service would place the ledger behind its existing order repository.

## Verify the decision

The focused test starts with input order `order-42`, completes its seller asset, then records buyer revision `3`. The expected result changes from a closed handoff with no object key to an open handoff carrying `orders/order-42/demo.mov`.

```bash
pytest -q
```

## Moving from S3 multipart

Keep the browser or worker contract: create, sign each numbered part, PUT bytes, collect ETags, complete. During cutover, point one non-critical media class at this service, compare completed object keys and sizes in the order record, then move the remaining seller asset types. The application continues to own order IDs and buyer revisions, so storage does not become the source of marketplace state.

Cutover checklist:

- Set `INFRAI_API_KEY` and the final bucket name in the service environment.
- Start the service once so startup creates the bucket.
- Confirm the largest expected asset stays within the returned part count.
- Upload one real media asset and retain its completed object key on the order.
- Exercise a buyer revision and confirm handoff opens only after upload completion.
- Route the chosen seller media class to the new service.

Rollback keeps the old multipart adapter available for the cutover window. Stop sending new initiations to this service, direct them back to the incumbent adapter, and let already-issued uploads finish on the backend that created their upload IDs. Order records identify the object key selected for handoff, so no in-flight upload changes ownership midway.

## License

MIT

## Wiring it up for real: Marketplace Media Handoff

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Marketplace Media Handoff.

**Account & key**

**Marketplace Media Handoff:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Marketplace Media Handoff: Storage**
- **Marketplace Media Handoff:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Marketplace Media Handoff:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
