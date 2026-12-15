"""Tests for the integration's HTTP client (no network, no Home Assistant).

The client lives in the custom_components package whose __init__ imports Home
Assistant, so load decoder.py and client.py straight from their files into a
throwaway package instead of importing that package.
"""

import importlib.util
import pathlib
import re
import sys
import types
import unittest
import urllib.error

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


class _Resp:
    def __init__(self, data): self._data = data
    def __enter__(self): return self
    def __exit__(self, *_): return False
    def read(self): return self._data


class _FakeOpener:
    def __init__(self, data=b""):
        self.urls = []
        self._data = data
    def open(self, url, timeout=None):
        self.urls.append(url)
        return _Resp(self._data)


class _Http404Opener:
    """Mimics the conexio answering Taster.CGI with 404 while still acting."""
    def __init__(self):
        self.urls = []
    def open(self, url, timeout=None):
        self.urls.append(url)
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)


class ClientTests(unittest.TestCase):
    def _client(self, data=b""):
        c = client.ConexioClient("http://box/", "admin", "pw")
        c._opener = _FakeOpener(data)
        return c

    def test_press_sends_key_down_then_up(self):
        c = self._client()
        c.press("oben")
        self.assertEqual(len(c._opener.urls), 2)
        self.assertRegex(c._opener.urls[0],
                         r"^http://box/Taster\.CGI\?taste=oben&i=\d+$")
        self.assertRegex(c._opener.urls[1],
                         r"^http://box/Taster\.CGI\?taste=none&i=\d+$")

    def test_press_tolerates_404_and_still_releases(self):
        c = client.ConexioClient("http://box/", "admin", "pw")
        c._opener = _Http404Opener()
        c.press("oben")  # must not raise despite 404 on both calls
        self.assertEqual(len(c._opener.urls), 2)
        self.assertIn("taste=oben", c._opener.urls[0])
        self.assertIn("taste=none", c._opener.urls[1])

    def test_fetch_display_hits_display_bmp(self):
        c = self._client(b"BMDATA")
        self.assertEqual(c.fetch_display(), b"BMDATA")
        self.assertRegex(c._opener.urls[0],
                         r"^http://box/display\.bmp\?rand=\d+$")

    def test_fetch_raw_hits_medius_val_and_decodes_bytes(self):
        c = self._client("héllo".encode("utf-8"))
        self.assertEqual(c.fetch_raw(), "héllo")
        self.assertTrue(re.match(r"^http://box/medius_val\.xml\?dummy=\d+$",
                                 c._opener.urls[0]))

    def test_base_url_trailing_slash_stripped(self):
        self.assertEqual(self._client().base, "http://box")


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
