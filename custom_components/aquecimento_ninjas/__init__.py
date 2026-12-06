"""Aquecimento Ninjas: per-room heating with Better Thermostat."""

from __future__ import annotations

import importlib
import logging

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
import voluptuous as vol

from .const import (
    CONF_BETA_LABS,
    CONF_COLD_TOLERANCE,
    CONF_CREATE_DASHBOARD,
    CONF_MIGRATE_BETA_TO_MAIN,
    CONF_REGENERATE_DASHBOARD,
    CONF_THERMOSYNC_ENABLED,
    CONF_SCHEDULE_ACTION,
    CONF_SCHEDULE_ENTITY,
    CONF_SCHEDULE_ENABLED,
    CONF_SCHEDULER_TYPE,
    DEFAULT_COLD_TOLERANCE,
    DOMAIN,
    PLATFORMS,
    SCHEDULE_ACTION_HEATING,
    SCHEDULER_CARD,
    SCHEDULER_ENTITY,
    VERSION,
)
from .controller import HeatingController
from .calibration import CalibrationManager
from .thermosync import ThermoSyncCoordinator
from .dashboard import (
    async_remove_beta_dashboard,
    async_remove_dashboard,
    async_remove_thermosync_dashboard,
    async_setup_dashboard,
    async_setup_thermosync_dashboard,
    async_unload_beta_dashboard,
    async_unload_dashboard,
    async_unload_thermosync_dashboard,
)

_LOGGER = logging.getLogger(__name__)

type AquecimentoConfigEntry = ConfigEntry[HeatingController]

SERVICE_CREATE_DASHBOARD = "create_dashboard"
SERVICE_START_BOOST = "start_boost"
SERVICE_STOP_BOOST = "stop_boost"
SERVICE_START_CALIBRATION = "start_calibration"
SERVICE_CANCEL_CALIBRATION = "cancel_calibration"


async def async_migrate_entry(hass: HomeAssistant, entry: AquecimentoConfigEntry) -> bool:
    """Migrate existing installations to the current option defaults."""
    if entry.version > 3:
        return False
    options = dict(entry.options)
    if entry.version < 3:
        options[CONF_SCHEDULE_ACTION] = SCHEDULE_ACTION_HEATING
        options[CONF_MIGRATE_BETA_TO_MAIN] = bool(options.get(CONF_BETA_LABS, False))
        options[CONF_BETA_LABS] = False
        options[CONF_REGENERATE_DASHBOARD] = True
    if entry.version < 3 or entry.minor_version < 2:
        # Better Thermostat's 0.3 °C tolerance must trigger valves before the boiler.
        cold = options.get(CONF_COLD_TOLERANCE, entry.data.get(CONF_COLD_TOLERANCE, 0.3))
        options[CONF_COLD_TOLERANCE] = max(float(cold), DEFAULT_COLD_TOLERANCE)
    hass.config_entries.async_update_entry(
        entry, options=options, version=3, minor_version=2
    )
    return True


def _import_platforms() -> None:
    for platform in PLATFORMS:
        importlib.import_module(f".{platform.value}", __package__)


