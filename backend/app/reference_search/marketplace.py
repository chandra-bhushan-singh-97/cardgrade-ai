"""Provider boundary for marketplace reference searches."""

from __future__ import annotations

from typing import Any, Protocol

from app.reference_search.ebay_client import EbayClient


class MarketplaceProvider(Protocol):
    """Operations used by the assessment engine, independent of a vendor."""

    def search_keyword(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]: ...
    def search_image(self, image: bytes, *, content_type: str = "image/jpeg", limit: int = 20) -> list[dict[str, Any]]: ...
    def get_item(self, item_id: str) -> dict[str, Any]: ...
    def fetch_listing_image(self, image_url: str) -> bytes: ...
    def close(self) -> None: ...


class EbayMarketplaceProvider:
    """Official eBay Browse API provider; another provider can implement the protocol."""

    def __init__(self):
        self.client = EbayClient()

    def __enter__(self) -> "EbayMarketplaceProvider":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.client.close()

    def search_keyword(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        return self.client.search_keyword(query, limit=limit)

    def search_image(self, image: bytes, *, content_type: str = "image/jpeg", limit: int = 20) -> list[dict[str, Any]]:
        return self.client.search_image(image, content_type=content_type, limit=limit)

    def get_item(self, item_id: str) -> dict[str, Any]:
        return self.client.get_item(item_id)

    def fetch_listing_image(self, image_url: str) -> bytes:
        return self.client.fetch_listing_image(image_url)
