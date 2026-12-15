"""HTTP access to the conexio 200 web interface (digest auth).

Blocking (urllib) on purpose: the digest handshake is handled for us and it is
driven from an executor thread by the coordinator, never on the event loop.
"""

from __future__ import annotations

import random
import urllib.error
import urllib.request

from .decoder import Reading, decode, extract_data


class ConexioClient:
    def __init__(self, url: str, username: str, password: str,
                 timeout: float = 10) -> None:
        self.base = url.rstrip("/")
        self.timeout = timeout
        self._username = username
        self._password = password
        self._opener: urllib.request.OpenerDirector | None = None

    def _get_opener(self) -> urllib.request.OpenerDirector:
        # Built lazily: build_opener loads the system CA store, which blocks,
        # so it must run in an executor (every caller of _get does), never on
        # Home Assistant's event loop.
        if self._opener is None:
            passwords = urllib.request.HTTPPasswordMgrWithDefaultRealm()
            passwords.add_password(None, self.base, self._username,
                                   self._password)
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPDigestAuthHandler(passwords),
                urllib.request.HTTPBasicAuthHandler(passwords),
            )
        return self._opener

    def _get(self, path: str) -> bytes:
        # The vendor page adds a random parameter to defeat caching.
        url = f"{self.base}/{path}"
        with self._get_opener().open(url, timeout=self.timeout) as response:
            return response.read()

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
        so an HTTP status error is expected here and ignored. Only a connection
        error (URLError/OSError) means the press did not get through.
        """
        for value in (taste, "none"):
            try:
                self._get(
                    f"Taster.CGI?taste={value}&i={random.randrange(99999999)}")
            except urllib.error.HTTPError:
                pass

    def fetch_display(self) -> bytes:
        """Return the current on-screen bitmap (BMP bytes)."""
        return self._get(f"display.bmp?rand={random.randrange(99999999)}")
