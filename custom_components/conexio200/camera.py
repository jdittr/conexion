"""conexio 200 display, served as a camera (the device's display.bmp)."""

from __future__ import annotations

from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ConexioConfigEntry
from .coordinator import ConexioCoordinator
from .entity import device_info


async def async_setup_entry(hass: HomeAssistant, entry: ConexioConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ConexioDisplay(entry.runtime_data, entry)])


class ConexioDisplay(Camera):
    """A still-image camera that fetches the on-screen bitmap on demand."""

    _attr_has_entity_name = True
    _attr_name = "Display"

    def __init__(self, coordinator: ConexioCoordinator, entry) -> None:
        super().__init__()
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_display"
        self._attr_device_info = device_info(entry, coordinator)
        # The device sends a BMP; most browsers sniff and render it. Declaring
        # it avoids a wrong content-type header where the HA version honours it.
        self._attr_content_type = "image/bmp"

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_camera_image(self, width: int | None = None,
                                 height: int | None = None) -> bytes | None:
        return await self.hass.async_add_executor_job(
            self.coordinator.client.fetch_display)
