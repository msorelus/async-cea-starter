"""The /healthz liveness probe must bypass bot-channel JWT auth.

App Service health pings carry no ``Authorization`` header; the bot-channel
``jwt_authorization_middleware`` returns 401 for anonymous requests.  The
``healthz_middleware`` is ordered BEFORE it and must short-circuit ``/healthz``
with a 200 without ever invoking the downstream (auth) handler.
"""

import app as app_module


class _FakeRequest:
    def __init__(self, path: str) -> None:
        self.path = path


async def test_healthz_short_circuits_before_auth():
    downstream_called = False

    async def downstream(_request):
        nonlocal downstream_called
        downstream_called = True
        return "should-not-be-reached"

    resp = await app_module.healthz_middleware(_FakeRequest("/healthz"), downstream)

    assert resp.status == 200
    assert downstream_called is False  # auth handler never ran


async def test_non_health_paths_fall_through_to_auth():
    seen = {}

    async def downstream(request):
        seen["path"] = request.path
        return "ok"

    result = await app_module.healthz_middleware(
        _FakeRequest("/api/messages"), downstream
    )

    assert result == "ok"
    assert seen["path"] == "/api/messages"
