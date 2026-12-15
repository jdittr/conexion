"""Tests for the integration's HTTP client (no network, no Home Assistant).

The client lives in the custom_components package whose __init__ imports Home
Assistant, so load decoder.py and client.py straight from their files into a
throwaway package instead of importing that package.
"""

import hashlib
import importlib.util
import pathlib
import re
import sys
import types
import unittest

_PKG_DIR = (pathlib.Path(__file__).resolve().parents[1]
            / "custom_components" / "conexio200")
_PKG = "conexio_cc_test"


def _load():
    parent = types.ModuleType(_PKG)
    parent.__path__ = [str(_PKG_DIR)]
    sys.modules[_PKG] = parent
    modules = {}
    for name in ("decoder", "client"):
        spec = importlib.util.spec_from_file_location(
            f"{_PKG}.{name}", _PKG_DIR / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        modules[name] = module
    return modules["client"]


client = _load()


class _FakeFetch:
    """Stands in for ConexioClient._fetch: records the request paths and
    returns canned bytes, or raises ConexioHTTPError for a non-OK status."""

    def __init__(self, data=b"", status=200):
        self.paths = []
        self._data = data
        self._status = status

    def __call__(self, path, method="GET"):
        self.paths.append(path)
        if self._status != 200:
            raise client.ConexioHTTPError(self._status)
        return self._data


class ClientTests(unittest.TestCase):
    def _client(self, data=b"", status=200):
        c = client.ConexioClient("http://box/", "admin", "pw")
        c._fetch = _FakeFetch(data, status)
        c._press_hold = 0  # keep tests fast; the hold is covered separately
        return c

    def test_press_sends_key_down_then_up(self):
        c = self._client()
        c.press("oben")
        self.assertEqual(len(c._fetch.paths), 2)
        self.assertRegex(c._fetch.paths[0],
                         r"^Taster\.CGI\?taste=oben&i=\d+$")
        self.assertRegex(c._fetch.paths[1],
                         r"^Taster\.CGI\?taste=none&i=\d+$")

    def test_direction_is_held_but_drei_is_not(self):
        held = []
        original_sleep = client.time.sleep
        client.time.sleep = held.append
        try:
            c = self._client()
            c._press_hold = 0.5
            c.press("oben")   # a direction: held before release
            c.press("drei")   # settings: released at once, no hold
        finally:
            client.time.sleep = original_sleep
        self.assertEqual(held, [0.5])

    def test_press_tolerates_404_and_still_releases(self):
        c = self._client(status=404)
        c.press("oben")  # must not raise despite 404 on both calls
        self.assertEqual(len(c._fetch.paths), 2)
        self.assertIn("taste=oben", c._fetch.paths[0])
        self.assertIn("taste=none", c._fetch.paths[1])

    def test_fetch_display_hits_display_bmp(self):
        c = self._client(b"BMDATA")
        self.assertEqual(c.fetch_display(), b"BMDATA")
        self.assertRegex(c._fetch.paths[0], r"^display\.bmp\?rand=\d+$")

    def test_fetch_raw_hits_medius_val_and_decodes_bytes(self):
        c = self._client("héllo".encode("utf-8"))
        self.assertEqual(c.fetch_raw(), "héllo")
        self.assertTrue(re.match(r"^medius_val\.xml\?dummy=\d+$",
                                 c._fetch.paths[0]))

    def test_base_url_trailing_slash_stripped(self):
        self.assertEqual(self._client().base, "http://box")

    def test_auth_header_is_compact_legacy_digest(self):
        # Dummy credentials only - never the real device password.
        c = client.ConexioClient("http://box", "admin", "pw")
        c._realm = "Prozeda c200"
        header = c._auth_header("abc123", "GET", "/display.bmp")
        self.assertTrue(header.startswith("Digest "))
        self.assertNotIn(", ", header)  # the box only parses the compact form
        self.assertIn('realm="Prozeda c200"', header)
        self.assertIn('nonce="abc123"', header)
        self.assertIn('uri="/display.bmp"', header)
        # RFC 2069 response (no qop): md5(HA1:nonce:HA2)
        ha1 = hashlib.md5(b"admin:Prozeda c200:pw").hexdigest()
        ha2 = hashlib.md5(b"GET:/display.bmp").hexdigest()
        expect = hashlib.md5(f"{ha1}:abc123:{ha2}".encode()).hexdigest()
        self.assertIn(f'response="{expect}"', header)


class DecoderCopyTest(unittest.TestCase):
    """The integration ships its own copy of decoder.py (a custom component
    must be self-contained). Keep it byte-identical to the add-on's."""

    def test_copies_match(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        addon = (root / "conexio200" / "conexio" / "decoder.py").read_bytes()
        integ = (root / "custom_components" / "conexio200"
                 / "decoder.py").read_bytes()
        self.assertEqual(addon, integ,
                         "decoder.py copies differ - re-sync them")


if __name__ == "__main__":
    unittest.main()
