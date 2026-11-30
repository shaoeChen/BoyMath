"""端點探測的測試：用 MockTransport 假裝四個端點的回應，不碰真的網路。"""

import httpx
import pytest

from app.agent import providers


@pytest.fixture(autouse=True)
def _no_pinned_endpoint(monkeypatch):
    """測試不該被本機 .env 的 GLM_BASE_URL 影響。"""
    monkeypatch.delenv("GLM_BASE_URL", raising=False)


def make_transport(statuses: dict[str, int], *, boom: str = "") -> tuple[httpx.MockTransport, list]:
    """依 URL 片段回傳指定狀態碼，並記下每個請求。"""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        url = str(request.url)
        if boom and boom in url:
            raise httpx.ConnectError("boom", request=request)
        for fragment, status in statuses.items():
            if fragment in url:
                return httpx.Response(status, json={"ok": status == 200})
        return httpx.Response(404, json={"error": "unknown endpoint"})

    return httpx.MockTransport(handler), seen


async def test_picks_the_first_endpoint_that_answers(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    first = providers.ENDPOINTS[0]
    transport, seen = make_transport({first.base_url: 200})

    endpoint = await providers.EndpointResolver().resolve(transport=transport)

    assert endpoint == first
    assert [str(request.url) for request in seen] == [f"{first.base_url}/chat/completions"]
    assert seen[0].headers["Authorization"] == "Bearer test-key"


async def test_moves_to_the_next_endpoint_when_one_is_rejected(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    first, second = providers.ENDPOINTS[:2]
    transport, seen = make_transport({first.base_url: 429, second.base_url: 200})

    endpoint = await providers.EndpointResolver().resolve(transport=transport)

    assert endpoint == second
    assert len(seen) == 2


async def test_returns_none_when_no_endpoint_answers(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    transport, seen = make_transport({endpoint.base_url: 429 for endpoint in providers.ENDPOINTS})
    resolver = providers.EndpointResolver()

    assert await resolver.resolve(transport=transport) is None
    assert len(seen) == len(providers.ENDPOINTS)

    assert await resolver.resolve(transport=transport) is None
    assert len(seen) == 2 * len(providers.ENDPOINTS)


async def test_caches_the_working_endpoint(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    transport, seen = make_transport({providers.ENDPOINTS[0].base_url: 200})
    resolver = providers.EndpointResolver()

    await resolver.resolve(transport=transport)
    await resolver.resolve(transport=transport)

    assert len(seen) == 1


async def test_glm_base_url_label_skips_probing(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    monkeypatch.setenv("GLM_BASE_URL", "cn")
    transport, seen = make_transport({})

    endpoint = await providers.EndpointResolver().resolve(transport=transport)

    assert endpoint is not None
    assert endpoint.label == "cn"
    assert seen == []


async def test_glm_base_url_accepts_a_full_url(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    target = next(endpoint for endpoint in providers.ENDPOINTS if endpoint.label == "coding-cn")
    monkeypatch.setenv("GLM_BASE_URL", f"{target.base_url}/")

    endpoint = await providers.EndpointResolver().resolve()

    assert endpoint == target


async def test_without_a_key_there_is_nothing_to_probe(monkeypatch):
    monkeypatch.delenv("GLM_API_KEY", raising=False)
    transport, seen = make_transport({})

    assert await providers.EndpointResolver().resolve(transport=transport) is None
    assert seen == []


async def test_network_errors_do_not_stop_the_probe(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    first, second = providers.ENDPOINTS[:2]
    transport, _ = make_transport({second.base_url: 200}, boom=first.base_url)

    endpoint = await providers.EndpointResolver().resolve(transport=transport)

    assert endpoint == second


def test_api_key_is_empty_when_unset(monkeypatch):
    monkeypatch.delenv("GLM_API_KEY", raising=False)

    assert providers.api_key() == ""


async def test_probe_body_uses_the_cheapest_request(monkeypatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")
    transport, seen = make_transport({providers.ENDPOINTS[0].base_url: 200})

    await providers.EndpointResolver().resolve(transport=transport)

    body = seen[0].content.decode()
    assert '"max_tokens":1' in body.replace(" ", "")
    assert "glm-5.3-flash" in body
