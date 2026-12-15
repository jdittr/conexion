"""conexio 200 front-panel keys, exposed through Taster.CGI."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ConexioConfigEntry
from .const import BUTTONS
from .coordinator import ConexioCoordinator
from .entity import ConexioEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConexioConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        ConexioButton(coordinator, entry, key, name, icon, taste)
        for key, name, icon, taste in BUTTONS
    )


class ConexioButton(ConexioEntity, ButtonEntity):
    def __init__(self, coordinator: ConexioCoordinator, entry, key: str,
                 name: str, icon: str, taste: str) -> None:
        super().__init__(coordinator, entry)
        self._taste = taste
        self._attr_unique_id = f"{entry.entry_id}_btn_{key}"
        self._attr_name = name
        self._attr_icon = icon

    async def async_press(self) -> None:
        await self.hass.async_add_executor_job(
            self.coordinator.client.press, self._taste)
