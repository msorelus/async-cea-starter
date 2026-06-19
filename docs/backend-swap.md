# Swapping the Backend

The Async CEA Starter ships with an inline **stub backend** that simulates a long-running agent using `asyncio.sleep()`.  Replace it with your real agent by following the steps below.

## The Seam

All backend logic lives in `python/backends.py`.  The Teams surface (`agent.py`) imports **only** the `AIBackend` protocol — it never touches concrete backend classes.  This means you can swap backends with zero changes to the rest of the codebase.

```python
class AIBackend(Protocol):
    """Produce the assistant reply for a single user turn."""
    async def respond(self, conversation_key: str, user_text: str) -> str: ...
```

## Steps

1. **Create your backend class** — implement the `AIBackend` protocol:

   ```python
   class MyBackend:
       async def respond(self, conversation_key: str, user_text: str) -> str:
           # Call your real agent, inference endpoint, or orchestration pipeline.
           result = await my_long_running_call(user_text)
           return result
   ```

2. **Update `create_backend()`** in `backends.py`:

   ```python
   def create_backend(cfg: AppConfig) -> AIBackend:
       # Return your backend instead of (or alongside) StubBackend.
       return MyBackend(...)
   ```

3. **Add dependencies** — if your backend needs additional packages, add them to `python/requirements.txt`.

4. **Redeploy** — run `scripts/deploy.sh` to push the updated code.

## Environment Variables

Add any configuration your backend needs to:

- `.env` (local development)
- `infra/main.bicep` → `botAppSettings` array (production App Service settings)
- `infra/main.bicepparam` (parameter values)

## What Stays the Same

Everything else — the ack, the proactive delivery, the Teams/M365 Copilot surfaces, the Bicep infrastructure, the manifest — stays exactly the same.  The `StubBackend` proves the async/proactive pattern works; your backend plugs into that proven path.

## Worked Example: An HTTP Backend (Any Cloud)

The kit ships a complete, ready-to-copy backend at [`examples/http_backend.py`](../examples/http_backend.py).  It calls any HTTP(S) endpoint that returns JSON, so the **same async/proactive delivery works regardless of where the model runs** — Azure AI Foundry, an Azure Machine Learning online endpoint, a self-hosted model server, or a third-party cloud such as AWS or Google Cloud.

To adopt it:

1. Copy the file next to the app code:

   ```bash
   cp examples/http_backend.py python/http_backend.py
   ```

   (`examples/` is kept out of the deployed zip, which packages only `python/` — so copying it in is the intentional opt-in.)

2. Point `create_backend()` in `python/backends.py` at it:

   ```python
   def create_backend(cfg: AppConfig) -> AIBackend:
       from http_backend import create_http_backend
       return create_http_backend()
   ```

3. Add its configuration as App Service settings (and to `.env` locally):

   | Setting | Required | Meaning |
   |---------|----------|---------|
   | `BACKEND_URL` | yes | Full URL of the POST endpoint |
   | `BACKEND_API_KEY` | no | Bearer token — source from Key Vault in production |
   | `BACKEND_TIMEOUT_S` | no | Per-request timeout in seconds (default 120) |

4. Redeploy with `scripts/deploy.sh`.

The example depends only on `aiohttp` (already a kit dependency), handles timeouts and HTTP errors, and adapts a few common JSON response shapes in `_extract_answer()` — change that one function to match your endpoint's payload.

## Cross-Cloud Credentials

Keep credentials out of code when your backend lives on another cloud:

- **Static API keys** (third-party or cross-cloud endpoints): store the key in Azure Key Vault and surface it to App Service as a Key Vault reference — exactly how the bot secret is handled. The app reads it from an environment variable; the value never lands in source or app settings.
- **Keyless / federated**: where the target supports OpenID Connect, prefer workload identity federation so no long-lived secret exists.

See [security.md](security.md#cross-cloud-credential-handling) for details.

## Next Steps

- Review the [architecture](architecture.md) to understand the async/proactive flow
- Review the [operations guide](operations.md) — note the single-instance scaling caveat before high-volume production
- See [troubleshooting](troubleshooting.md) if your backend call fails
