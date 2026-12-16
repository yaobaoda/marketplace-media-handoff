from __future__ import annotations

import argparse
import mimetypes
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload one seller asset through the local service")
    parser.add_argument("file", type=Path)
    parser.add_argument("--order", required=True)
    parser.add_argument("--seller", required=True)
    parser.add_argument("--service", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    content_type = mimetypes.guess_type(args.file.name)[0] or "application/octet-stream"
    with httpx.Client(base_url=args.service, timeout=120.0) as client:
        ticket_response = client.post(
            f"/orders/{args.order}/seller-asset",
            json={
                "order_id": args.order,
                "seller_id": args.seller,
                "filename": args.file.name,
                "content_type": content_type,
                "size_bytes": args.file.stat().st_size,
            },
        )
        ticket_response.raise_for_status()
        ticket = ticket_response.json()
        part_size = ticket["part_size_min"]
        completed_parts: list[dict[str, object]] = []

        with args.file.open("rb") as source:
            part_number = 1
            while chunk := source.read(part_size):
                signed_response = client.post(f"/orders/{args.order}/parts/{part_number}")
                signed_response.raise_for_status()
                target = signed_response.json()
                upload = httpx.put(target["url"], content=chunk, timeout=120.0)
                upload.raise_for_status()
                completed_parts.append({"part_number": part_number, "etag": upload.headers["ETag"]})
                part_number += 1

        complete_response = client.post(
            f"/orders/{args.order}/complete",
            json={"parts": completed_parts},
        )
        complete_response.raise_for_status()
        print(complete_response.json())


if __name__ == "__main__":
    main()
