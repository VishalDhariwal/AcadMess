"""Live OAuth 2.1 + DCR + PKCE + MCP smoke verification against a running Acadmess URL."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
from urllib.parse import parse_qs, urlparse

import httpx


def _pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


def _parse_mcp_response(resp: httpx.Response) -> dict:
    ctype = resp.headers.get("content-type", "")
    if "text/event-stream" in ctype:
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                payload = line.removeprefix("data:").strip()
                if payload:
                    return json.loads(payload)
        raise RuntimeError(f"Empty SSE response: {resp.text!r}")
    return resp.json()


def verify_live_oauth(
    base_url: str,
    *,
    email: str | None = None,
    password: str | None = None,
    university: str | None = None,
    program: str | None = None,
    semester: int | None = None,
) -> None:
    """Verify OAuth discovery, DCR, and optional PKCE login + scoped MCP tools/call."""
    base = base_url.rstrip("/")
    verifier, challenge = _pkce_pair()

    with httpx.Client(base_url=base, timeout=20.0) as client:
        # 1. Protected Resource Metadata (RFC 9728)
        prm = client.get("/.well-known/oauth-protected-resource/mcp")
        prm.raise_for_status()
        prm_data = prm.json()
        print(f"[OK] PRM: authorization_servers={prm_data.get('authorization_servers')}")

        # 2. OAuth Authorization Server Metadata (RFC 8414)
        as_meta = client.get("/.well-known/oauth-authorization-server")
        as_meta.raise_for_status()
        meta = as_meta.json()
        assert "S256" in meta.get("code_challenge_methods_supported", []), (
            "PKCE S256 missing in metadata"
        )
        print(
            f"[OK] AS Metadata: issuer={meta.get('issuer')} "
            f"register={meta.get('registration_endpoint')}"
        )

        # 3. Unauthenticated /mcp/ returns 401 with resource_metadata challenge
        unauth = client.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert unauth.status_code == 401, f"Expected 401 on /mcp/, got {unauth.status_code}"
        www_auth = unauth.headers.get("www-authenticate", "")
        assert "resource_metadata=" in www_auth, f"Missing resource_metadata header: {www_auth}"
        print("[OK] /mcp/ enforces Bearer auth with RFC 9728 resource_metadata hint")

        # 4. Dynamic Client Registration
        redirect_uri = "https://chatgpt.com/connector/oauth/smoke-check"
        reg = client.post(
            "/register",
            json={
                "client_name": "Acadmess Smoke Check",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201, f"DCR failed ({reg.status_code}): {reg.text}"
        client_id = reg.json()["client_id"]
        print(f"[OK] DCR registered client_id={client_id}")

        # 5. /authorize -> /oauth/login
        auth_resp = client.get(
            "/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "smoke",
            },
            follow_redirects=False,
        )
        assert (
            auth_resp.status_code == 302
        ), f"Expected 302 from /authorize, got {auth_resp.status_code}"
        login_loc = auth_resp.headers["location"]
        tx_token = parse_qs(urlparse(login_loc).query)["tx"][0]
        login_page = client.get(login_loc)
        assert login_page.status_code == 200
        print("[OK] /authorize redirected to /oauth/login")

        if not email or not password:
            print("[DONE] Discovery + DCR + /authorize smoke check passed (no credentials passed).")
            return

        # 6. Complete student login + PKCE token exchange + MCP list_subjects
        form: dict[str, str] = {"tx": tx_token, "email": email, "password": password}
        if university:
            form["university"] = university
        if program:
            form["program"] = program
        if semester is not None:
            form["semester"] = str(semester)

        submit = client.post("/oauth/login", data=form, follow_redirects=False)
        assert submit.status_code == 303, f"Login failed ({submit.status_code}): {submit.text}"
        code = parse_qs(urlparse(submit.headers["location"]).query)["code"][0]

        tok = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": verifier,
            },
        )
        assert tok.status_code == 200, f"Token exchange failed ({tok.status_code}): {tok.text}"
        access_token = tok.json()["access_token"]
        print("[OK] PKCE token exchange succeeded")

        mcp_headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        init_resp = client.post(
            "/mcp/",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "smoke-check", "version": "1.0"},
                },
            },
        )
        init_resp.raise_for_status()
        if sid := init_resp.headers.get("mcp-session-id"):
            mcp_headers["mcp-session-id"] = sid
        client.post(
            "/mcp/",
            headers=mcp_headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        subjects_resp = client.post(
            "/mcp/",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "list_subjects", "arguments": {}},
            },
        )
        subjects_resp.raise_for_status()
        subjects = _parse_mcp_response(subjects_resp)["result"]["structuredContent"]["subjects"]
        codes = [s["code"] for s in subjects]
        print(f"[OK] MCP list_subjects returned {len(subjects)} subject(s): {codes}")

        rev = client.post(
            "/revoke",
            data={"token": access_token, "client_id": client_id, "client_secret": ""},
        )
        rev.raise_for_status()
        print("[OK] Token revoked cleanly")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify live Acadmess OAuth 2.1 + MCP server.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="Server base URL")
    parser.add_argument(
        "--email", default=None, help="Optional student email to test full login+MCP"
    )
    parser.add_argument("--password", default=None, help="Optional student password")
    parser.add_argument("--university", default=None)
    parser.add_argument("--program", default=None)
    parser.add_argument("--semester", type=int, default=None)
    args = parser.parse_args()
    verify_live_oauth(
        args.base_url,
        email=args.email,
        password=args.password,
        university=args.university,
        program=args.program,
        semester=args.semester,
    )


if __name__ == "__main__":
    main()
