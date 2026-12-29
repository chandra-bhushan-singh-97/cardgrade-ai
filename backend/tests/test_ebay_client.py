import base64

import httpx
import pytest

from app.reference_search.ebay_client import (
    EbayAPIError,
    EbayClient,
    EbayConfig,
    EbayConfigurationError,
)


def _client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return EbayClient(EbayConfig("client", "secret"), http_client=http_client)


def test_missing_credentials_is_clear(monkeypatch):
    monkeypatch.delenv("EBAY_CLIENT_ID", raising=False)
    monkeypatch.delenv("EBAY_CLIENT_SECRET", raising=False)
    with pytest.raises(EbayConfigurationError, match="EBAY_CLIENT_ID, EBAY_CLIENT_SECRET"):
        EbayConfig.from_env()


def test_keyword_search_authenticates_caches_and_normalizes():
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path.endswith("/oauth2/token"):
            assert request.headers["Authorization"] == "Basic " + base64.b64encode(b"client:secret").decode()
            return httpx.Response(200, json={"access_token": "token", "expires_in": 3600})
        return httpx.Response(200, json={"itemSummaries": [{
            "title": "Card", "itemId": "v1|123|0", "itemWebUrl": "https://www.ebay.com/itm/123",
            "image": {"imageUrl": "https://i.ebayimg.com/image.jpg"},
            "price": {"value": "12.50", "currency": "USD"}, "condition": "Ungraded",
        }]})

    client = _client(handler)
    result = client.search_keyword("test card")
    again = client.search_keyword("test card")
    assert result == [{"title": "Card", "item_id": "v1|123|0", "url": "https://www.ebay.com/itm/123",
                       "image_url": "https://i.ebayimg.com/image.jpg", "price": "12.50",
                       "currency": "USD", "condition": "Ungraded"}]
    assert again == result
    assert sum(r.url.path.endswith("/oauth2/token") for r in calls) == 1
    search = next(r for r in calls if r.url.path.endswith("/search"))
    assert search.headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_US"


def test_image_search_sends_bytes_to_official_browse_endpoint():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path.endswith("/oauth2/token"):
            return httpx.Response(200, json={"access_token": "token", "expires_in": 3600})
        return httpx.Response(200, json={"itemSummaries": [{"title": "Match", "price": {"value": "4", "currency": "USD"}}]})

    client = _client(handler)
    results = client.search_image(b"fake image", content_type="image/png")
    req = next(r for r in seen if r.url.path.endswith("search_by_image"))
    assert req.method == "POST"
    assert req.content == b"fake image"
    assert req.headers["Content-Type"] == "image/png"
    assert results[0]["title"] == "Match"
    assert results[0]["image_url"] is None


def test_api_errors_are_wrapped():
    def handler(request):
        return httpx.Response(401, json={"errors": []})

    client = _client(handler)
    with pytest.raises(EbayAPIError, match="authenticate"):
        client.search_keyword("card")


def test_empty_image_is_rejected():
    client = _client(lambda request: httpx.Response(200, json={}))
    with pytest.raises(ValueError, match="image must not be empty"):
        client.search_image(b"")
