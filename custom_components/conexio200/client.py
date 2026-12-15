"""HTTP access to the conexio 200 web interface.

The conexio uses *legacy* HTTP digest auth (RFC 2069 style: realm + nonce, no
qop/opaque) and binds each nonce to the TCP connection it was issued on, so the
authenticated request must go back over the *same* connection that received the
401 challenge. Python's urllib opens a fresh connection for its auth retry, so
under rapid polling (the display stream) it keeps answering a stale nonce and
eventually fails with "digest auth failed". We therefore drive digest ourselves
over one short-lived connection per request (the same thing ``curl --digest``
does), which the box handles reliably.

Blocking (http.client) on purpose: it is always driven from an executor thread
(the coordinator, the camera, the buttons), never on the event loop.
"""

from __future__ import annotations

import hashlib
import http.client
import random
import re
import threading
from urllib.parse import urlsplit

from .decoder import Reading, decode, extract_data

_NONCE_RE = re.compile(r'nonce="([^"]+)"')
_REALM_RE = re.compile(r'realm="([^"]+)"')


class ConexioHTTPError(OSError):
    """The box answered with a non-OK HTTP status (e.g. Taster.CGI's 404).

    Subclasses OSError so the coordinator's ``except OSError`` treats a bad
    status like any other failed fetch.
    """

    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


class ConexioClient:
    def __init__(self, url: str, username: str, password: str,
                 timeout: float = 10) -> None:
        self.base = url.rstrip("/")
        parts = urlsplit(self.base if "://" in self.base else "http://" + self.base)
        self._host = parts.hostname or self.base
        self._port = parts.port or 80
        self._base_path = (parts.path or "").rstrip("/")
        self.timeout = timeout
        self._username = username
        self._password = password
        # Realm is learned from the first challenge; the box's is constant.
        self._realm: str | None = None
        # One connection at a time: executor threads (camera/coordinator/buttons)
        # must not interleave requests on the box's tiny HTTP server.
        self._lock = threading.Lock()

    def _auth_header(self, nonce: str, method: str, uri: str) -> str:
        ha1 = hashlib.md5(
            f"{self._username}:{self._realm}:{self._password}".encode()
        ).hexdigest()
        ha2 = hashlib.md5(f"{method}:{uri}".encode()).hexdigest()
        response = hashlib.md5(f"{ha1}:{nonce}:{ha2}".encode()).hexdigest()
        # No spaces between parameters: the box's parser only accepts the
        # compact form (as curl emits).
        return (
            f'Digest username="{self._username}",realm="{self._realm}",'
            f'nonce="{nonce}",uri="{uri}",response="{response}"'
        )

    def _fetch(self, path: str, method: str = "GET") -> bytes:
        """One request with the digest handshake on a single connection."""
        uri = f"{self._base_path}/{path}"
        with self._lock:
            conn = http.client.HTTPConnection(
                self._host, self._port, timeout=self.timeout)
            try:
                conn.request(method, uri)
                resp = conn.getresponse()
                if resp.status == 401:
                    resp.read()  # drain so the connection can be reused
                    challenge = resp.getheader("WWW-Authenticate", "") or ""
                    realm = _REALM_RE.search(challenge)
                    if realm:
                        self._realm = realm.group(1)
                    nonce = _NONCE_RE.search(challenge)
                    if nonce is None or self._realm is None:
                        raise ConexioHTTPError(401)
                    conn.request(method, uri, headers={
                        "Authorization": self._auth_header(
                            nonce.group(1), method, uri)})
                    resp = conn.getresponse()
                body = resp.read()
                if resp.status == 200:
                    return body
                raise ConexioHTTPError(resp.status)
            except http.client.HTTPException as err:
                raise OSError(f"conexio request failed: {err}") from err
            finally:
                conn.close()

    def _get(self, path: str) -> bytes:
        # The vendor page adds a random parameter to defeat caching.
        return self._fetch(path)

    def fetch_raw(self) -> str:
        return self._get(
            f"medius_val.xml?dummy={random.randrange(99999999)}"
        ).decode("utf-8", errors="replace")

    def read(self) -> Reading:
        """Read and decode all current values."""
        return decode(extract_data(self.fetch_raw()))

    def press(self, taste: str) -> None:
        """Emulate a front-panel key: a key-down followed by a key-up.

        The vendor remote page fires the direction on press and ``none`` on
        release; we do both so the controller sees a complete key stroke.

        The conexio answers ``Taster.CGI`` with ``404`` even though it does
        act on the keypress (confirmed against the device: the screen changes),
        so a bad HTTP status is expected here and ignored. A connection error
        (OSError that is not a ConexioHTTPError) means the press did not get
        through, and is left to propagate.
        """
        for value in (taste, "none"):
            try:
                self._get(
                    f"Taster.CGI?taste={value}&i={random.randrange(99999999)}")
            except ConexioHTTPError:
                pass

    def fetch_display(self) -> bytes:
        """Return the current on-screen bitmap (BMP bytes)."""
        return self._get(f"display.bmp?rand={random.randrange(99999999)}")
