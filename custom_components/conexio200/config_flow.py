"""Config and options flow for the conexio 200."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback

from .client import ConexioClient
from .const import (
    CONF_EXCLUDE,
    CONF_NAMES,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_USERNAME,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .decoder import DecodeError


async def _validate(hass, data: dict[str, Any]):
    """Try one read; return the Reading or raise for the flow to catch."""
    client = ConexioClient(data[CONF_URL], data[CONF_USERNAME],
                           data[CONF_PASSWORD])
    return await hass.async_add_executor_job(client.read)


class ConexioConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                reading = await _validate(self.hass, user_input)
            except (OSError, DecodeError):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(reading.controller_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="conexio 200", data=user_input)

        schema = vol.Schema({
            vol.Required(CONF_URL): str,
            vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): str,
            vol.Required(CONF_PASSWORD): str,
            vol.Optional(CONF_SCAN_INTERVAL,
                         default=DEFAULT_SCAN_INTERVAL):
                vol.All(int, vol.Range(min=MIN_SCAN_INTERVAL,
                                       max=MAX_SCAN_INTERVAL)),
        })
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return ConexioOptionsFlow()


def _as_lines(value) -> str:
    if isinstance(value, (list, tuple)):
        return "\n".join(str(v) for v in value)
    return str(value or "")


def _as_list(value: str) -> list[str]:
    return [line.strip() for line in str(value or "").splitlines()
            if line.strip()]


class ConexioOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={
                CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                CONF_EXCLUDE: _as_list(user_input.get(CONF_EXCLUDE, "")),
                CONF_NAMES: _as_list(user_input.get(CONF_NAMES, "")),
            })

        options = self.config_entry.options
        data = self.config_entry.data
        schema = vol.Schema({
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=options.get(
                    CONF_SCAN_INTERVAL,
                    data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
            ): vol.All(int, vol.Range(min=MIN_SCAN_INTERVAL,
                                      max=MAX_SCAN_INTERVAL)),
            vol.Optional(
                CONF_EXCLUDE,
                default=_as_lines(options.get(CONF_EXCLUDE, []))): str,
            vol.Optional(
                CONF_NAMES,
                default=_as_lines(options.get(CONF_NAMES, []))): str,
        })
        return self.async_show_form(step_id="init", data_schema=schema)
