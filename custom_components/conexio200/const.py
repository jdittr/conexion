"""Constants for the conexio 200 integration."""

from __future__ import annotations

DOMAIN = "conexio200"

CONF_URL = "url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_EXCLUDE = "exclude"
CONF_NAMES = "names"

DEFAULT_USERNAME = "admin"
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 1
MAX_SCAN_INTERVAL = 3600

# Human-readable default names for keys that are not self-explanatory.
NAME_OVERRIDES: dict[str, str] = {"modules": "Flex modules", "Str": "Str"}

# Per-"kind" presentation metadata (kinds come from decoder.KINDS). Translated
# into Home Assistant sensor attributes in sensor.py. Mirrors the add-on's MQTT
# metadata so the two front ends look the same.
#   device_class / state_class: Home Assistant enum *values* (strings)
#   icon:        mdi icon when there is no device_class icon
#   precision:   suggested_display_precision
#   diagnostic:  put the entity in the diagnostic category
KIND_META: dict[str, dict] = {
    "T": {"device_class": "temperature", "state_class": "measurement",
          "precision": 1},
    "S": {"state_class": "measurement", "icon": "mdi:white-balance-sunny"},
    "R": {"state_class": "measurement", "icon": "mdi:pump"},
    "H": {"state_class": "measurement", "icon": "mdi:pump"},
    "DL": {"device_class": "volume_flow_rate", "state_class": "measurement"},
    "StP": {"state_class": "measurement", "icon": "mdi:pump"},
    "StV": {"state_class": "measurement", "icon": "mdi:valve"},
    "Q": {"device_class": "energy", "state_class": "total_increasing"},
    "N": {"diagnostic": True, "icon": "mdi:puzzle"},
}

# The five front-panel keys the conexio exposes through Taster.CGI.
#   (key, English name, icon, Taster "taste" value)
BUTTONS: tuple[tuple[str, str, str, str], ...] = (
    ("up", "Up", "mdi:arrow-up-bold", "oben"),
    ("down", "Down", "mdi:arrow-down-bold", "unten"),
    ("left", "Left", "mdi:arrow-left-bold", "links"),
    ("right", "Right", "mdi:arrow-right-bold", "rechts"),
    ("ok", "Settings (3 keys)", "mdi:cog", "drei"),
)
