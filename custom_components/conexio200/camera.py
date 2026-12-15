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
    # MJPEG live view pulls a frame this often (seconds). The box is a tiny
    # embedded server, so ~1 fps keeps the screen lively without hammering it.
    _attr_frame_interval = 1.0

    def __init__(self, coordinator: ConexioCoordinator, entry) -> None:
        super().__init__()
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_display"
        self._attr_device_info = device_info(entry, coordinator)
        self._attr_content_type = "image/jpeg"
        self._last_jpeg: bytes | None = None
        self._frame = 0

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_camera_image(self, width: int | None = None,
                                 height: int | None = None) -> bytes | None:
        return await self.hass.async_add_executor_job(self._fetch_jpeg)

    def _fetch_jpeg(self) -> bytes | None:
        # Never raise: the MJPEG stream ends the moment a frame fetch throws, so
        # on a hiccup we keep showing the last good frame instead of going blank.
        self._frame += 1
        try:
            raw = self.coordinator.client.fetch_display()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Fetching the display failed: %s", err)
            return self._last_jpeg
        try:
            from PIL import Image  # bundled with Home Assistant
            with Image.open(io.BytesIO(raw)) as image:
                buffer = io.BytesIO()
                # Toggle the JPEG quality by 1 every frame. The pixels stay
                # identical, but the encoded bytes always differ, so Home
                # Assistant's MJPEG stream (which skips byte-identical frames)
                # keeps pushing data. On this mostly-static controller screen it
                # otherwise sends nothing for long stretches, the browser treats
                # the <img> stream as finished and freezes it until the view is
                # reloaded. A steady trickle of frames keeps it live.
                quality = 90 + (self._frame & 1)
                image.convert("RGB").save(buffer, format="JPEG", quality=quality)
                self._last_jpeg = buffer.getvalue()
        except Exception as err:  # noqa: BLE001 - fall back to the raw bytes
            _LOGGER.debug("Could not convert display to JPEG: %s", err)
            self._last_jpeg = raw
        return self._last_jpeg
