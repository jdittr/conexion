"""Polling coordinator for the conexio 200."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import ConexioClient
from .const import DOMAIN
from .decoder import DecodeError, Reading

_LOGGER = logging.getLogger(__name__)


class ConexioCoordinator(DataUpdateCoordinator[Reading]):
    """Reads the conexio on an interval and hands the decoded values around."""

    def __init__(self, hass: HomeAssistant, client: ConexioClient,
                 scan_interval: int) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client

    async def _async_update_data(self) -> Reading:
        try:
            return await self.hass.async_add_executor_job(self.client.read)
        except (OSError, DecodeError) as err:
            # One missed poll is normal for this box; the coordinator keeps the
            # last value and only marks entities unavailable after it gives up.
            raise UpdateFailed(f"Reading the conexio failed: {err}") from err
