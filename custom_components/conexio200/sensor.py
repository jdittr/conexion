"""conexio 200 sensors - one per decoded value, created as they appear."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ConexioConfigEntry
from .const import CONF_EXCLUDE, CONF_NAMES, KIND_META, NAME_OVERRIDES
from .coordinator import ConexioCoordinator
from .entity import ConexioEntity


def _parse_names(raw) -> dict[str, str]:
    names: dict[str, str] = {}
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    for entry in raw or []:
        key, sep, name = str(entry).partition("=")
        if sep and key.strip() and name.strip():
            names[key.strip()] = name.strip()
    return names


async def async_setup_entry(hass: HomeAssistant, entry: ConexioConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    exclude = set(entry.options.get(CONF_EXCLUDE,
                                    entry.data.get(CONF_EXCLUDE, [])))
    names = _parse_names(entry.options.get(CONF_NAMES,
                                           entry.data.get(CONF_NAMES, [])))
    created: set[str] = set()

    @callback
    def _add_new() -> None:
        reading = coordinator.data
        if reading is None:
            return
        new = [
            ConexioSensor(coordinator, entry, key, names.get(key))
            for key in reading.values
            if key not in created and key not in exclude
        ]
        created.update(reading.values)
        if new:
            async_add_entities(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class ConexioSensor(ConexioEntity, SensorEntity):
    def __init__(self, coordinator: ConexioCoordinator, entry,
                 key: str, name: str | None) -> None:
        super().__init__(coordinator, entry)
        self._key = key
        self._attr_unique_id = f"{entry.entry_id}_{key.lower()}"
        self._attr_name = name or NAME_OVERRIDES.get(key, key)

        value = coordinator.data.values[key]
        self._attr_native_unit_of_measurement = value.unit
        meta = KIND_META.get(value.kind, {})
        if dc := meta.get("device_class"):
            self._attr_device_class = SensorDeviceClass(dc)
        if sc := meta.get("state_class"):
            self._attr_state_class = SensorStateClass(sc)
        if "precision" in meta:
            self._attr_suggested_display_precision = meta["precision"]
        if meta.get("icon") and not meta.get("device_class"):
            self._attr_icon = meta["icon"]
        if meta.get("diagnostic"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        reading = self.coordinator.data
        value = reading.values.get(self._key) if reading else None
        return value.value if value else None

    @property
    def available(self) -> bool:
        reading = self.coordinator.data
        return (super().available and reading is not None
                and self._key in reading.values)
