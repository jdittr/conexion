"""Shared entity helpers for the conexio 200."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ConexioCoordinator


def device_info(entry: ConfigEntry,
                coordinator: ConexioCoordinator) -> DeviceInfo:
    """Build the single device all entities belong to."""
    reading = coordinator.data
    model = getattr(reading, "model", None)
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Prozeda",
        model=f"conexio 200 / {model}" if model else "conexio 200",
        model_id=getattr(reading, "controller_id", None),
        configuration_url=entry.data.get("url"),
    )


class ConexioEntity(CoordinatorEntity[ConexioCoordinator]):
    """Base for conexio entities: names combine with the device name."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ConexioCoordinator,
                 entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = device_info(entry, coordinator)