async def async_setup_entry(hass: HomeAssistant, entry: AquecimentoConfigEntry) -> bool:
    """Set up the integration from a config entry."""
    await hass.async_add_import_executor_job(_import_platforms)
    dashboard_version_store = Store(
        hass, 1, f"{DOMAIN}_{entry.entry_id}_dashboard_version"
    )
    stored_dashboard_version = await dashboard_version_store.async_load()
    dashboard_version_changed = (
        not isinstance(stored_dashboard_version, dict)
        or stored_dashboard_version.get("version") != VERSION
    )
    options = dict(entry.options)
    force_dashboard = (
        bool(options.pop(CONF_REGENERATE_DASHBOARD, False)) or dashboard_version_changed
    )
    promote_beta = bool(options.pop(CONF_MIGRATE_BETA_TO_MAIN, False))
    if options.get(CONF_BETA_LABS):
        options[CONF_BETA_LABS] = False
    if options != entry.options:
        hass.config_entries.async_update_entry(entry, options=options)

    controller = HeatingController(hass, entry)
    entry.runtime_data = controller
    if controller.config.get(CONF_THERMOSYNC_ENABLED, False):
        controller.thermosync_coordinator = ThermoSyncCoordinator(hass, controller)
        await controller.thermosync_coordinator.async_load_notification_state()
        controller.calibration = CalibrationManager(hass, controller)
        await controller.calibration.async_load()
    if not hass.data.get(f"{DOMAIN}_schedule_ws_registered"):
        websocket_api.async_register_command(hass, websocket_get_schedule)
        websocket_api.async_register_command(hass, websocket_select_schedule)
        websocket_api.async_register_command(hass, websocket_set_schedule_enabled)
        hass.data[f"{DOMAIN}_schedule_ws_registered"] = True

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_stale_entities(hass, entry, controller)
    if coordinator := getattr(controller, "thermosync_coordinator", None):
        coordinator.async_start()
        await coordinator.async_refresh()

    controller.async_start()
    if controller.multizone_enabled:
        controller.request_multizone_update()
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    if controller.config.get(CONF_CREATE_DASHBOARD, True) or promote_beta:
        dashboard_ready = await async_setup_dashboard(
            hass, entry, force=force_dashboard or promote_beta
        )
        if dashboard_ready and dashboard_version_changed:
            try:
                await dashboard_version_store.async_save({"version": VERSION})
            except Exception:  # noqa: BLE001 - retry dashboard regeneration next startup
                _LOGGER.warning("Could not save dashboard version marker; it will be retried")
    await async_setup_thermosync_dashboard(hass, entry)
    await async_remove_beta_dashboard(hass)

    _async_register_services(hass)
    return True


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/schedule/get"})
@websocket_api.async_response
async def websocket_get_schedule(hass: HomeAssistant, connection, msg: dict) -> None:
    """Return the schedule helper currently used by the integration."""
    entries = hass.config_entries.async_entries(DOMAIN)
    config = {**entries[0].data, **entries[0].options} if entries else {}
    connection.send_result(msg["id"], {
        "entity_id": config.get(CONF_SCHEDULE_ENTITY, ""),
        "enabled": config.get(CONF_SCHEDULE_ENABLED, True),
    })


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/schedule/set_enabled",
        vol.Required("enabled"): bool,
    }
)
@websocket_api.async_response
async def websocket_set_schedule_enabled(hass: HomeAssistant, connection, msg: dict) -> None:
    """Enable or disable schedule control of the heating system."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], "not_found", "Aquecimento Ninjas is not configured")
        return

    entry = entries[0]
    enabled = msg["enabled"]
    options = dict(entry.options)
    options[CONF_SCHEDULE_ENABLED] = enabled
    if options != entry.options:
        hass.data.setdefault(f"{DOMAIN}_schedule_option_updates", set()).add(entry.entry_id)
        hass.config_entries.async_update_entry(entry, options=options)
        entry.runtime_data.update_schedule_config()
    connection.send_result(msg["id"], {"enabled": enabled})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/schedule/select",
        vol.Required("entity_id"): str,
    }
)
@websocket_api.async_response
async def websocket_select_schedule(hass: HomeAssistant, connection, msg: dict) -> None:
    """Select a native Schedule helper for heating control."""
    entity_id = msg["entity_id"]
    registry_entry = er.async_get(hass).async_get(entity_id)
    if (
        entity_id
        and (
            not entity_id.startswith("schedule.")
            or hass.states.get(entity_id) is None
            or registry_entry is None
            or registry_entry.platform != "schedule"
        )
    ):
        connection.send_error(msg["id"], "invalid_entity", "Select an existing Schedule helper")
        return

    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], "not_found", "Aquecimento Ninjas is not configured")
        return

    entry = entries[0]
    options = dict(entry.options)
    if entity_id:
        options.update({CONF_SCHEDULE_ENTITY: entity_id, CONF_SCHEDULER_TYPE: SCHEDULER_ENTITY})
    else:
        options.update({CONF_SCHEDULE_ENTITY: "", CONF_SCHEDULER_TYPE: SCHEDULER_CARD})
    if options != entry.options:
        hass.data.setdefault(f"{DOMAIN}_schedule_option_updates", set()).add(entry.entry_id)
        hass.config_entries.async_update_entry(entry, options=options)
        entry.runtime_data.update_schedule_config()
    connection.send_result(msg["id"], {"success": True})


async def async_unload_entry(hass: HomeAssistant, entry: AquecimentoConfigEntry) -> bool:
    """Unload a config entry."""
    if calibration := getattr(entry.runtime_data, "calibration", None):
        await calibration.async_stop()
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.async_stop()
        if coordinator := getattr(entry.runtime_data, "thermosync_coordinator", None):
            await coordinator.async_stop()
        async_unload_dashboard(hass)
        async_unload_beta_dashboard(hass)
        async_unload_thermosync_dashboard(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: AquecimentoConfigEntry) -> None:
    """Delete the generated dashboard when the integration is removed."""
    await async_remove_dashboard(hass)
    await async_remove_beta_dashboard(hass)
    await async_remove_thermosync_dashboard(hass)


async def _async_update_listener(hass: HomeAssistant, entry: AquecimentoConfigEntry) -> None:
    pending = hass.data.get(f"{DOMAIN}_schedule_option_updates", set())
    if entry.entry_id in pending:
        pending.discard(entry.entry_id)
        return
    if entry.runtime_data.update_schedule_config():
        return
    await hass.config_entries.async_reload(entry.entry_id)


def _remove_stale_entities(
    hass: HomeAssistant, entry: ConfigEntry, controller: HeatingController
) -> None:
    """Remove entities of rooms that no longer exist."""
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.unique_id not in controller.unique_ids:
            registry.async_remove(reg_entry.entity_id)


def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_CREATE_DASHBOARD):
        return

    def _loaded() -> list[AquecimentoConfigEntry]:
        return [
            e for e in hass.config_entries.async_entries(DOMAIN)
            if e.state is ConfigEntryState.LOADED
        ]

    def _float(value: object) -> float | None:
        try:
            return float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    async def _create_dashboard(call: ServiceCall) -> None:
        for entry in _loaded():
            await async_setup_dashboard(hass, entry, force=True)

    async def _start_boost(call: ServiceCall) -> None:
        for entry in _loaded():
            await entry.runtime_data.async_start_boost(
                _float(call.data.get("hours")), _float(call.data.get("temperature"))
            )

    async def _stop_boost(call: ServiceCall) -> None:
        for entry in _loaded():
            await entry.runtime_data.async_stop_boost()

    async def _start_calibration(call: ServiceCall) -> None:
        for entry in _loaded():
            if calibration := getattr(entry.runtime_data, "calibration", None):
                await calibration.async_start()

    async def _cancel_calibration(call: ServiceCall) -> None:
        for entry in _loaded():
            if calibration := getattr(entry.runtime_data, "calibration", None):
                await calibration.async_cancel()

    hass.services.async_register(DOMAIN, SERVICE_CREATE_DASHBOARD, _create_dashboard)
    hass.services.async_register(DOMAIN, SERVICE_START_BOOST, _start_boost)
    hass.services.async_register(DOMAIN, SERVICE_STOP_BOOST, _stop_boost)
    hass.services.async_register(DOMAIN, SERVICE_START_CALIBRATION, _start_calibration)
    hass.services.async_register(DOMAIN, SERVICE_CANCEL_CALIBRATION, _cancel_calibration)
