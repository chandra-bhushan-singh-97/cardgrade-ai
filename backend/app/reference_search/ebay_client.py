"""Minimal client for eBay's OAuth and Browse APIs."""

from __future__ import annotations

import base64
import os
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlparse

import httpx


class EbayError(Exception):
    """Base exception for eBay API client failures."""


class EbayConfigurationError(EbayError):
    """Raised when required eBay credentials or settings are missing/invalid."""


class EbayAPIError(EbayError):
    """Raised when eBay returns an unsuccessful response or invalid payload."""


@dataclass(frozen=True)
class EbayConfig:
    client_id: str
    client_secret: str
    environment: str = "sandbox"
    marketplace_id: str = "EBAY_US"

    @classmethod
    def from_env(cls) -> "EbayConfig":
        client_id = os.getenv("EBAY_CLIENT_ID", "").strip()
        client_secret = os.getenv("EBAY_CLIENT_SECRET", "").strip()
        missing = [name for name, value in (("EBAY_CLIENT_ID", client_id), ("EBAY_CLIENT_SECRET", client_secret)) if not value]
        if missing:
            raise EbayConfigurationError("Missing eBay configuration: " + ", ".join(missing))
        environment = os.getenv("EBAY_ENVIRONMENT", "sandbox").strip().lower()
        if environment not in {"sandbox", "production"}:
            raise EbayConfigurationError("EBAY_ENVIRONMENT must be 'sandbox' or 'production'.")
        return cls(client_id, client_secret, environment, os.getenv("EBAY_MARKETPLACE_ID", "EBAY_US").strip() or "EBAY_US")

    @property
    def api_base_url(self) -> str:
        host = "api.sandbox.ebay.com" if self.environment == "sandbox" else "api.ebay.com"
        return f"https://{host}"

    @property
    def token_url(self) -> str:
        host = "api.sandbox.ebay.com" if self.environment == "sandbox" else "api.ebay.com"
        return f"https://{host}/identity/v1/oauth2/token"


