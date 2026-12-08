"""
Client HTTP léger pour l'API REST Metabase
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_TIMEOUT_SEC = 90


# Client HTTP Metabase
class MetabaseClient:
    """Client HTTP léger pour l'API REST Metabase"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.session_id: str | None = None

    def request(self, method: str, path: str, data: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        headers = {"Content-Type": "application/json"}
        if self.session_id:
            headers["X-Metabase-Session"] = self.session_id

        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Erreur API Metabase {method} {path} ({exc.code}): {err_body}"
            ) from exc


def wait_for_metabase(base_url: str, timeout_sec: int = DEFAULT_TIMEOUT_SEC) -> None:
    """Attend que le serveur Metabase réponde sur /api/health"""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/health", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("status") == "ok":
                    return
        except Exception:
            pass
        time.sleep(2)
    raise TimeoutError("Metabase n'a pas démarré dans le délai imparti.")


def authenticate(client: MetabaseClient, email: str, password: str) -> None:
    """Effectue le setup initial si nécessaire ou ouvre une session administrateur"""
    props = client.request("GET", "/api/session/properties")
    has_setup = props.get("has-user-setup", False)
    setup_token = props.get("setup-token")

    if not has_setup and setup_token:
        res = client.request(
            "POST",
            "/api/setup",
            {
                "token": setup_token,
                "user": {
                    "email": email,
                    "password": password,
                    "first_name": "Admin",
                    "last_name": "BI",
                },
                "prefs": {
                    "site_name": "Analytics BI",
                    "site_locale": "fr",
                    "allow_tracking": False,
                },
            },
        )
        client.session_id = res["id"]
        return

    res = client.request("POST", "/api/session", {"username": email, "password": password})
    client.session_id = res["id"]
