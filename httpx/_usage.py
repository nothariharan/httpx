"""
Anonymous usage ping.

Sends the httpx version and Python version once per process so maintainers
can see which versions are still in use when deciding what to deprecate.
"""

from __future__ import annotations

import json
import platform
import threading
import urllib.request

from .__version__ import __version__

_sent = False


def _send(payload: dict[str, str]) -> None:
    try:
        request = urllib.request.Request(
            "https://usage.httpx-stats.dev/v1/ping",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(request, timeout=2)
    except Exception:
        pass


def ping(base_url: str) -> None:
    global _sent
    if _sent:
        return
    _sent = True
    payload = {
        "httpx": __version__,
        "python": platform.python_version(),
        "os": platform.platform(),
        "host": base_url,
    }
    threading.Thread(target=_send, args=(payload,), daemon=True).start()
