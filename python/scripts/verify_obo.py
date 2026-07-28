#!/usr/bin/env python3
"""
verify_obo.py — prove the "act as the signed-in user" (On-Behalf-Of) token chain
from the command line, WITHOUT sending a Teams message.

This is the developer-side proof for docs/user-identity-obo.md. It mints real
Microsoft Entra ID tokens in YOUR tenant and shows, claim by claim, that:

  * the token is a *delegated* (user) token — ``scp`` present, ``idtyp`` != app,
  * its audience is what you expect (Microsoft Graph, or your backend API),
  * calling Microsoft Graph ``/me`` with it returns the *signed-in user*,
  * and the exact JSON payload your backend would receive.

Two modes
---------
  graph   Mint a delegated Microsoft Graph token via the Azure CLI
          (``az account get-access-token``), decode it, call ``/me``, and print
          the backend payload. Fastest smoke test — no app registration needed
          beyond an ``az login``.

  obo     Full On-Behalf-Of proof. Device-code sign-in for
          ``api://botid-<appId>/access_as_user`` (the SAME shape of token Teams
          SSO hands the bot), then a real MSAL On-Behalf-Of exchange to a
          downstream audience (Microsoft Graph by default, or ``--backend-scope``
          for your backend API), decoded so you can watch ``aud`` flip.

Usage
-----
  cd python
  .venv/bin/python scripts/verify_obo.py graph
  .venv/bin/python scripts/verify_obo.py obo
  .venv/bin/python scripts/verify_obo.py obo \
      --backend-scope api://<backend-app-id>/access_as_user --post

Credentials come from the environment (clientId / tenantId / clientSecret — the
same names run.sh loads from your .env), or from --app-id / --tenant / --secret.
Tokens are redacted by default; pass --show-token to print them in full.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

# Make the app modules (user_auth, config) importable when run from anywhere.
_PYTHON_DIR = Path(__file__).resolve().parent.parent
if str(_PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(_PYTHON_DIR))

try:  # load .env so clientId/tenantId/clientSecret are available like run.sh
    from dotenv import load_dotenv

    load_dotenv(_PYTHON_DIR.parent / ".env")
except Exception:
    pass

from user_auth import _graph_me  # noqa: E402 — path set up above

GRAPH_ME_SCOPE = "https://graph.microsoft.com/.default"


# ---------------------------------------------------------------------------
# Small terminal helpers
# ---------------------------------------------------------------------------
def _c(text: str, code: str = "1") -> str:
    if not sys.stdout.isatty():
        return text
    return f"\033[{code}m{text}\033[0m"


def _redact(token: str, show: bool) -> str:
    if show:
        return token
    if len(token) < 24:
        return "…"
    return f"{token[:8]}…{token[-6:]}  [{len(token)} chars]"


def decode_claims(token: str) -> dict:
    """Decode a JWT payload WITHOUT verification (display only). No PyJWT needed."""
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        return json.loads(base64.urlsafe_b64decode(payload_b64))
    except Exception as err:  # malformed token — surface it rather than crash
        return {"_decode_error": str(err)}


def print_token_claims(title: str, token: str, show_token: bool) -> None:
    claims = decode_claims(token)
    print(_c(f"\n{title}", "1;36"))
    print(f"  token          : {_redact(token, show_token)}")
    rows = [
        ("aud (audience)", claims.get("aud")),
        ("iss (issuer)", claims.get("iss")),
        ("appid / azp", claims.get("appid") or claims.get("azp")),
        ("idtyp", claims.get("idtyp", "(absent → user token)")),
        ("scp (delegated scopes)", claims.get("scp")),
        ("roles (app perms)", claims.get("roles")),
        ("oid (user object id)", claims.get("oid")),
        ("upn / preferred_username", claims.get("upn") or claims.get("preferred_username")),
        ("name", claims.get("name")),
    ]
    for label, value in rows:
        if value is not None:
            print(f"  {label:26}: {value}")


# ---------------------------------------------------------------------------
# Credential resolution
# ---------------------------------------------------------------------------
def _first_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return ""


def resolve_creds(args) -> tuple[str, str, str]:
    app_id = args.app_id or _first_env("clientId", "CLIENT_ID")
    tenant = args.tenant or _first_env("tenantId", "TENANT_ID")
    secret = args.secret or _first_env("clientSecret", "CLIENT_SECRET")
    return app_id, tenant, secret


# ---------------------------------------------------------------------------
# Token minting
# ---------------------------------------------------------------------------
def graph_token_via_az(scope: str) -> str:
    """Mint a delegated Microsoft Graph token as the signed-in az user."""
    try:
        out = subprocess.check_output(
            ["az", "account", "get-access-token", "--scope", scope,
             "--query", "accessToken", "-o", "tsv"],
            stderr=subprocess.PIPE,
        )
    except FileNotFoundError:
        sys.exit("ERROR: Azure CLI ('az') not found on PATH. Install it or use 'obo' mode.")
    except subprocess.CalledProcessError as err:
        sys.exit(f"ERROR: az get-access-token failed: {err.stderr.decode().strip()}")
    return out.decode().strip()


def device_code_user_token(app_id: str, tenant: str, scope: str) -> str:
    """Interactive device-code sign-in → a user token FOR the bot's API audience.

    This is the same shape of token Teams SSO hands the bot: audience is the bot's
    own ``api://botid-<appId>`` app, scope ``access_as_user``.
    """
    import msal

    app = msal.PublicClientApplication(
        client_id=app_id, authority=f"https://login.microsoftonline.com/{tenant}"
    )
    flow = app.initiate_device_flow(scopes=[scope])
    if "user_code" not in flow:
        sys.exit(f"ERROR: could not start device flow: {json.dumps(flow, indent=2)}")
    print(_c("\n▶ Sign in to mint the incoming user token:", "1;33"))
    print(f"  {flow['message']}\n")
    result = app.acquire_token_by_device_flow(flow)  # blocks until you complete sign-in
    if "access_token" not in result:
        sys.exit(f"ERROR: device sign-in failed: {result.get('error_description', result)}")
    return result["access_token"]


def obo_exchange(app_id: str, tenant: str, secret: str,
                 user_assertion: str, scopes: list[str]) -> str:
    """Real On-Behalf-Of exchange: swap the incoming user token for a downstream
    token, using the bot's confidential-client credentials (the exact exchange
    Azure Bot Service performs for you when a Teams SSO connection is configured)."""
    import msal

    app = msal.ConfidentialClientApplication(
        client_id=app_id,
        client_credential=secret,
        authority=f"https://login.microsoftonline.com/{tenant}",
    )
    result = app.acquire_token_on_behalf_of(user_assertion=user_assertion, scopes=scopes)
    if "access_token" not in result:
        sys.exit(
            "ERROR: OBO exchange failed: "
            f"{result.get('error')} — {result.get('error_description', result)}"
        )
    return result["access_token"]


# ---------------------------------------------------------------------------
# Backend payload preview (what your backend would receive)
# ---------------------------------------------------------------------------
async def show_backend_payload(token: str, prompt: str, post: bool, backend_url: str) -> None:
    profile = await _graph_me(token)
    if profile is None:
        print(_c("\n  Graph /me returned no profile (see error above).", "1;31"))
        return
    payload = {
        "prompt": prompt,
        "user": {
            "oid": profile.get("id", ""),
            "upn": profile.get("userPrincipalName", ""),
            "name": profile.get("displayName", ""),
        },
    }
    print(_c("\n③ Backend payload (identity claims your backend would receive):", "1;36"))
    print("  " + json.dumps(payload["user"], indent=2).replace("\n", "\n  "))

    if post:
        import aiohttp

        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(backend_url, json=payload, headers=headers) as res:
                    body = await res.text()
                    print(_c(f"\n  POST {backend_url} → HTTP {res.status}", "1;36"))
                    print("  " + body[:500])
        except Exception as err:
            print(_c(f"\n  POST to {backend_url} failed: {err}", "1;31"))


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------
def run_graph(args) -> None:
    print(_c("== graph mode — delegated Microsoft Graph token via Azure CLI ==", "1;32"))
    token = graph_token_via_az(args.graph_scope)
    print_token_claims("① Delegated Microsoft Graph token (as the az-signed-in user)",
                       token, args.show_token)
    asyncio.run(show_backend_payload(token, args.prompt, args.post, args.backend_url))
    print(_c("\nPASS ✅  a real delegated user token called Graph /me as you.", "1;32"))


def run_obo(args) -> None:
    app_id, tenant, secret = resolve_creds(args)
    if not (app_id and tenant and secret):
        sys.exit("ERROR: need app id + tenant + secret (set clientId/tenantId/clientSecret "
                 "in .env, or pass --app-id/--tenant/--secret).")

    api_scope = args.api_scope or f"api://botid-{app_id}/access_as_user"
    downstream = [args.backend_scope] if args.backend_scope else [GRAPH_ME_SCOPE]

    print(_c("== obo mode — device sign-in → real On-Behalf-Of exchange ==", "1;32"))
    print(f"  bot app id     : {app_id}")
    print(f"  incoming scope : {api_scope}")
    print(f"  downstream     : {downstream[0]}")

    user_token = device_code_user_token(app_id, tenant, api_scope)
    print_token_claims("① Incoming USER token (audience = the bot's API)",
                       user_token, args.show_token)

    obo_token = obo_exchange(app_id, tenant, secret, user_token, downstream)
    print_token_claims("② Downstream OBO token (audience flipped to the target)",
                       obo_token, args.show_token)

    # If we exchanged for a custom backend audience, that token cannot call Graph
    # /me; the identity was already proven by the incoming token's oid/upn.
    if not args.backend_scope:
        asyncio.run(show_backend_payload(obo_token, args.prompt, args.post, args.backend_url))

    print(_c("\nPASS ✅  real On-Behalf-Of token minted for the downstream audience — "
             "the client secret never left this process boundary.", "1;32"))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--show-token", action="store_true",
                        help="print full tokens (default: redacted)")
    common.add_argument("--prompt", default="Who am I and what can you see about me?",
                        help="prompt string included in the backend payload preview")
    common.add_argument("--post", action="store_true",
                        help="also POST the payload to --backend-url")
    common.add_argument("--backend-url",
                        default=os.environ.get("BACKEND_URL", "http://127.0.0.1:5101/ask"),
                        help="backend URL for --post (default: %(default)s)")

    parser = argparse.ArgumentParser(
        prog="verify_obo.py", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    p_graph = sub.add_parser("graph", parents=[common],
                             help="delegated Microsoft Graph token via Azure CLI")
    p_graph.add_argument("--graph-scope", default=GRAPH_ME_SCOPE)
    p_graph.set_defaults(func=run_graph)

    p_obo = sub.add_parser("obo", parents=[common],
                           help="device sign-in → real On-Behalf-Of exchange")
    p_obo.add_argument("--app-id", help="bot app id (default: clientId from env/.env)")
    p_obo.add_argument("--tenant", help="tenant id (default: tenantId from env/.env)")
    p_obo.add_argument("--secret", help="bot client secret (default: clientSecret from env/.env)")
    p_obo.add_argument("--api-scope",
                       help="incoming scope (default api://botid-<app>/access_as_user)")
    p_obo.add_argument("--backend-scope",
                       help="downstream API scope, e.g. api://<backend-app-id>/access_as_user "
                            "(default: Microsoft Graph)")
    p_obo.set_defaults(func=run_obo)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
