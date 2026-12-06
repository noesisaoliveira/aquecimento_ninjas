"""Config flow (installation wizard) and options flow for Aquecimento Ninjas."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    config_validation as cv,
    entity_registry as er,
    selector,
)
from homeassistant.util import slugify

# Newer Home Assistant releases replaced voluptuous with its fork 'probatio'.
vol: Any = getattr(cv, "probatio", None) or getattr(cv, "vol")

from .const import (
    BETTER_THERMOSTAT_DOMAIN,
    BOILER_CREATE,
    BOILER_EXISTING,
    CONF_ADD_ANOTHER,
    CONF_AWAY_DELAY,
    CONF_APPLY_INTERVAL,
    CONF_BATTERY_THRESHOLD,
    CONF_BATTERY_CHECK_HOUR,
    CONF_BATTERY_CHECK_MINUTE,
    CONF_BOILER_CLIMATE,
    CONF_BOILER_MODE,
    CONF_BOILER_SWITCH,
    CONF_PUMP_OVERRUN_PROTECTION,
    CONF_COLD_TOLERANCE,
    CONF_CREATE_DASHBOARD,
    CONF_DASHBOARD_STYLE,
    CONF_DASHBOARD_TITLE,
    CONF_EMERGENCY_HOURS,
    CONF_EMERGENCY_PIN,
    CONF_ENABLE_AWAY_TARGET,
    CONF_ENABLE_MASTER,
    CONF_ENABLE_MODE_APPLY,
    CONF_ENABLE_PRESENCE,
    CONF_ENABLE_SLIDER_SYNC,
    CONF_ENABLE_WINDOWS,
    CONF_TRV_DANFOSS_ECO_SEQUENCE,
    CONF_HOT_TOLERANCE,
    CONF_LANGUAGE,
    CONF_MASTER_SETTLE_SECONDS,
    CONF_MAX_RUNTIME_HOURS,
    CONF_MIN_CYCLE,
    CONF_NOTIFY,
    CONF_NOTIFY_BATTERY,
    CONF_NOTIFY_NOT_HEATING,
    CONF_NOTIFY_RUNTIME_WARNING,
    CONF_NOTIFY_SENSOR_FAILURE,
    CONF_NOTIFY_WINDOWS,
    CONF_PERSONS,
    CONF_REGENERATE_DASHBOARD,
    CONF_ROOM_BATTERIES,
    CONF_ROOM_CLIMATE,
    CONF_ROOM_DIRECT,
    CONF_ROOM_HUMIDITY_SENSOR,
    CONF_ROOM_ID,
    CONF_ROOM_NAME,
    CONF_ROOM_SENSOR,
    CONF_ROOM_VALVES,
    CONF_ROOM_WINDOWS,
    CONF_ROOMS,
    CONF_SCHEDULE_ACTION,
    CONF_SLOW_SENSORS,
    CONF_THERMOSYNC_ENABLED,
    CONF_THERMOSYNC_NOTIFY,
    CONF_THERMOSYNC_NOTIFY_ENABLED,
    CONF_THERMOSYNC_OUTDOOR_SENSOR,
    CONF_THERMOSYNC_ROOMS,
    CONF_THERMOSYNC_WEATHER,
    CONF_VERIFY_RETRIES,
    CONF_VERIFY_SECONDS,
    CONF_WINDOW_CONTACT_SECONDS,
    CONF_WINDOW_DROP_DEGREES,
    CONF_WINDOW_DROP_MINUTES,
    CONF_WINDOW_MAX_PAUSE_MINUTES,
    CONF_WINDOW_MIN_PAUSE_MINUTES,
    DEFAULT_AWAY_DELAY,
    DEFAULT_BATTERY_CHECK_HOUR,
    DEFAULT_BATTERY_CHECK_MINUTE,
    DEFAULT_BATTERY_THRESHOLD,
    DEFAULT_COLD_TOLERANCE,
    DEFAULT_EMERGENCY_HOURS,
    DEFAULT_HOT_TOLERANCE,
    DEFAULT_MIN_CYCLE,
    DEFAULT_MAX_RUNTIME_HOURS,
    DEFAULT_NAME,
    APPLY_INTERVAL_MINUTES,
    MASTER_SETTLE_SECONDS,
    MAX_RETRIES,
    VERIFY_SECONDS,
    DOMAIN,
    MAX_VALVES,
    LANGUAGE_EN,
    LANGUAGE_PT,
    STYLE_AUTO,
    STYLE_ENHANCED,
    STYLE_STANDARD,
    SCHEDULE_ACTION_HEATING,
    SCHEDULE_ACTION_MODE,
    WINDOW_CONTACT_SECONDS,
    WINDOW_DROP_DEGREES,
    WINDOW_DROP_MINUTES,
    WINDOW_MAX_PAUSE_MINUTES,
    WINDOW_MIN_PAUSE_MINUTES,
)


def merged_config(entry: ConfigEntry) -> dict[str, Any]:
    """Return the effective configuration (options override data)."""
    return {**entry.data, **entry.options}


def _entity_selector(
    domain: str | list[str],
    *,
    multiple: bool = False,
    integration: str | None = None,
    device_class: str | None = None,
) -> selector.EntitySelector:
    config: dict[str, Any] = {"domain": domain, "multiple": multiple}
    if integration:
        config["integration"] = integration
    if device_class:
        config["device_class"] = device_class
    return selector.EntitySelector(selector.EntitySelectorConfig(**config))


def _number_selector(
    minimum: float, maximum: float, step: float, unit: str
) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _suggested(defaults: dict[str, Any], key: str) -> dict[str, Any]:
    value = defaults.get(key)
    return {"suggested_value": value} if value not in (None, "", []) else {}


# ---------- schemas ----------


def _user_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)): str,
            vol.Required(
                CONF_BOILER_MODE, default=defaults.get(CONF_BOILER_MODE, BOILER_EXISTING)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[BOILER_EXISTING, BOILER_CREATE],
                    translation_key=CONF_BOILER_MODE,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
        }
    )


def _boiler_schema(mode: str, defaults: dict[str, Any]) -> vol.Schema:
    switch_selector = _entity_selector(["switch", "input_boolean"])
    emergency = {
        vol.Required(
            CONF_PUMP_OVERRUN_PROTECTION,
            default=defaults.get(CONF_PUMP_OVERRUN_PROTECTION, False),
        ): bool,
        vol.Optional(
            CONF_EMERGENCY_PIN, description=_suggested(defaults, CONF_EMERGENCY_PIN)
        ): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
        vol.Required(
            CONF_EMERGENCY_HOURS,
            default=defaults.get(CONF_EMERGENCY_HOURS, DEFAULT_EMERGENCY_HOURS),
        ): _number_selector(0.1, 12, 0.1, "h"),
    }
    if mode == BOILER_EXISTING:
        return vol.Schema(
            {
                vol.Required(
                    CONF_BOILER_CLIMATE, description=_suggested(defaults, CONF_BOILER_CLIMATE)
                ): _entity_selector("climate"),
                vol.Optional(
                    CONF_BOILER_SWITCH, description=_suggested(defaults, CONF_BOILER_SWITCH)
                ): switch_selector,
                **emergency,
            }
        )
    return vol.Schema(
        {
            vol.Required(
                CONF_BOILER_SWITCH, description=_suggested(defaults, CONF_BOILER_SWITCH)
            ): switch_selector,
            vol.Required(
                CONF_COLD_TOLERANCE,
                default=defaults.get(CONF_COLD_TOLERANCE, DEFAULT_COLD_TOLERANCE),
            ): _number_selector(0, 2, 0.1, "°C"),
            vol.Required(
                CONF_HOT_TOLERANCE,
                default=defaults.get(CONF_HOT_TOLERANCE, DEFAULT_HOT_TOLERANCE),
            ): _number_selector(0, 2, 0.1, "°C"),
            vol.Required(
                CONF_MIN_CYCLE, default=defaults.get(CONF_MIN_CYCLE, DEFAULT_MIN_CYCLE)
            ): _number_selector(0, 30, 1, "min"),
            **emergency,
        }
    )


def _room_schema(defaults: dict[str, Any], add_another: bool) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_ROOM_NAME, description=_suggested(defaults, CONF_ROOM_NAME)): str,
            vol.Required(
                CONF_ROOM_CLIMATE, description=_suggested(defaults, CONF_ROOM_CLIMATE)
            ): _entity_selector("climate"),
            vol.Required(
                CONF_ROOM_DIRECT, default=defaults.get(CONF_ROOM_DIRECT, False)
            ): bool,
            vol.Optional(
                CONF_ROOM_VALVES, description=_suggested(defaults, CONF_ROOM_VALVES)
            ): _entity_selector("climate", multiple=True),
            vol.Required(
                CONF_ROOM_SENSOR, description=_suggested(defaults, CONF_ROOM_SENSOR)
            ): _entity_selector("sensor", device_class="temperature"),
            vol.Optional(
                CONF_ROOM_HUMIDITY_SENSOR,
                description=_suggested(defaults, CONF_ROOM_HUMIDITY_SENSOR),
            ): _entity_selector("sensor", device_class="humidity"),
            vol.Optional(
                CONF_ROOM_BATTERIES, description=_suggested(defaults, CONF_ROOM_BATTERIES)
            ): _entity_selector("sensor", multiple=True, device_class="battery"),
            vol.Optional(
                CONF_ROOM_WINDOWS, description=_suggested(defaults, CONF_ROOM_WINDOWS)
            ): _entity_selector("binary_sensor", multiple=True),
            vol.Required(CONF_ADD_ANOTHER, default=add_another): bool,
        }
    )


def _presence_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_PERSONS, description=_suggested(defaults, CONF_PERSONS)
            ): _entity_selector("person", multiple=True),
            vol.Required(
                CONF_AWAY_DELAY, default=defaults.get(CONF_AWAY_DELAY, DEFAULT_AWAY_DELAY)
            ): _number_selector(0, 240, 1, "min"),
            vol.Optional(CONF_NOTIFY, description=_suggested(defaults, CONF_NOTIFY)): str,
            vol.Required(
                CONF_NOTIFY_WINDOWS, default=defaults.get(CONF_NOTIFY_WINDOWS, True)
            ): bool,
            vol.Required(
                CONF_NOTIFY_BATTERY, default=defaults.get(CONF_NOTIFY_BATTERY, True)
            ): bool,
            vol.Required(
                CONF_NOTIFY_SENSOR_FAILURE,
                default=defaults.get(CONF_NOTIFY_SENSOR_FAILURE, True),
            ): bool,
            vol.Required(
                CONF_NOTIFY_NOT_HEATING,
                default=defaults.get(CONF_NOTIFY_NOT_HEATING, True),
            ): bool,
            vol.Required(
                CONF_NOTIFY_RUNTIME_WARNING,
                default=defaults.get(CONF_NOTIFY_RUNTIME_WARNING, True),
            ): bool,
            vol.Required(
                CONF_BATTERY_THRESHOLD,
                default=defaults.get(CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD),
            ): _number_selector(5, 50, 1, "%"),
        }
    )


def _automation_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_ENABLE_MODE_APPLY, default=defaults.get(CONF_ENABLE_MODE_APPLY, True)
            ): bool,
            vol.Required(
                CONF_ENABLE_SLIDER_SYNC, default=defaults.get(CONF_ENABLE_SLIDER_SYNC, True)
            ): bool,
            vol.Required(
                CONF_ENABLE_PRESENCE, default=defaults.get(CONF_ENABLE_PRESENCE, True)
            ): bool,
            vol.Required(
                CONF_ENABLE_AWAY_TARGET, default=defaults.get(CONF_ENABLE_AWAY_TARGET, True)
            ): bool,
            vol.Required(
                CONF_ENABLE_MASTER, default=defaults.get(CONF_ENABLE_MASTER, True)
            ): bool,
            vol.Required(
                CONF_APPLY_INTERVAL,
                default=defaults.get(CONF_APPLY_INTERVAL, APPLY_INTERVAL_MINUTES),
            ): _number_selector(1, 240, 1, "min"),
            vol.Required(
                CONF_MAX_RUNTIME_HOURS,
                default=defaults.get(CONF_MAX_RUNTIME_HOURS, DEFAULT_MAX_RUNTIME_HOURS),
            ): _number_selector(0, 24, 0.5, "h"),
            vol.Required(
                CONF_MASTER_SETTLE_SECONDS,
                default=defaults.get(CONF_MASTER_SETTLE_SECONDS, MASTER_SETTLE_SECONDS),
            ): _number_selector(0, 60, 1, "s"),
            vol.Required(
                CONF_VERIFY_SECONDS,
                default=defaults.get(CONF_VERIFY_SECONDS, VERIFY_SECONDS),
            ): _number_selector(10, 600, 10, "s"),
            vol.Required(
                CONF_VERIFY_RETRIES,
                default=defaults.get(CONF_VERIFY_RETRIES, MAX_RETRIES),
            ): _number_selector(0, 10, 1, "retries"),
            vol.Required(
                CONF_SLOW_SENSORS, default=defaults.get(CONF_SLOW_SENSORS, False)
            ): bool,
            vol.Required(
                CONF_BATTERY_CHECK_HOUR,
                default=defaults.get(CONF_BATTERY_CHECK_HOUR, DEFAULT_BATTERY_CHECK_HOUR),
            ): _number_selector(0, 23, 1, "h"),
            vol.Required(
                CONF_BATTERY_CHECK_MINUTE,
                default=defaults.get(CONF_BATTERY_CHECK_MINUTE, DEFAULT_BATTERY_CHECK_MINUTE),
            ): _number_selector(0, 59, 1, "min"),
        }
    )


def _window_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_ENABLE_WINDOWS, default=defaults.get(CONF_ENABLE_WINDOWS, True)
            ): bool,
            vol.Required(
                CONF_WINDOW_CONTACT_SECONDS,
                default=defaults.get(CONF_WINDOW_CONTACT_SECONDS, WINDOW_CONTACT_SECONDS),
            ): _number_selector(1, 120, 1, "s"),
            vol.Required(
                CONF_WINDOW_DROP_DEGREES,
                default=defaults.get(CONF_WINDOW_DROP_DEGREES, WINDOW_DROP_DEGREES),
            ): _number_selector(0.1, 5, 0.1, "°C"),
            vol.Required(
                CONF_WINDOW_DROP_MINUTES,
                default=defaults.get(CONF_WINDOW_DROP_MINUTES, WINDOW_DROP_MINUTES),
            ): _number_selector(1, 60, 1, "min"),
            vol.Required(
                CONF_WINDOW_MIN_PAUSE_MINUTES,
                default=defaults.get(CONF_WINDOW_MIN_PAUSE_MINUTES, WINDOW_MIN_PAUSE_MINUTES),
            ): _number_selector(1, 180, 1, "min"),
            vol.Required(
                CONF_WINDOW_MAX_PAUSE_MINUTES,
                default=defaults.get(CONF_WINDOW_MAX_PAUSE_MINUTES, WINDOW_MAX_PAUSE_MINUTES),
            ): _number_selector(1, 360, 1, "min"),
        }
    )


def _schedule_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_SCHEDULE_ACTION,
                default=defaults.get(CONF_SCHEDULE_ACTION, SCHEDULE_ACTION_HEATING),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[SCHEDULE_ACTION_MODE, SCHEDULE_ACTION_HEATING],
                    translation_key=CONF_SCHEDULE_ACTION,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
        }
    )


def _dashboard_schema(defaults: dict[str, Any], with_regenerate: bool) -> vol.Schema:
    schema: dict[Any, Any] = {
        vol.Required(
            CONF_LANGUAGE, default=defaults.get(CONF_LANGUAGE, LANGUAGE_EN)
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[LANGUAGE_PT, LANGUAGE_EN],
                translation_key=CONF_LANGUAGE,
                mode=selector.SelectSelectorMode.LIST,
            )
        ),
        vol.Required(
            CONF_CREATE_DASHBOARD, default=defaults.get(CONF_CREATE_DASHBOARD, True)
        ): bool,
        vol.Required(
            CONF_DASHBOARD_TITLE,
            default=defaults.get(CONF_DASHBOARD_TITLE, defaults.get(CONF_NAME, DEFAULT_NAME)),
        ): str,
        vol.Required(
            CONF_DASHBOARD_STYLE, default=defaults.get(CONF_DASHBOARD_STYLE, STYLE_AUTO)
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[STYLE_AUTO, STYLE_ENHANCED, STYLE_STANDARD],
                translation_key=CONF_DASHBOARD_STYLE,
                mode=selector.SelectSelectorMode.LIST,
            )
        ),
    }
    if with_regenerate:
        schema[vol.Required(CONF_REGENERATE_DASHBOARD, default=False)] = bool
    return vol.Schema(schema)


def _thermosync_schema(
    defaults: dict[str, Any],
    rooms: list[dict[str, Any]],
    notify_services: list[str],
) -> vol.Schema:
    room_options = [
        {"value": room[CONF_ROOM_ID], "label": room[CONF_ROOM_NAME]}
        for room in rooms
        if room.get(CONF_ROOM_ID) and room.get(CONF_ROOM_NAME)
    ]
    return vol.Schema(
        {
            vol.Required(
                CONF_THERMOSYNC_ENABLED,
                default=defaults.get(CONF_THERMOSYNC_ENABLED, False),
            ): bool,
            vol.Optional(
                CONF_THERMOSYNC_WEATHER,
                description=_suggested(defaults, CONF_THERMOSYNC_WEATHER),
            ): _entity_selector("weather"),
            vol.Optional(
                CONF_THERMOSYNC_OUTDOOR_SENSOR,
                description=_suggested(defaults, CONF_THERMOSYNC_OUTDOOR_SENSOR),
            ): _entity_selector("sensor"),
            vol.Required(
                CONF_THERMOSYNC_ROOMS,
                default=defaults.get(
                    CONF_THERMOSYNC_ROOMS, [option["value"] for option in room_options]
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=room_options,
                    multiple=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_THERMOSYNC_NOTIFY_ENABLED,
                default=defaults.get(CONF_THERMOSYNC_NOTIFY_ENABLED, True),
            ): bool,
            vol.Optional(
                CONF_THERMOSYNC_NOTIFY,
                description=_suggested(defaults, CONF_THERMOSYNC_NOTIFY),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {"value": "", "label": "None"},
                        *[
                            {
                                "value": f"notify.{service}",
                                "label": service.removeprefix("mobile_app_"),
                            }
                            for service in notify_services
                        ],
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


def _dashboard_defaults(defaults: dict[str, Any], hass: HomeAssistant) -> dict[str, Any]:
    language = defaults.get(CONF_LANGUAGE)
    if language not in (LANGUAGE_EN, LANGUAGE_PT):
        language = LANGUAGE_PT if (hass.config.language or "").lower().startswith("pt") else LANGUAGE_EN
    return {**defaults, CONF_LANGUAGE: language}


# ---------- validation ----------


def _platform_of(hass: HomeAssistant, entity_id: str) -> str | None:
    entry = er.async_get(hass).async_get(entity_id)
    return entry.platform if entry else None


def _validate_boiler(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    climate = user_input.get(CONF_BOILER_CLIMATE)
    if climate and _platform_of(hass, climate) == BETTER_THERMOSTAT_DOMAIN:
        errors[CONF_BOILER_CLIMATE] = "boiler_is_room"
    pin = (user_input.get(CONF_EMERGENCY_PIN) or "").strip()
    if pin and not (pin.isascii() and pin.isdigit() and 4 <= len(pin) <= 8):
        errors[CONF_EMERGENCY_PIN] = "invalid_pin"
    user_input[CONF_EMERGENCY_PIN] = pin
    return errors


def _validate_room(
    hass: HomeAssistant, user_input: dict[str, Any], rooms: list[dict[str, Any]]
) -> dict[str, str]:
    errors: dict[str, str] = {}
    name = user_input[CONF_ROOM_NAME].strip()
    if not name or any(r[CONF_ROOM_NAME].lower() == name.lower() for r in rooms):
        errors[CONF_ROOM_NAME] = "duplicate_room"
    climate = user_input[CONF_ROOM_CLIMATE]
    direct = bool(user_input.get(CONF_ROOM_DIRECT, False))
    valves = [climate] if direct else list(user_input.get(CONF_ROOM_VALVES) or [])
    user_input[CONF_ROOM_VALVES] = valves
    if not valves:
        errors[CONF_ROOM_VALVES] = "no_valves"
    elif sum(len(r[CONF_ROOM_VALVES]) for r in rooms) + len(valves) > MAX_VALVES:
        errors["base"] = "too_many_valves"
    if any(v in r[CONF_ROOM_VALVES] for r in rooms for v in valves):
        errors[CONF_ROOM_VALVES] = "valve_in_use"
    if any(r[CONF_ROOM_CLIMATE] == climate for r in rooms):
        errors[CONF_ROOM_CLIMATE] = "climate_in_use"
    elif direct and _platform_of(hass, climate) == BETTER_THERMOSTAT_DOMAIN:
        errors[CONF_ROOM_CLIMATE] = "direct_is_better_thermostat"
    elif not direct and _platform_of(hass, climate) not in (None, BETTER_THERMOSTAT_DOMAIN):
        errors[CONF_ROOM_CLIMATE] = "not_better_thermostat"
    return errors


def _validate_notify(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, str]:
    service = (user_input.get(CONF_NOTIFY) or "").strip()
    if not service:
        return {}
    name = service.removeprefix("notify.")
    if not hass.services.has_service("notify", name):
        return {CONF_NOTIFY: "notify_not_found"}
    user_input[CONF_NOTIFY] = f"notify.{name}"
    return {}


def _validate_schedule(user_input: dict[str, Any]) -> dict[str, str]:
    user_input.setdefault(CONF_SCHEDULE_ACTION, SCHEDULE_ACTION_HEATING)
    return {}


def _build_room(
    user_input: dict[str, Any], rooms: list[dict[str, Any]], keep_id: str | None
) -> dict[str, Any]:
    room_id = keep_id or slugify(user_input[CONF_ROOM_NAME]) or "room"
    used = {r[CONF_ROOM_ID] for r in rooms}
    base, index = room_id, 2
    while room_id in used:
        room_id = f"{base}_{index}"
        index += 1
    return {
        CONF_ROOM_ID: room_id,
        CONF_ROOM_NAME: user_input[CONF_ROOM_NAME].strip(),
        CONF_ROOM_CLIMATE: user_input[CONF_ROOM_CLIMATE],
        CONF_ROOM_DIRECT: bool(user_input.get(CONF_ROOM_DIRECT, False)),
        CONF_ROOM_VALVES: list(user_input.get(CONF_ROOM_VALVES) or []),
        CONF_ROOM_SENSOR: user_input[CONF_ROOM_SENSOR],
        CONF_ROOM_HUMIDITY_SENSOR: user_input.get(CONF_ROOM_HUMIDITY_SENSOR),
        CONF_ROOM_BATTERIES: list(user_input.get(CONF_ROOM_BATTERIES) or []),
        CONF_ROOM_WINDOWS: list(user_input.get(CONF_ROOM_WINDOWS) or []),
    }


def _room_placeholders(rooms: list[dict[str, Any]]) -> dict[str, str]:
    used = sum(len(r[CONF_ROOM_VALVES]) for r in rooms)
    return {
        "room_number": str(len(rooms) + 1),
        "valves_used": str(used),
        "valves_max": str(MAX_VALVES),
    }


def _valves_left(rooms: list[dict[str, Any]]) -> int:
    return MAX_VALVES - sum(len(r[CONF_ROOM_VALVES]) for r in rooms)


# ---------- config flow ----------


class AquecimentoNinjasConfigFlow(ConfigFlow, domain=DOMAIN):
    """Installation wizard."""

    VERSION = 3
    MINOR_VERSION = 2

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._rooms: list[dict[str, Any]] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AquecimentoNinjasOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if BETTER_THERMOSTAT_DOMAIN not in self.hass.config.components:
            return self.async_abort(reason="better_thermostat_missing")
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_boiler()
        return self.async_show_form(step_id="user", data_schema=_user_schema(self._data))

    async def async_step_boiler(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        mode = self._data[CONF_BOILER_MODE]
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_boiler(self.hass, user_input)
            if not errors:
                self._data.update(user_input)
                return await self.async_step_room()
        return self.async_show_form(
            step_id="boiler",
            data_schema=_boiler_schema(mode, user_input or self._data),
            errors=errors,
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_room(self.hass, user_input, self._rooms)
            if not errors:
                self._rooms.append(_build_room(user_input, self._rooms, None))
                if user_input[CONF_ADD_ANOTHER] and _valves_left(self._rooms) > 0:
                    return self.async_show_form(
                        step_id="room",
                        data_schema=_room_schema({}, add_another=False),
                        description_placeholders=_room_placeholders(self._rooms),
                    )
                return await self.async_step_presence()
        return self.async_show_form(
            step_id="room",
            data_schema=_room_schema(user_input or {}, add_another=False),
            errors=errors,
            description_placeholders=_room_placeholders(self._rooms),
        )

    async def async_step_presence(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_notify(self.hass, user_input)
            if not errors:
                self._data.update(user_input)
                return await self.async_step_automation()
        return self.async_show_form(
            step_id="presence",
            data_schema=_presence_schema(user_input or self._data),
            errors=errors,
        )

    async def async_step_automation(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_windows()
        return self.async_show_form(
            step_id="automation", data_schema=_automation_schema(self._data)
        )

    async def async_step_windows(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_schedule()
        return self.async_show_form(
            step_id="windows", data_schema=_window_schema(self._data)
        )

    async def async_step_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_schedule(user_input)
            if not errors:
                self._data.update(user_input)
                return await self.async_step_dashboard()
        return self.async_show_form(
            step_id="schedule", data_schema=_schedule_schema(user_input or self._data), errors=errors
        )

    async def async_step_dashboard(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            self._data[CONF_ROOMS] = self._rooms
            return self.async_create_entry(title=self._data[CONF_NAME], data=self._data)
        return self.async_show_form(
            step_id="dashboard",
            data_schema=_dashboard_schema(_dashboard_defaults(self._data, self.hass), False),
        )


# ---------- options flow ----------


class AquecimentoNinjasOptionsFlow(OptionsFlow):
    """Change the configuration after installation."""

    def __init__(self) -> None:
        self._rooms: list[dict[str, Any]] = []
        self._old_rooms: list[dict[str, Any]] = []

    @property
    def _config(self) -> dict[str, Any]:
        return merged_config(self.config_entry)

    def _save(self, changes: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "presence", "automation", "windows", "schedule", "delete_schedules",
                "boiler", "trv_valves", "rooms", "dashboard", "thermosync",
            ],
        )

    async def async_step_thermosync(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            service = (user_input.get(CONF_THERMOSYNC_NOTIFY) or "").strip()
            if service:
                name = service.removeprefix("notify.")
                if not name.startswith("mobile_app_") or not self.hass.services.has_service(
                    "notify", name
                ):
                    errors[CONF_THERMOSYNC_NOTIFY] = "mobile_notify_not_found"
                else:
                    user_input[CONF_THERMOSYNC_NOTIFY] = f"notify.{name}"
            if not errors:
                user_input.setdefault(CONF_THERMOSYNC_WEATHER, "")
                user_input.setdefault(CONF_THERMOSYNC_ROOMS, [])
                user_input.setdefault(CONF_THERMOSYNC_NOTIFY, "")
                return self._save(user_input)
        return self.async_show_form(
            step_id="thermosync",
            data_schema=_thermosync_schema(
                user_input or self._config,
                list(self._config.get(CONF_ROOMS, [])),
                sorted(
                    service
                    for service in self.hass.services.async_services().get("notify", {})
                    if service.startswith("mobile_app_")
                ),
            ),
            errors=errors,
        )

    def _scheduler_entities(self) -> list[str]:
        registry = er.async_get(self.hass)
        return sorted(
            entry.entity_id
            for entry in registry.entities.values()
            if entry.domain == "switch" and entry.platform == "scheduler"
        )

    async def async_step_delete_schedules(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            schedule_ids = self._scheduler_entities()
            if not schedule_ids:
                return self.async_abort(reason="no_schedules_found")
            if not self.hass.services.has_service("scheduler", "remove"):
                return self.async_abort(reason="scheduler_not_loaded")
            return self.async_show_form(
                step_id="delete_schedules",
                data_schema=vol.Schema(
                    {vol.Required("confirm_delete", default=False): bool}
                ),
                description_placeholders={"count": str(len(schedule_ids))},
            )

        if not user_input.get("confirm_delete"):
            return self.async_abort(reason="delete_cancelled")

        schedule_ids = self._scheduler_entities()
        if not schedule_ids:
            return self.async_abort(reason="no_schedules_found")
        if not self.hass.services.has_service("scheduler", "remove"):
            return self.async_abort(reason="scheduler_not_loaded")

        removed = 0
        failed = 0
        for entity_id in schedule_ids:
            try:
                await self.hass.services.async_call(
                    "scheduler",
                    "remove",
                    {"entity_id": entity_id},
                    blocking=True,
                )
                removed += 1
            except HomeAssistantError:
                failed += 1

        return self.async_abort(
            reason="schedules_remove_partial" if failed else "schedules_removed",
            description_placeholders={"removed": str(removed), "failed": str(failed)},
        )

    async def async_step_presence(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_notify(self.hass, user_input)
            if not errors:
                user_input.setdefault(CONF_PERSONS, [])
                user_input.setdefault(CONF_NOTIFY, "")
                return self._save(user_input)
        return self.async_show_form(
            step_id="presence",
            data_schema=_presence_schema(user_input or self._config),
            errors=errors,
        )

    async def async_step_automation(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        return self.async_show_form(
            step_id="automation", data_schema=_automation_schema(self._config)
        )

    async def async_step_windows(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        return self.async_show_form(
            step_id="windows", data_schema=_window_schema(self._config)
        )

    async def async_step_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_schedule(user_input)
            if not errors:
                return self._save({**user_input, CONF_REGENERATE_DASHBOARD: True})
        return self.async_show_form(
            step_id="schedule",
            data_schema=_schedule_schema(user_input or self._config),
            errors=errors,
        )

    async def async_step_boiler(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        mode = self._config[CONF_BOILER_MODE]
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_boiler(self.hass, user_input)
            if not errors:
                user_input.setdefault(CONF_BOILER_SWITCH, None)
                return self._save({**user_input, CONF_REGENERATE_DASHBOARD: True})
        return self.async_show_form(
            step_id="boiler",
            data_schema=_boiler_schema(mode, user_input or self._config),
            errors=errors,
        )

    async def async_step_rooms(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._old_rooms = list(self._config.get(CONF_ROOMS, []))
        self._rooms = []
        return await self.async_step_room()

    async def async_step_trv_valves(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        return self.async_show_form(
            step_id="trv_valves",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_TRV_DANFOSS_ECO_SEQUENCE,
                        default=bool(self._config.get(CONF_TRV_DANFOSS_ECO_SEQUENCE, False)),
                    ): bool
                }
            ),
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        index = len(self._rooms)
        old = self._old_rooms[index] if index < len(self._old_rooms) else None
        if user_input is not None:
            errors = _validate_room(self.hass, user_input, self._rooms)
            if not errors:
                keep_id = old[CONF_ROOM_ID] if old else None
                self._rooms.append(_build_room(user_input, self._rooms, keep_id))
                if not (user_input[CONF_ADD_ANOTHER] and _valves_left(self._rooms) > 0):
                    return self._save(
                        {CONF_ROOMS: self._rooms, CONF_REGENERATE_DASHBOARD: True}
                    )
                index = len(self._rooms)
                old = self._old_rooms[index] if index < len(self._old_rooms) else None
                user_input = None
        defaults = user_input or old or {}
        more = index + 1 < len(self._old_rooms)
        return self.async_show_form(
            step_id="room",
            data_schema=_room_schema(defaults, add_another=more),
            errors=errors,
            description_placeholders=_room_placeholders(self._rooms),
        )

    async def async_step_dashboard(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        return self.async_show_form(
            step_id="dashboard",
            data_schema=_dashboard_schema(_dashboard_defaults(self._config, self.hass), True),
        )
