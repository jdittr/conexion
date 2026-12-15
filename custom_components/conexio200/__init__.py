"""The conexio 200 integration.

Reads a Prozeda conexio 200 heating-controller box over its web interface and
exposes every value as a sensor, the five front-panel keys as buttons, and the
on-screen display as a camera - all as native entities, no MQTT broker.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .client import ConexioClient
from .const import (
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import ConexioCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BUTTON, Platform.CAMERA]

type ConexioConfigEntry = ConfigEntry[ConexioCoordinator]


async def async_setup_entry(hass: HomeAssistant,
                            entry: ConexioConfigEntry) -> bool:
    """Set up conexio 200 from a config entry."""
    client = ConexioClient(
        entry.data[CONF_URL],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    scan_interval = entry.options.get(
        CONF_SCAN_INTERVAL,
        entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )
    coordinator = ConexioCoordinator(hass, client, scan_interval)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant,
                             entry: ConexioConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant,
                              entry: ConexioConfigEntry) -> None:
    """Reload when the options change (e.g. a new scan interval)."""
    await hass.config_entries.async_reload(entry.entry_id)
