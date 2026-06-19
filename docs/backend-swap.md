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

## Next Steps

- Review the [architecture](architecture.md) to understand the async/proactive flow
- See [troubleshooting](troubleshooting.md) if your backend call fails
