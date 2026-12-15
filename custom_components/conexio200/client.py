"""HTTP access to the conexio 200 web interface.

The conexio uses *legacy* HTTP digest auth (RFC 2069 style: realm + nonce, no
qop/opaque) and binds each nonce to the TCP connection it was issued on, so the
authenticated request must go back over the *same* connection that received the
401 challenge. Python's urllib opens a fresh connection for its auth retry, so
under rapid polling (the display stream) it keeps answering a stale nonce and
eventually fails with "digest auth failed". We therefore drive digest ourselves.

To keep the box happy under the display stream we hold *one* keep-alive
connection and reuse it, just like the vendor web page: authenticate once, then
send the cached nonce preemptively on the same connection (one request per
frame). Opening a fresh connection every frame instead overloads the tiny
server, which then stalls and leaves the live view frozen. If the connection
drops or the nonce is rejected, we reconnect and re-authenticate transparently.

Blocking (http.client) on purpose: it is always driven from an executor thread
(the coordinator, the camera, the buttons), never on the event loop.
"""

from __future__ import annotations

import hashlib
import http.client
import random
import re
import threading
import time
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
        # How long to hold a directional key before releasing it (seconds),
        # matching the vendor page's 500 ms press-and-hold.
        self._press_hold = 0.5
        # Realm and nonce are learned from the first challenge and then reused
        # on the kept-alive connection (the box's are constant per connection).
        self._realm: str | None = None
        self._nonce: str | None = None
        self._conn: http.client.HTTPConnection | None = None
        # One connection at a time: executor threads (camera/coordinator/buttons)
        # must not interleave requests on the box's tiny HTTP server.
        self._lock = threading.Lock()

    def _close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except OSError:
                pass
            self._conn = None
        self._nonce = None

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
        """Fetch a path, reusing the kept-alive connection and nonce.

        Retries once on a dropped connection or a rejected nonce by
        reconnecting and re-authenticating, so a stale keep-alive never
        surfaces as a failure.
        """
        uri = f"{self._base_path}/{path}"
        with self._lock:
            try:
                return self._fetch_once(method, uri)
            except ConexioHTTPError:
                raise  # a real HTTP status (e.g. Taster.CGI's 404)
            except (http.client.HTTPException, OSError):
                self._close()  # stale keep-alive or a blip: start clean
                try:
                    return self._fetch_once(method, uri)
                except ConexioHTTPError:
                    raise
                except (http.client.HTTPException, OSError) as err:
                    self._close()
                    raise OSError(f"conexio request failed: {err}") from err

    def _fetch_once(self, method: str, uri: str) -> bytes:
        conn = self._ensure_conn()
        headers = {}
        if self._nonce is not None and self._realm is not None:
            # Reuse the nonce preemptively: one request, no 401 round-trip.
            headers["Authorization"] = self._auth_header(
                self._nonce, method, uri)
        conn.request(method, uri, headers=headers)
        resp = conn.getresponse()
        if resp.status == 401:
            resp.read()  # drain so the connection can carry the retry
            challenge = resp.getheader("WWW-Authenticate", "") or ""
            realm = _REALM_RE.search(challenge)
            if realm:
                self._realm = realm.group(1)
            nonce = _NONCE_RE.search(challenge)
            if nonce is None or self._realm is None:
                raise ConexioHTTPError(401)
            self._nonce = nonce.group(1)
            conn.request(method, uri, headers={
                "Authorization": self._auth_header(self._nonce, method, uri)})
            resp = conn.getresponse()
        body = resp.read()
        if resp.will_close:
            # Box won't keep this connection; drop it so the next call reopens.
            self._close()
        if resp.status == 200:
            return body
        raise ConexioHTTPError(resp.status)

    def _ensure_conn(self) -> http.client.HTTPConnection:
        if self._conn is None:
            self._conn = http.client.HTTPConnection(
                self._host, self._port, timeout=self.timeout)
        return self._conn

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

    def _taster(self, value: str) -> None:
        try:
            self._get(
                f"Taster.CGI?taste={value}&i={random.randrange(99999999)}")
        except ConexioHTTPError:
            # The conexio answers Taster.CGI with 404 even though it acts on the
            # keypress (confirmed: the screen changes), so a bad status is
            # expected and ignored. A connection error (OSError that is not a
            # ConexioHTTPError) means the press did not get through: it
            # propagates.
            pass

    def press(self, taste: str) -> None:
        """Emulate a front-panel key: a key-down, a hold, then a key-up.

        The vendor remote page sends the direction on press and ``none`` on
        release, but crucially holds the directional keys for ~500 ms before
        releasing (``sendUPTouch`` schedules the release on a 500 ms timer).
        Releasing immediately is too short for the controller to register the
        key, so a direction like "up" does nothing. We reproduce the hold.
        ``drei`` (settings) is the one key the vendor releases at once.
        """
        self._taster(taste)
        if taste != "drei":
            time.sleep(self._press_hold)
        self._taster("none")

    def fetch_display(self) -> bytes:
        """Return the current on-screen bitmap (BMP bytes)."""
        return self._get(f"display.bmp?rand={random.randrange(99999999)}")