class EbayClient:
    """OAuth client credentials and Browse API search client.

    Pass an httpx.Client to control transport in tests or application lifecycle.
    The caller owns and closes an injected client; otherwise this class owns it.
    """

    SCOPE = "https://api.ebay.com/oauth/api_scope"
    TOKEN_REFRESH_MARGIN_SECONDS = 60

    def __init__(self, config: EbayConfig | None = None, *, http_client: httpx.Client | None = None, timeout: float = 15.0):
        self.config = config or EbayConfig.from_env()
        self._http = http_client or httpx.Client(timeout=timeout)
        self._owns_http = http_client is None
        self._timeout = timeout
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._token_lock = threading.Lock()

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> "EbayClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _access_token(self) -> str:
        now = time.monotonic()
        if self._token and now < self._token_expires_at - self.TOKEN_REFRESH_MARGIN_SECONDS:
            return self._token
        with self._token_lock:
            now = time.monotonic()
            if self._token and now < self._token_expires_at - self.TOKEN_REFRESH_MARGIN_SECONDS:
                return self._token
            credentials = base64.b64encode(f"{self.config.client_id}:{self.config.client_secret}".encode()).decode()
            try:
                response = self._http.post(
                    self.config.token_url,
                    headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/x-www-form-urlencoded"},
                    data={"grant_type": "client_credentials", "scope": self.SCOPE},
                    timeout=self._timeout,
                )
                response.raise_for_status()
                payload = response.json()
                token = payload["access_token"]
                expires_in = float(payload["expires_in"])
                if not isinstance(token, str) or not token or expires_in <= 0:
                    raise ValueError("Invalid token response")
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                raise EbayAPIError("Unable to authenticate with eBay. Check credentials and API access.") from exc
            self._token = token
            self._token_expires_at = time.monotonic() + expires_in
            return token

    def search_keyword(self, query: str, *, limit: int = 20, filters: str | None = None) -> list[dict[str, Any]]:
        if not query or not query.strip():
            raise ValueError("query must not be empty")
        params: dict[str, Any] = {"q": query.strip(), "limit": limit}
        if filters:
            params["filter"] = filters
        return self._search("/buy/browse/v1/item_summary/search", params)

    def search_image(self, image: bytes, *, content_type: str = "image/jpeg", limit: int = 20) -> list[dict[str, Any]]:
        if not image:
            raise ValueError("image must not be empty")
        if content_type not in {"image/jpeg", "image/png", "image/gif"}:
            raise ValueError("eBay image search supports JPEG, PNG, or GIF images")
        try:
            response = self._http.post(
                f"{self.config.api_base_url}/buy/browse/v1/item_summary/search_by_image",
                headers={**self._browse_headers(), "Content-Type": content_type},
                params={"limit": limit},
                content=image,
                timeout=self._timeout,
                extensions={"timeout": {"write": self._timeout}},
            )
            response.raise_for_status()
            return self._normalize_response(response.json())
        except httpx.HTTPError as exc:
            raise EbayAPIError("eBay image search request failed.") from exc
        except (ValueError, TypeError) as exc:
            raise EbayAPIError("eBay image search returned an invalid response.") from exc

    def get_item(self, item_id: str) -> dict[str, Any]:
        """Fetch an item detail through the official Browse API."""
        try:
            response = self._http.get(
                f"{self.config.api_base_url}/buy/browse/v1/item/{quote(item_id, safe='')}",
                headers=self._browse_headers(), timeout=self._timeout,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Invalid item response")
            seller = payload.get("seller") or {}
            image = payload.get("image") or {}
            return {
                "description": payload.get("description"),
                "image_url": image.get("imageUrl"),
                "seller_feedback_percentage": seller.get("feedbackPercentage"),
                "seller_feedback_score": seller.get("feedbackScore"),
            }
        except httpx.HTTPError as exc:
            raise EbayAPIError("eBay item detail request failed.") from exc
        except (ValueError, TypeError) as exc:
            raise EbayAPIError("eBay item detail returned an invalid response.") from exc

    def fetch_listing_image(self, image_url: str) -> bytes:
        """Fetch an image URL returned by Browse, limited to eBay's image CDN."""
        host = (urlparse(image_url).hostname or "").lower()
        if host != "ebayimg.com" and not host.endswith(".ebayimg.com"):
            raise EbayAPIError("Listing image host is not an eBay image CDN.")
        try:
            response = self._http.get(image_url, timeout=self._timeout)
            response.raise_for_status()
            if not response.headers.get("content-type", "").startswith("image/"):
                raise EbayAPIError("Listing image response was not an image.")
            return response.content
        except httpx.HTTPError as exc:
            raise EbayAPIError("eBay listing image could not be fetched.") from exc

    def _browse_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token()}", "X-EBAY-C-MARKETPLACE-ID": self.config.marketplace_id}

    def _search(self, path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            response = self._http.get(
                f"{self.config.api_base_url}{path}", headers=self._browse_headers(), params=params, timeout=self._timeout
            )
            response.raise_for_status()
            return self._normalize_response(response.json())
        except httpx.HTTPError as exc:
            raise EbayAPIError("eBay keyword search request failed.") from exc
        except (ValueError, TypeError) as exc:
            raise EbayAPIError("eBay keyword search returned an invalid response.") from exc

    @staticmethod
    def _normalize_response(payload: Any) -> list[dict[str, Any]]:
        if not isinstance(payload, dict) or not isinstance(payload.get("itemSummaries", []), list):
            raise ValueError("Missing itemSummaries")
        results: list[dict[str, Any]] = []
        for item in payload.get("itemSummaries", []):
            if not isinstance(item, dict):
                continue
            price = item.get("price") or {}
            seller = item.get("seller") or {}
            image = item.get("image") or item.get("thumbnailImages") or [{}]
            if isinstance(image, list):
                image = image[0] if image else {}
            normalized = {
                "title": item.get("title"),
                "item_id": item.get("itemId"),
                "url": item.get("itemWebUrl"),
                "image_url": image.get("imageUrl") if isinstance(image, dict) else None,
                "price": price.get("value") if isinstance(price, dict) else None,
                "currency": price.get("currency") if isinstance(price, dict) else None,
                "condition": item.get("condition"),
            }
            if seller:
                normalized["seller_feedback_percentage"] = seller.get("feedbackPercentage")
                normalized["seller_feedback_score"] = seller.get("feedbackScore")
            results.append(normalized)
        return results
