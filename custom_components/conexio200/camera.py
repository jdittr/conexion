"""conexio 200 display, served as a camera (the device's display.bmp).

Fetches the device's on-screen bitmap and converts it to JPEG so picture
cards and the MJPEG live stream render it everywhere. With ``camera_view:
live`` the frontend pulls frames at ``frame_interval`` (far faster than the
~10 s a still image refreshes at).
"""

from __future__ import annotations

import io
import logging

from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ConexioConfigEntry
from .coordinator import ConexioCoordinator
from .entity import device_info

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConexioConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ConexioDisplay(entry.runtime_data, entry)])


class ConexioDisplay(Camera):
    """Still/MJPEG camera backed by the device's display.bmp."""

    _attr_has_entity_name = True
    _attr_name = "Display"
    # MJPEG live view pulls a frame this often (seconds); the device answers
    # display.bmp quickly on the LAN, so ~2 fps is comfortable.
    _attr_frame_interval = 0.5

    def __init__(self, coordinator: ConexioCoordinator, entry) -> None:
        super().__init__()
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_display"
        self._attr_device_info = device_info(entry, coordinator)
        self._attr_content_type = "image/jpeg"

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_camera_image(self, width: int | None = None,
                                 height: int | None = None) -> bytes | None:
        return await self.hass.async_add_executor_job(self._fetch_jpeg)

    def _fetch_jpeg(self) -> bytes:
        raw = self.coordinator.client.fetch_display()
        try:
            from PIL import Image  # bundled with Home Assistant
            with Image.open(io.BytesIO(raw)) as image:
                buffer = io.BytesIO()
                image.convert("RGB").save(buffer, format="JPEG", quality=90)
                return buffer.getvalue()
        except Exception as err:  # noqa: BLE001 - fall back to the raw bytes
            _LOGGER.debug("Could not convert display to JPEG: %s", err)
            return raw
