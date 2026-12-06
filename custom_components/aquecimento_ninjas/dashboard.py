"""Creates the Aquecimento Ninjas dashboard.

Two layouts:
- enhanced: Mushroom cards (+ mini-graph cards when installed)
- standard: only built-in Home Assistant cards

Uses Home Assistant's internal Lovelace storage classes; if they change in a future
release the integration keeps working and only the dashboard creation is skipped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import (
    CONF_DASHBOARD_STYLE,
    CONF_DASHBOARD_TITLE,
    CONF_THERMOSYNC_ENABLED,
    CONF_THERMOSYNC_OUTDOOR_SENSOR,
    CONF_THERMOSYNC_ROOMS,
    CONF_THERMOSYNC_WEATHER,
    BETA_DASHBOARD_ID,
    BETA_DASHBOARD_URL,
    DASHBOARD_ID,
    DASHBOARD_URL,
    THERMOSYNC_DASHBOARD_ID,
    THERMOSYNC_DASHBOARD_URL,
    DOCS_URL,
    DOMAIN,
    STYLE_AUTO,
    STYLE_STANDARD,
    VERSION,
)
from .controller import HeatingController, Room

_LOGGER = logging.getLogger(__name__)

ICON = "mdi:radiator"

SCHEDULE_CARD_URL = "/aquecimento_ninjas/schedule-editor.js"
BETA_CARD_URL = "/aquecimento_ninjas/beta-dashboard.js"
MANUAL_URL = "/aquecimento_ninjas/manual.html"
MANUAL_PT_URL = "/aquecimento_ninjas/manual-pt.html"
MANUAL_ASSETS_URL = "/aquecimento_ninjas/manual-assets"
CHART_EXPORT_URL_PREFIX = "/aquecimento_ninjas/charts-export"
CHART_EXPORT_URL = f"{CHART_EXPORT_URL_PREFIX}-v2.0.13.js"
THERMOSYNC_CARD_URL = "/aquecimento_ninjas/thermosync-projection.js"
THERMOSYNC_HEADING = "# Ninjas ThermoSync"
EXCELJS_URL = "/aquecimento_ninjas/exceljs.min.js"
FFLATE_URL = "/aquecimento_ninjas/fflate.js"
LEGACY_AURA_CARD_URL = "/aquecimento_ninjas/AquecimentoNinjas.js"

CARD_RESOURCES = {
    "mushroom": "mushroom",
    "mini_graph": "mini-graph-card",
}

TEXTS: dict[str, dict[str, str]] = {
    "pt": {
        "heating": "Aquecimento",
        "schedule": "Horário",
        "maintenance": "Manutenção",
        "charts": "Gráficos",
        "boiler": "Caldeira",
        "boiler_reads": "Temperatura lida pela caldeira",
        "mode_presence": "Modo e presença",
        "multizone": "Multizone",
        "multizone_help": "Mantém a procura de calor até todas as divisões ativas atingirem o seu objetivo.",
        "heating_on": "Aquecimento ligado",
        "away": "Ausente",
        "mode": "Modo",
        "away_temp": "Temp. ausente",
        "boost": "Boost",
        "boost_on": "Boost ativo",
        "boost_off": "Boost desligado",
        "ends_at": "Termina às",
        "left": "faltam",
        "no_boost": "Sem boost em curso",
        "duration": "Duração (h)",
        "temperature": "Temperatura",
        "start_boost": "Iniciar boost",
        "start_boost_sub": "Liga o aquecimento · só divisões selecionadas",
        "stop_boost": "Parar boost",
        "stop_boost_sub": "Repõe o estado anterior",
        "half_hour": "30 min",
        "one_hour": "1 hora",
        "two_hours": "2 horas",
        "room_temp": "Temperatura",
        "target": "Objetivo",
        "use_for_boiler": "Usar na caldeira",
        "comfort": "Conforto",
        "eco": "Eco",
        "docs": "Documentação",
        "docs_sub": "Abrir no GitHub",
        "weekly_schedule": "Horário semanal",
        "valves": "Válvulas - comunicação, bateria e janelas",
        "last_cmd": "Último comando",
        "plan": "Objetivo",
        "sensor": "Sensor",
        "thermostat": "Termóstato",
        "r_comfort": "Conforto",
        "r_eco": "Eco",
        "r_manual": "Manual",
        "r_away": "Ausente",
        "r_boost": "Boost",
        "r_boost_off": "Boost (divisão desligada)",
        "r_window": "Janela aberta (em pausa)",
        "r_off": "Aquecimento desligado",
        "r_sensor_failed": "Sensor sem dados (eco)",
        "r_emergency": "Emergência",
        "ago": "atrás",
        "never": "nunca",
        "unconfirmed": "sem confirmação",
        "confirmation_failed": "falha na confirmação",
        "confirmed": "confirmado",
        "window_open": "Janela aberta",
        "window_closed": "Janela fechada",
        "summary": "Resumo",
        "current": "Temperaturas atuais",
        "balance": "Equilíbrio e leituras",
        "spread": "Mais quente ↔ mais fria",
        "last_reading": "Última leitura dos sensores",
        "history": "Histórico",
        "rooms_temp_24h": "Divisões - temperatura (24h)",
        "rooms_24h": "Divisões - temperatura e objetivo (24h)",
        "humidity_24h": "Humidade - divisões (24h)",
        "boiler_24h": "Caldeira - temperatura e objetivo (24h)",
        "sensors_24h": "Sensores de divisão (24h)",
        "weekly": "Temperaturas - média semanal",
        "humidity_weekly": "Humidade - média horária semanal",
        "boiler_hours": "Caldeira - horas ligada por dia (7 dias)",
        "battery_7d": "Bateria das válvulas (7 dias)",
        "windows_7d": "Janelas abertas (7 dias)",
        "battery_sensor": "Bateria",
        "window_sensor": "Janela",
        "average": "Média",
        "hours_on": "Horas ligada",
        "room_sensors": "Sensores de divisão",
        "temperatures": "Temperaturas conforto / eco",
        "diagnostics": "Diagnóstico",
        "window_temp": "Detetar janela pela queda de temperatura",
        "all_ok": "Tudo OK",
        "paused": "Em pausa (janela)",
        "sensor_problem": "Sensor sem dados · modo de emergência",
        "not_heating": "Não chega à temperatura",
        "emergency": "Emergência - ligar caldeira",
        "emergency_btn": "Ligar caldeira (pede PIN)",
        "beta_title": "Aquecimento - Beta Labs",
        "beta_subtitle": "Painel experimental",
    },
    "en": {
        "heating": "Heating",
        "schedule": "Schedule",
        "maintenance": "Maintenance",
        "charts": "Charts",
        "boiler": "Boiler",
        "boiler_reads": "Temperature read by the boiler",
        "mode_presence": "Mode and presence",
        "multizone": "Multizone",
        "multizone_help": "Keeps heat demand active until every participating room reaches its target.",
        "heating_on": "Heating on",
        "away": "Away",
        "mode": "Mode",
        "away_temp": "Away temp.",
        "boost": "Boost",
        "boost_on": "Boost active",
        "boost_off": "Boost off",
        "ends_at": "Ends at",
        "left": "left",
        "no_boost": "No boost running",
        "duration": "Duration (h)",
        "temperature": "Temperature",
        "start_boost": "Start boost",
        "start_boost_sub": "Turns heating on · selected rooms only",
        "stop_boost": "Stop boost",
        "stop_boost_sub": "Restores the previous state",
        "half_hour": "30 min",
        "one_hour": "1 hour",
        "two_hours": "2 hours",
        "room_temp": "Temperature",
        "target": "Target",
        "use_for_boiler": "Use for boiler",
        "comfort": "Comfort",
        "eco": "Eco",
        "docs": "Documentation",
        "docs_sub": "Open on GitHub",
        "weekly_schedule": "Weekly schedule",
        "valves": "Valves - communication, battery and windows",
        "last_cmd": "Last command",
        "plan": "Target",
        "sensor": "Sensor",
        "thermostat": "Thermostat",
        "r_comfort": "Comfort",
        "r_eco": "Eco",
        "r_manual": "Manual",
        "r_away": "Away",
        "r_boost": "Boost",
        "r_boost_off": "Boost (room off)",
        "r_window": "Window open (paused)",
        "r_off": "Heating off",
        "r_sensor_failed": "Sensor not reporting (eco)",
        "r_emergency": "Emergency",
        "ago": "ago",
        "never": "never",
        "unconfirmed": "unconfirmed",
        "confirmation_failed": "confirmation failed",
        "confirmed": "confirmed",
        "window_open": "Window open",
        "window_closed": "Window closed",
        "summary": "Summary",
        "current": "Current temperatures",
        "balance": "Balance and readings",
        "spread": "Warmest ↔ coldest",
        "last_reading": "Last sensor reading",
        "history": "History",
        "rooms_temp_24h": "Rooms - temperature (24h)",
        "rooms_24h": "Rooms - temperature and target (24h)",
        "humidity_24h": "Humidity - rooms (24h)",
        "boiler_24h": "Boiler - temperature and target (24h)",
        "sensors_24h": "Room sensors (24h)",
        "weekly": "Temperatures - weekly average",
        "humidity_weekly": "Humidity - weekly hourly average",
        "boiler_hours": "Boiler - hours on per day (7 days)",
        "battery_7d": "Valve batteries (7 days)",
        "windows_7d": "Open windows (7 days)",
        "battery_sensor": "Battery",
        "window_sensor": "Window",
        "average": "Average",
        "hours_on": "Hours on",
        "room_sensors": "Room sensors",
        "temperatures": "Comfort / eco temperatures",
        "diagnostics": "Diagnostics",
        "window_temp": "Detect window by temperature drop",
        "all_ok": "All OK",
        "paused": "Paused (window)",
        "sensor_problem": "Sensor not reporting · emergency mode",
        "not_heating": "Not reaching target",
        "emergency": "Emergency - boiler on",
        "emergency_btn": "Boiler on (asks for PIN)",
        "beta_title": "Aquecimento - Beta Labs",
        "beta_subtitle": "Experimental dashboard",
    },
}


_REASONS = (
    "comfort", "eco", "manual", "away", "boost", "boost_off",
    "window", "off", "sensor_failed", "emergency",
)


# ---------- Lovelace plumbing ----------


def _lovelace_data(hass: HomeAssistant) -> Any:
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA

        return hass.data.get(LOVELACE_DATA)
    except ImportError:
        return hass.data.get("lovelace")


def _lovelace_dashboards(hass: HomeAssistant) -> dict[str, Any] | None:
    data = _lovelace_data(hass)
    if data is None:
        return None
    if isinstance(data, dict):
        return data.get("dashboards")
    return getattr(data, "dashboards", None)


async def _installed_cards(hass: HomeAssistant) -> set[str]:
    """Which optional custom cards are registered as Lovelace resources."""
    try:
        data = _lovelace_data(hass)
        resources = data.get("resources") if isinstance(data, dict) else getattr(data, "resources", None)
        if resources is None:
            return set()
        if hasattr(resources, "async_get_info"):
            await resources.async_get_info()
        urls = " ".join(str(item.get("url", "")) for item in resources.async_items())
    except Exception:  # noqa: BLE001 - internal API
        return set()
    cards = {name for name, marker in CARD_RESOURCES.items() if marker in urls}
    return cards


async def _register_module_card(
    hass: HomeAssistant, url: str, filename: str, registry_key: str
) -> None:
    """Serve a custom Lovelace module and register it as a resource."""
    if not hass.data.get(registry_key):
        module_path = Path(__file__).parent / "www" / filename
        await hass.http.async_register_static_paths(
            [StaticPathConfig(url, str(module_path), cache_headers=False)]
        )
        hass.data[registry_key] = True

    data = _lovelace_data(hass)
    resources = data.get("resources") if isinstance(data, dict) else getattr(data, "resources", None)
    if resources is None:
        raise RuntimeError("Lovelace resources are unavailable")
    if hasattr(resources, "async_get_info"):
        await resources.async_get_info()
    # The version query makes browsers fetch the new module after an update.
    versioned = f"{url}?v={VERSION}"
    existing = [
        item
        for item in resources.async_items()
        if str(item.get("url", "")).split("?")[0] == url
    ]
    if not existing:
        await resources.async_create_item({"res_type": "module", "url": versioned})
        return
    for item in existing:
        if item.get("url") != versioned and item.get("id"):
            await resources.async_update_item(
                item["id"], {"res_type": "module", "url": versioned}
            )


async def _register_schedule_card(hass: HomeAssistant) -> None:
    """Serve the schedule editor module and add it to Lovelace resources."""
    await _register_module_card(
        hass, SCHEDULE_CARD_URL, "schedule-editor.js", f"{DOMAIN}_schedule_card_static"
    )


async def _register_beta_card(hass: HomeAssistant) -> None:
    """Serve the integration-owned Beta Labs dashboard module."""
    await _register_module_card(
        hass, BETA_CARD_URL, "beta-dashboard.js", f"{DOMAIN}_beta_card_static"
    )


async def _register_manual_static(hass: HomeAssistant) -> None:
    """Serve the integration manual and its screenshots."""
    registry_key = f"{DOMAIN}_manual_static"
    if hass.data.get(registry_key):
        return
    www_path = Path(__file__).parent / "www"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(MANUAL_URL, str(www_path / "manual.html"), cache_headers=False),
            StaticPathConfig(
                MANUAL_PT_URL, str(www_path / "manual-pt.html"), cache_headers=False
            ),
            StaticPathConfig(
                MANUAL_ASSETS_URL, str(www_path / "manual-assets"), cache_headers=False
            ),
        ]
    )
    hass.data[registry_key] = True


async def _register_chart_export_card(hass: HomeAssistant) -> None:
    """Serve the chart export card and its local XLSX writer."""
    data = _lovelace_data(hass)
    resources = data.get("resources") if isinstance(data, dict) else getattr(data, "resources", None)
    if resources is not None and hasattr(resources, "async_delete_item"):
        try:
            if hasattr(resources, "async_get_info"):
                await resources.async_get_info()
            for item in resources.async_items():
                url = str(item.get("url", ""))
                if (
                    url.startswith(CHART_EXPORT_URL_PREFIX)
                    and url != CHART_EXPORT_URL
                    and item.get("id")
                ):
                    await resources.async_delete_item(item["id"])
        except Exception:  # noqa: BLE001 - internal Lovelace resource API may change
            _LOGGER.debug("Could not remove stale chart export resources", exc_info=True)

    await _register_module_card(
        hass, CHART_EXPORT_URL, "charts-export.js", f"{DOMAIN}_chart_export_static"
    )
    registry_key = f"{DOMAIN}_exceljs_static"
    if not hass.data.get(registry_key):
        www_path = Path(__file__).parent / "www"
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(EXCELJS_URL, str(www_path / "exceljs.min.js"), cache_headers=False),
                StaticPathConfig(FFLATE_URL, str(www_path / "fflate.js"), cache_headers=False),
            ]
        )
        hass.data[registry_key] = True


async def _unregister_legacy_aura_resource(hass: HomeAssistant) -> None:
    """Remove the full Aura module resource left by version 1.9.9.2."""
    data = _lovelace_data(hass)
    resources = data.get("resources") if isinstance(data, dict) else getattr(data, "resources", None)
    if resources is None or not hasattr(resources, "async_delete_item"):
        return
    try:
        if hasattr(resources, "async_get_info"):
            await resources.async_get_info()
        for item in resources.async_items():
            if item.get("url") == LEGACY_AURA_CARD_URL and item.get("id"):
                await resources.async_delete_item(item["id"])
                return
    except Exception:  # noqa: BLE001 - internal Lovelace resource API may change
        _LOGGER.debug("Could not remove the legacy Aura Lovelace resource", exc_info=True)


def _storage(
    hass: HomeAssistant,
    title: str,
    dashboard_id: str = DASHBOARD_ID,
    url_path: str = DASHBOARD_URL,
    icon: str = ICON,
) -> Any:
    from homeassistant.components.lovelace.dashboard import LovelaceStorage

    return LovelaceStorage(
        hass,
        {
            "id": dashboard_id,
            "url_path": url_path,
            "title": title,
            "icon": icon,
            "show_in_sidebar": True,
            "require_admin": False,
            "mode": "storage",
        },
    )


async def async_setup_dashboard(
    hass: HomeAssistant, entry: Any, force: bool = False
) -> bool:
    """Register the dashboard, creating it or migrating its legacy schedule view."""
    controller: HeatingController = entry.runtime_data
    title = controller.config.get(CONF_DASHBOARD_TITLE) or controller.config.get(CONF_NAME)
    try:
        await _register_schedule_card(hass)
        await _register_beta_card(hass)
        await _register_manual_static(hass)
        await _register_chart_export_card(hass)
        dashboards = _lovelace_dashboards(hass)
        if dashboards is None:
            _LOGGER.warning("Lovelace is not loaded; dashboard not created")
            return False
        storage = dashboards.get(DASHBOARD_URL)
        if storage is None:
            storage = _storage(hass, title)
            dashboards[DASHBOARD_URL] = storage
        frontend.async_register_built_in_panel(
            hass,
            "lovelace",
            frontend_url_path=DASHBOARD_URL,
            sidebar_title=title,
            sidebar_icon=ICON,
            require_admin=False,
            config={"mode": "storage"},
            update=True,
        )
        try:
            existing = await storage.async_load(False)
        except Exception:  # noqa: BLE001 - ConfigNotFound when nothing saved yet
            existing = None
        cards = await _installed_cards(hass)
        generated = build_beta_dashboard(hass, controller, cards, primary=True)
        if force or not existing:
            await storage.async_save(generated)
        else:
            views = existing.get("views")
            if isinstance(views, list):
                updated_views = []
                found_schedule = False
                changed = False
                for view in views:
                    if isinstance(view, dict) and view.get("path") == "schedule":
                        found_schedule = True
                        migrated, view_changed = _replace_legacy_schedule_cards(view)
                        updated_views.append(migrated)
                        changed = changed or view_changed
                    else:
                        updated_views.append(view)
                if not found_schedule:
                    schedule_view = next(
                        (view for view in generated["views"] if view.get("path") == "schedule"),
                        None,
                    )
                    if schedule_view is not None:
                        updated_views.append(schedule_view)
                        changed = True
                updated = dict(existing)
                updated["views"] = updated_views
                updated, export_changed = _update_chart_views(
                    updated, _chart_export_card(controller, _ids(hass, controller), TEXTS[controller.lang])
                )
                ids = _ids(hass, controller)
                updated, controls_changed = _update_multizone_controls(
                    updated, ids.master, ids.multizone
                )
                if changed or export_changed or controls_changed:
                    await storage.async_save(updated)
        return True
    except Exception:  # noqa: BLE001 - internal Lovelace API may change
        _LOGGER.exception(
            "Could not create the dashboard. The heating control keeps working; "
            "see the documentation to create it manually"
        )
        return False


async def async_setup_thermosync_dashboard(hass: HomeAssistant, entry: Any) -> None:
    """Register an independent, built-in-card dashboard for ThermoSync."""
    controller: HeatingController = entry.runtime_data
    if not controller.config.get(CONF_THERMOSYNC_ENABLED, False):
        return

    title = "ThermoSync"
    icon = "mdi:chart-timeline-variant"
    try:
        await _register_schedule_card(hass)
        await _register_module_card(
            hass,
            THERMOSYNC_CARD_URL,
            "thermosync-projection.js",
            f"{DOMAIN}_thermosync_card_static",
        )
        dashboards = _lovelace_dashboards(hass)
        if dashboards is None:
            _LOGGER.warning("Lovelace is not loaded; ThermoSync dashboard not created")
            return
        storage = dashboards.get(THERMOSYNC_DASHBOARD_URL)
        if storage is None:
            storage = _storage(
                hass, title, THERMOSYNC_DASHBOARD_ID, THERMOSYNC_DASHBOARD_URL, icon
            )
            dashboards[THERMOSYNC_DASHBOARD_URL] = storage
        frontend.async_register_built_in_panel(
            hass,
            "lovelace",
            frontend_url_path=THERMOSYNC_DASHBOARD_URL,
            sidebar_title=title,
            sidebar_icon=icon,
            require_admin=False,
            config={"mode": "storage"},
            update=True,
        )
        try:
            existing = await storage.async_load(False)
        except Exception:  # noqa: BLE001 - ConfigNotFound when nothing saved yet
            existing = None
        if not existing:
            await storage.async_save(_build_thermosync_dashboard(hass, controller))
        elif _rename_thermosync_heading(existing):
            await storage.async_save(existing)
        await _async_add_calibration_card_once(hass, controller, storage, existing)
    except Exception:  # noqa: BLE001 - internal Lovelace API may change
        _LOGGER.exception("Could not create the ThermoSync dashboard")


def _calibration_card(hass: HomeAssistant, controller: HeatingController) -> dict[str, Any] | None:
    entity = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{controller.entry.entry_id}_thermosync_calibration"
    )
    if entity is None:
        return None
    return {"type": "custom:aquecimento-ninjas-thermosync-calibration", "entity": entity}


async def _async_add_calibration_card_once(
    hass: HomeAssistant, controller: HeatingController, storage: Any, existing: Any
) -> None:
    """Insert the calibration card into a dashboard saved before 2.2.0, only once."""
    marker = Store(hass, 1, f"{DOMAIN}_{controller.entry.entry_id}_thermosync_dashboard")
    stored = await marker.async_load()
    if isinstance(stored, dict) and stored.get("calibration_card"):
        return
    card = _calibration_card(hass, controller)
    if card is None:
        return
    views = existing.get("views") if isinstance(existing, dict) else None
    cards = views[0].get("cards") if isinstance(views, list) and views and isinstance(views[0], dict) else None
    if isinstance(cards, list) and not any(
        isinstance(item, dict) and item.get("type") == card["type"] for item in cards
    ):
        index = next(
            (
                position + 1
                for position, item in enumerate(cards)
                if isinstance(item, dict)
                and item.get("type") == "custom:aquecimento-ninjas-thermosync-projection"
            ),
            len(cards),
        )
        cards.insert(index, card)
        await storage.async_save(existing)
    await marker.async_save({"calibration_card": True})


def _rename_thermosync_heading(config: Any) -> bool:
    """Update the heading card of ThermoSync dashboards saved before 2.1.13."""
    changed = False
    views = config.get("views") if isinstance(config, dict) else None
    for view in views if isinstance(views, list) else []:
        cards = view.get("cards") if isinstance(view, dict) else None
        for card in cards if isinstance(cards, list) else []:
            if not isinstance(card, dict) or card.get("type") != "markdown":
                continue
            content = card.get("content")
            if isinstance(content, str) and content.startswith("# ThermoSync\n"):
                card["content"] = THERMOSYNC_HEADING + content[len("# ThermoSync"):]
                changed = True
    return changed


def _build_thermosync_dashboard(
    hass: HomeAssistant, controller: HeatingController
) -> dict[str, Any]:
    language = controller.lang
    labels = {
        "pt": {
            "period": "Próximo período de conforto",
            "history": "{room} · histórico dos últimos 7 dias",
            "room_temp": "Temperatura interior",
            "comfort_target": "Objetivo Conforto",
            "outdoor_temp": "Temperatura exterior",
            "boiler": "Caldeira",
            "weather": "Previsão horária",
            "schedule": "Horário semanal",
            "settings": "Configurar ThermoSync",
            "notice": "Estimativas consultivas; o ThermoSync não controla o aquecimento nem mede consumo de gás.",
            "projection": "Projeção até ao próximo período",
            "start": "Início recomendado",
            "comfort": "Conforto",
            "projection_empty": "Projeção indisponível: aguarda dados e previsão suficientes.",
        },
        "en": {
            "period": "Next comfort period",
            "history": "{room} · last 7 days",
            "room_temp": "Room temperature",
            "comfort_target": "Comfort target",
            "outdoor_temp": "Outdoor temperature",
            "boiler": "Boiler",
            "weather": "Hourly forecast",
            "schedule": "Weekly schedule",
            "settings": "Configure ThermoSync",
            "notice": "Advisory estimates only; ThermoSync does not control heating or measure gas use.",
            "projection": "Projection to the next comfort period",
            "start": "Recommended start",
            "comfort": "Comfort",
            "projection_empty": "Projection unavailable: waiting for sufficient history and forecast.",
        },
    }[language]
    registry = er.async_get(hass)
    recommendation_entity = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{controller.entry.entry_id}_thermosync_next_start"
    )
    selected_rooms = set(controller.config.get(CONF_THERMOSYNC_ROOMS, []))
    weather_entity = controller.config.get(CONF_THERMOSYNC_WEATHER)
    outdoor_sensor = controller.config.get(CONF_THERMOSYNC_OUTDOOR_SENSOR)
    boiler_entity = controller._stats_source()
    comfort_entities = {
        room.id: registry.async_get_entity_id(
            "number", DOMAIN, f"{controller.entry.entry_id}_{room.id}_comfort"
        )
        for room in controller.rooms
        if room.id in selected_rooms
    }
    cards: list[dict[str, Any]] = [
        {"type": "markdown", "content": f"{THERMOSYNC_HEADING}\n\n{labels['notice']}"},
    ]
    if recommendation_entity:
        cards.append(
            {
                "type": "entities",
                "title": labels["period"],
                "entities": [recommendation_entity],
            }
        )
        cards.append(
            {
                "type": "custom:aquecimento-ninjas-thermosync-projection",
                "entity": recommendation_entity,
                "title": labels["projection"],
                "startLabel": labels["start"],
                "comfortLabel": labels["comfort"],
                "emptyMessage": labels["projection_empty"],
            }
        )
    if calibration_card := _calibration_card(hass, controller):
        cards.append(calibration_card)
    for room in controller.rooms:
        if room.id not in selected_rooms:
            continue
        graph_entities = [
            {"entity": room.sensor, "name": labels["room_temp"]},
        ]
        if comfort_entities.get(room.id):
            graph_entities.append(
                {
                    "entity": comfort_entities[room.id],
                    "name": labels["comfort_target"],
                }
            )
        if outdoor_sensor:
            graph_entities.append(
                {"entity": outdoor_sensor, "name": labels["outdoor_temp"]}
            )
        if boiler_entity:
            graph_entities.append({"entity": boiler_entity, "name": labels["boiler"]})
        cards.append(
            {
                "type": "history-graph",
                "title": labels["history"].format(room=room.name),
                "hours_to_show": 168,
                "entities": graph_entities[:8],
            }
        )
    if weather_entity:
        cards.append(
            {
                "type": "weather-forecast",
                "title": labels["weather"],
                "entity": weather_entity,
                "forecast_type": "hourly",
            }
        )
    cards.extend(
        [
            {"type": "custom:aquecimento-ninjas-schedule-card"},
            {
                "type": "button",
                "name": labels["settings"],
                "icon": "mdi:cog-outline",
                "tap_action": {
                    "action": "navigate",
                    "navigation_path": "/config/integrations/integration/aquecimento_ninjas",
                },
            },
        ]
    )
    return {
        "title": "ThermoSync",
        "views": [
            {
                "title": "ThermoSync",
                "path": "overview",
                "icon": "mdi:chart-timeline-variant",
                "cards": cards,
            }
        ],
    }


def _is_generated_aura_dashboard(config: Any) -> bool:
    if not isinstance(config, dict):
        return False
    views = config.get("views")
    if not isinstance(views, list) or len(views) != 1:
        return False
    view = views[0]
    if not isinstance(view, dict) or view.get("path") != "beta-labs":
        return False
    cards = view.get("cards")
    return (
        view.get("type") == "panel"
        and isinstance(cards, list)
        and len(cards) == 1
        and isinstance(cards[0], dict)
        and cards[0].get("type") == "custom:aquecimento-ninjas-aura"
    )


async def async_setup_beta_dashboard(
    hass: HomeAssistant, entry: Any, force: bool = False
) -> None:
    """Create the optional Beta Labs dashboard without replacing the main one."""
    controller: HeatingController = entry.runtime_data
    title = TEXTS[controller.lang]["beta_title"]
    try:
        await _unregister_legacy_aura_resource(hass)
        await _register_schedule_card(hass)
        await _register_beta_card(hass)
        await _register_manual_static(hass)
        await _register_chart_export_card(hass)
        dashboards = _lovelace_dashboards(hass)
        if dashboards is None:
            _LOGGER.warning("Lovelace is not loaded; Beta Labs dashboard not created")
            return
        storage = dashboards.get(BETA_DASHBOARD_URL)
        if storage is None:
            storage = _storage(
                hass, title, BETA_DASHBOARD_ID, BETA_DASHBOARD_URL, "mdi:flask-outline"
            )
            dashboards[BETA_DASHBOARD_URL] = storage
        frontend.async_register_built_in_panel(
            hass,
            "lovelace",
            frontend_url_path=BETA_DASHBOARD_URL,
            sidebar_title=title,
            sidebar_icon="mdi:flask-outline",
            require_admin=False,
            config={"mode": "storage"},
            update=True,
        )
        try:
            existing = await storage.async_load(False)
        except Exception:  # noqa: BLE001 - ConfigNotFound when nothing saved yet
            existing = None
        cards = await _installed_cards(hass)
        if force or not existing or _is_generated_aura_dashboard(existing):
            await storage.async_save(build_beta_dashboard(hass, controller, cards))
        else:
            ids = _ids(hass, controller)
            updated, controls_changed = _update_beta_multizone_card(
                existing, ids.multizone, TEXTS[controller.lang]
            )
            updated, export_changed = _update_chart_views(
                updated,
                _chart_export_card(controller, _ids(hass, controller), TEXTS[controller.lang]),
            )
            if controls_changed or export_changed:
                await storage.async_save(updated)
    except Exception:  # noqa: BLE001 - internal Lovelace API may change
        _LOGGER.exception("Could not create the Beta Labs dashboard")


@callback
def async_unload_dashboard(hass: HomeAssistant) -> None:
    """Remove the panel from the sidebar (config stays stored)."""
    try:
        frontend.async_remove_panel(hass, DASHBOARD_URL, warn_if_unknown=False)
        dashboards = _lovelace_dashboards(hass)
        if dashboards is not None:
            dashboards.pop(DASHBOARD_URL, None)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Dashboard panel was not registered")


@callback
def async_unload_beta_dashboard(hass: HomeAssistant) -> None:
    """Remove the Beta Labs sidebar panel while retaining its stored config."""
    try:
        frontend.async_remove_panel(hass, BETA_DASHBOARD_URL, warn_if_unknown=False)
        dashboards = _lovelace_dashboards(hass)
        if dashboards is not None:
            dashboards.pop(BETA_DASHBOARD_URL, None)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Beta Labs dashboard panel was not registered")


@callback
def async_unload_thermosync_dashboard(hass: HomeAssistant) -> None:
    """Remove the ThermoSync sidebar panel while retaining its stored config."""
    try:
        frontend.async_remove_panel(hass, THERMOSYNC_DASHBOARD_URL, warn_if_unknown=False)
        dashboards = _lovelace_dashboards(hass)
        if dashboards is not None:
            dashboards.pop(THERMOSYNC_DASHBOARD_URL, None)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("ThermoSync dashboard panel was not registered")


async def async_remove_dashboard(hass: HomeAssistant) -> None:
    """Delete the stored dashboard config."""
    try:
        async_unload_dashboard(hass)
        await _storage(hass, DOMAIN).async_delete()
    except Exception:  # noqa: BLE001
        _LOGGER.debug("No dashboard to delete")


async def async_remove_beta_dashboard(hass: HomeAssistant) -> None:
    """Delete the stored Beta Labs dashboard config."""
    try:
        async_unload_beta_dashboard(hass)
        await _storage(
            hass, DOMAIN, BETA_DASHBOARD_ID, BETA_DASHBOARD_URL, "mdi:flask-outline"
        ).async_delete()
    except Exception:  # noqa: BLE001
        _LOGGER.debug("No Beta Labs dashboard to delete")


async def async_remove_thermosync_dashboard(hass: HomeAssistant) -> None:
    """Delete ThermoSync's stored dashboard config."""
    try:
        async_unload_thermosync_dashboard(hass)
        await _storage(
            hass,
            THERMOSYNC_DASHBOARD_ID,
            THERMOSYNC_DASHBOARD_ID,
            THERMOSYNC_DASHBOARD_URL,
            "mdi:chart-timeline-variant",
        ).async_delete()
    except Exception:  # noqa: BLE001
        _LOGGER.debug("No ThermoSync dashboard to delete")


def _replace_legacy_schedule_cards(value: Any) -> tuple[Any, bool]:
    """Replace legacy schedule cards without changing adjacent dashboard content."""
    if isinstance(value, list):
        updated = []
        changed = False
        for item in value:
            migrated, item_changed = _replace_legacy_schedule_cards(item)
            updated.append(migrated)
            changed = changed or item_changed
        return updated, changed
    if isinstance(value, dict):
        card_type = value.get("type")
        entity_id = value.get("entity")
        if card_type == "custom:scheduler-card" or (
            card_type == "tile" and isinstance(entity_id, str) and entity_id.startswith("schedule.")
        ):
            return {"type": "custom:aquecimento-ninjas-schedule-card"}, True
        updated = {}
        changed = False
        for key, item in value.items():
            migrated, item_changed = _replace_legacy_schedule_cards(item)
            updated[key] = migrated
            changed = changed or item_changed
        return updated, changed
    return value, False


def _update_chart_views(
    dashboard: dict[str, Any], export_card: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    """Add the export card to saved chart views without replacing user cards."""
    views = dashboard.get("views")
    if not isinstance(views, list):
        return dashboard, False
    updated_views = []
    changed = False
    for view in views:
        if isinstance(view, dict) and view.get("path") == "charts":
            view, view_changed = _inject_chart_export_card(view, export_card)
            changed = changed or view_changed
        updated_views.append(view)
    if not changed:
        return dashboard, False
    updated = dict(dashboard)
    updated["views"] = updated_views
    return updated, True


def _update_multizone_controls(
    dashboard: dict[str, Any], master_entity: str | None, multizone_entity: str | None
) -> tuple[dict[str, Any], bool]:
    """Add Multizone to saved heating controls without replacing dashboard content."""
    if not master_entity or not multizone_entity:
        return dashboard, False
    views = dashboard.get("views")
    if not isinstance(views, list):
        return dashboard, False

    def entity_id(item: Any) -> Any:
        return item.get("entity") if isinstance(item, dict) else item

    def update(value: Any) -> tuple[Any, bool]:
        if isinstance(value, list):
            items = []
            changed = False
            for item in value:
                item, item_changed = update(item)
                items.append(item)
                changed = changed or item_changed
            return items, changed
        if not isinstance(value, dict):
            return value, False

        updated = {}
        changed = False
        for key, item in value.items():
            item, item_changed = update(item)
            updated[key] = item
            changed = changed or item_changed

        entities = updated.get("entities")
        if (
            updated.get("type") == "entities"
            and isinstance(entities, list)
            and master_entity in [entity_id(item) for item in entities]
            and multizone_entity not in [entity_id(item) for item in entities]
        ):
            updated["entities"] = [*entities, multizone_entity]
            changed = True

        chips = updated.get("chips")
        if (
            updated.get("type") == "custom:mushroom-chips-card"
            and isinstance(chips, list)
            and master_entity in [entity_id(item) for item in chips]
            and multizone_entity not in [entity_id(item) for item in chips]
        ):
            chip = _chip(multizone_entity, "mdi:home-thermometer", "teal", toggle=True)
            if chip:
                updated["chips"] = [*chips, chip]
                changed = True

        cards = updated.get("cards")
        if (
            isinstance(cards, list)
            and master_entity in [entity_id(item) for item in cards]
            and multizone_entity not in [entity_id(item) for item in cards]
        ):
            toggle = _m_toggle(
                multizone_entity, "Multizone", "mdi:home-thermometer", "teal"
            )
            if toggle:
                updated["cards"] = [*cards, toggle]
                changed = True
        return updated, changed

    updated_views = []
    changed = False
    for view in views:
        if isinstance(view, dict) and view.get("path") == "heating":
            view, view_changed = update(view)
            changed = changed or view_changed
        updated_views.append(view)
    if not changed:
        return dashboard, False
    updated = dict(dashboard)
    updated["views"] = updated_views
    return updated, True


def _multizone_beta_group(
    multizone_entity: str | None, text: dict[str, str]
) -> dict[str, Any] | None:
    if not multizone_entity:
        return None
    return {
        "type": "custom:aquecimento-ninjas-beta-group",
        "title": text["multizone"],
        "icon": "mdi:home-thermometer",
        "multizone_control": True,
        "description": text["multizone_help"],
        "grid_options": {"columns": 12},
        "cards": [
            {
                "type": "entities",
                "entities": [{"entity": multizone_entity, "name": text["multizone"]}],
                "show_header_toggle": False,
                "grid_options": {"columns": 12},
            }
        ],
    }


def _update_beta_multizone_card(
    dashboard: dict[str, Any], multizone_entity: str | None, text: dict[str, str]
) -> tuple[dict[str, Any], bool]:
    """Move Multizone from saved controls into its own card before the room cards."""
    group = _multizone_beta_group(multizone_entity, text)
    views = dashboard.get("views")
    if group is None or not isinstance(views, list):
        return dashboard, False

    def entity_id(item: Any) -> Any:
        return item.get("entity") if isinstance(item, dict) else item

    def strip_multizone(value: Any) -> tuple[Any, bool]:
        if isinstance(value, list):
            items = []
            changed = False
            for item in value:
                if entity_id(item) == multizone_entity:
                    changed = True
                    continue
                item, item_changed = strip_multizone(item)
                if item is not None:
                    items.append(item)
                changed = changed or item_changed
            return (items if changed else value), changed
        if not isinstance(value, dict):
            return value, False
        if value.get("multizone_control") or value.get("entity") == multizone_entity:
            return None, True

        changed = False
        if value.get("type") == "custom:aquecimento-ninjas-beta-heating":
            boiler = value.get("boiler")
            if isinstance(boiler, dict) and boiler.get("multizone_entity") != multizone_entity:
                value = {**value, "boiler": {**boiler, "multizone_entity": multizone_entity}}
                changed = True

        updated = {}
        for key, item in value.items():
            item, item_changed = strip_multizone(item)
            updated[key] = item
            changed = changed or item_changed
        if updated.get("type") == "entities" and not updated.get("entities"):
            return None, True
        if updated.get("type") == "custom:mushroom-chips-card" and not updated.get("chips"):
            return None, True
        if changed and updated.get("type") == "grid" and not updated.get("cards"):
            return None, True
        return (updated if changed else value), changed

    def insert_before(value: Any, predicate: Any) -> tuple[Any, bool]:
        if isinstance(value, list):
            for index, item in enumerate(value):
                if predicate(item):
                    return [*value[:index], group, *value[index:]], True
            for index, item in enumerate(value):
                updated_item, changed = insert_before(item, predicate)
                if changed:
                    return [*value[:index], updated_item, *value[index + 1 :]], True
        elif isinstance(value, dict):
            for key, item in value.items():
                updated_item, changed = insert_before(item, predicate)
                if changed:
                    return {**value, key: updated_item}, True
        return value, False

    def is_boost_group(value: Any) -> bool:
        return (
            isinstance(value, dict)
            and value.get("type") == "custom:aquecimento-ninjas-beta-group"
            and value.get("title") == text["boost"]
        )

    updated_views = []
    for view in views:
        if not isinstance(view, dict) or view.get("path") != "heating":
            updated_views.append(view)
            continue
        cleaned, _ = strip_multizone(view)
        if not isinstance(cleaned, dict):
            updated_views.append(view)
            continue
        sections = cleaned.get("sections")
        if isinstance(sections, list):
            sections, inserted = insert_before(sections, is_boost_group)
            if not inserted:
                sections = [
                    *sections,
                    {"type": "grid", "column_span": 4, "cards": [group]},
                ]
            cleaned = {**cleaned, "sections": sections}
        else:
            cards = cleaned.get("cards")
            if not isinstance(cards, list):
                updated_views.append(view)
                continue
            cards, inserted = insert_before(cards, is_boost_group)
            if not inserted:
                cards = [*cards, group]
            cleaned = {**cleaned, "cards": cards}
        updated_views.append(cleaned)

    updated = {**dashboard, "views": updated_views}
    return updated, updated != dashboard


def _inject_chart_export_card(
    view: dict[str, Any], export_card: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    def contains_export(value: Any) -> bool:
        if isinstance(value, dict):
            return value.get("type") == export_card["type"] or any(
                contains_export(item) for item in value.values()
            )
        if isinstance(value, list):
            return any(contains_export(item) for item in value)
        return False

    if contains_export(view):
        return view, False

    updated = dict(view)
    sections = view.get("sections")
    if isinstance(sections, list):
        updated_sections = list(sections)
        for index, section in enumerate(updated_sections):
            if isinstance(section, dict) and isinstance(section.get("cards"), list):
                updated_section = dict(section)
                updated_section["cards"] = [export_card, *section["cards"]]
                updated_sections[index] = updated_section
                break
        else:
            updated_sections.insert(0, {"type": "grid", "cards": [export_card]})
        updated["sections"] = updated_sections
    elif isinstance(view.get("cards"), list):
        updated["cards"] = [export_card, *view["cards"]]
    else:
        updated["sections"] = [{"type": "grid", "cards": [export_card]}]
    return updated, True


# ---------- entity ids ----------


@dataclass
class Ids:
    """Entity ids used on the dashboard."""

    master: str | None = None
    multizone: str | None = None
    away: str | None = None
    mode: str | None = None
    away_temp: str | None = None
    boost: str | None = None
    boost_end: str | None = None
    boost_hours: str | None = None
    boost_temp: str | None = None
    reference: str | None = None
    average: str | None = None
    minimum: str | None = None
    maximum: str | None = None
    spread: str | None = None
    on_time: str | None = None
    cycles: str | None = None
    avg_cycle: str | None = None
    boiler: str | None = None
    window_temp: str | None = None
    emergency: str | None = None
    comfort: dict[str, str | None] = field(default_factory=dict)
    eco: dict[str, str | None] = field(default_factory=dict)
    use_for_boiler: dict[str, str | None] = field(default_factory=dict)
    boost_room: dict[str, str | None] = field(default_factory=dict)
    window_open: dict[str, str | None] = field(default_factory=dict)
    last_command: dict[str, str | None] = field(default_factory=dict)
    target_temperature: dict[str, str | None] = field(default_factory=dict)
    humidity: dict[str, str | None] = field(default_factory=dict)
    sensor_problem: dict[str, str | None] = field(default_factory=dict)
    not_heating: dict[str, str | None] = field(default_factory=dict)


def _ids(hass: HomeAssistant, c: HeatingController) -> Ids:
    registry = er.async_get(hass)
    entry_id = c.entry.entry_id

    def eid(domain: str, key: str, room_id: str | None = None) -> str | None:
        uid = f"{entry_id}_{room_id}_{key}" if room_id else f"{entry_id}_{key}"
        return registry.async_get_entity_id(domain, DOMAIN, uid)

    ids = Ids(
        master=eid("switch", "master"),
        multizone=eid("switch", "multizone"),
        away=eid("switch", "away"),
        mode=eid("select", "mode"),
        away_temp=eid("number", "away_temperature"),
        boost=eid("switch", "boost"),
        boost_end=eid("sensor", "boost_end"),
        boost_hours=eid("number", "boost_hours"),
        boost_temp=eid("number", "boost_temperature"),
        reference=eid("sensor", "reference_temperature"),
        average=eid("sensor", "average_temperature"),
        minimum=eid("sensor", "minimum_temperature"),
        maximum=eid("sensor", "maximum_temperature"),
        spread=eid("sensor", "temperature_spread"),
        on_time=eid("sensor", "boiler_on_time"),
        cycles=eid("sensor", "boiler_cycles"),
        avg_cycle=eid("sensor", "boiler_average_cycle"),
        boiler=c.boiler_climate_id or eid("climate", "boiler"),
        window_temp=eid("switch", "window_temperature_detection"),
        emergency=eid("alarm_control_panel", "emergency") if c.emergency_pin else None,
    )
    for room in c.rooms:
        ids.comfort[room.id] = eid("number", "comfort", room.id)
        ids.eco[room.id] = eid("number", "eco", room.id)
        ids.use_for_boiler[room.id] = eid("switch", "use_for_boiler", room.id)
        ids.target_temperature[room.id] = eid("sensor", "target_temperature", room.id)
        ids.humidity[room.id] = eid("sensor", "room_humidity", room.id)
        ids.boost_room[room.id] = eid("switch", "boost_room", room.id)
        ids.window_open[room.id] = eid("binary_sensor", "window_open", room.id)
        ids.last_command[room.id] = eid("sensor", "last_command", room.id)
        ids.sensor_problem[room.id] = eid("binary_sensor", "sensor_problem", room.id)
        ids.not_heating[room.id] = eid("binary_sensor", "not_heating", room.id)
    return ids


def build_dashboard(
    hass: HomeAssistant, c: HeatingController, cards: set[str]
) -> dict[str, Any]:
    """Build the dashboard config for the configured rooms."""
    style = c.config.get(CONF_DASHBOARD_STYLE, STYLE_AUTO)
    ids = _ids(hass, c)
    t = TEXTS[c.lang]
    if style == STYLE_STANDARD or (style == STYLE_AUTO and "mushroom" not in cards):
        views = _standard_views(c, ids, t)
    else:
        views = _enhanced_views(c, ids, t, cards)
    _set_custom_card_language(views, c.lang)
    return {"title": t["heating"], "views": views}


def _set_custom_card_language(value: Any, language: str) -> None:
    if isinstance(value, dict):
        if value.get("type") in {
            "custom:aquecimento-ninjas-beta-dashboard",
            "custom:aquecimento-ninjas-beta-group",
            "custom:aquecimento-ninjas-beta-heating",
            "custom:aquecimento-ninjas-beta-room",
            "custom:aquecimento-ninjas-schedule-card",
        }:
            value["language"] = language
        for child in value.values():
            _set_custom_card_language(child, language)
    elif isinstance(value, list):
        for child in value:
            _set_custom_card_language(child, language)


def build_beta_dashboard(
    hass: HomeAssistant,
    c: HeatingController,
    cards: set[str],
    *,
    primary: bool = False,
) -> dict[str, Any]:
    """Wrap the integration's dashboard views in the Beta Labs interface."""
    dashboard = build_dashboard(hass, c, cards)
    t = TEXTS[c.lang]
    ids = _ids(hass, c)
    heating_view = next(
        (view for view in dashboard["views"] if view.get("path") == "heating"), None
    )
    if heating_view is not None:
        room_names = {room.name for room in c.rooms}
        room_entity_ids = {
            entity_id
            for room in c.rooms
            for entity_id in (
                room.climate,
                room.sensor,
                ids.comfort[room.id],
                ids.eco[room.id],
                ids.use_for_boiler[room.id],
            )
            if entity_id
        }
        if ids.multizone:
            room_entity_ids.add(ids.multizone)
        if ids.boiler:
            room_entity_ids.add(ids.boiler)

        def filter_room_cards(cards_to_filter: list[Any]) -> list[Any]:
            filtered = []
            for card in cards_to_filter:
                if not isinstance(card, dict):
                    filtered.append(card)
                    continue
                if ids.reference and card.get("entity") == ids.reference:
                    continue
                if card.get("type") == "heading" and card.get("heading") in room_names | {t["heating"], t["boiler"]}:
                    continue
                if card.get("entity") in room_entity_ids:
                    continue
                chips = card.get("chips")
                if isinstance(chips, list):
                    chips = [
                        chip
                        for chip in chips
                        if not isinstance(chip, dict)
                        or chip.get("entity") not in {ids.boiler, ids.multizone}
                    ]
                    if not chips:
                        continue
                    card = {**card, "chips": chips}
                nested = card.get("cards")
                if isinstance(nested, list):
                    nested = filter_room_cards(nested)
                    if not nested:
                        continue
                    card = {**card, "cards": nested}
                entities = card.get("entities")
                if isinstance(entities, list):
                    entities = [
                        item
                        for item in entities
                        if (item.get("entity") if isinstance(item, dict) else item)
                        not in room_entity_ids
                    ]
                    if not entities:
                        continue
                    card = {**card, "entities": entities}
                filtered.append(card)
            return filtered

        group_icons = {
            t["mode_presence"]: "mdi:account-clock",
            t["boost"]: "mdi:fire-circle",
        }
        deferred_groups = []
        sections = []
        for section in heating_view.get("sections", []):
            section_cards = section.get("cards")
            if not isinstance(section_cards, list):
                sections.append(section)
                continue
            remaining = []
            index = 0
            while index < len(section_cards):
                card = section_cards[index]
                if not isinstance(card, dict):
                    remaining.append(card)
                    index += 1
                    continue
                group_title = card.get("heading")
                if group_title in group_icons:
                    group_cards = section_cards[index + 1 :]
                    group_card = {
                        "type": "custom:aquecimento-ninjas-beta-group",
                        "title": group_title,
                        "icon": group_icons[group_title],
                        "cards": filter_room_cards([item for item in group_cards if item]),
                    }
                    if group_title in {t["boost"], t["mode_presence"]}:
                        deferred_groups.append(group_card)
                    else:
                        remaining.append(group_card)
                    break
                group_title = card.get("title")
                if group_title in group_icons:
                    grouped_card = {**card}
                    grouped_card.pop("title", None)
                    group_card = {
                        "type": "custom:aquecimento-ninjas-beta-group",
                        "title": group_title,
                        "icon": group_icons[group_title],
                        "cards": filter_room_cards([grouped_card]),
                    }
                    if group_title in {t["boost"], t["mode_presence"]}:
                        deferred_groups.append(group_card)
                    else:
                        remaining.append(group_card)
                else:
                    remaining.append(card)
                index += 1
            filtered = filter_room_cards(remaining)
            if filtered:
                sections.append({**section, "cards": filtered})
        controls_section = bool(
            sections
            and any(
                isinstance(card, dict)
                and card.get("type") == "custom:mushroom-chips-card"
                for card in sections[0].get("cards", [])
            )
        )
        beta_heating = {
            "type": "custom:aquecimento-ninjas-beta-heating",
            "boiler": {
                "entity": ids.boiler,
                "name": t["boiler"],
                "reference_entity": ids.reference,
                "multizone_entity": ids.multizone,
            },
            "display_only": True,
            "rooms": [
                {
                    "entity": room.climate,
                    "name": room.name,
                    "sensor": room.sensor,
                    "use_for_boiler": ids.use_for_boiler[room.id],
                    "valves": room.valves,
                }
                for room in c.rooms
            ],
        }
        room_cards = []
        for room in c.rooms:
            if "mushroom" in cards:
                climate_card = _m_climate(room.climate, room.name)
                temperature_card = _m_entity(
                    room.sensor, t["room_temp"], "mdi:thermometer", "red"
                )
                boiler_card = _m_toggle(
                    ids.use_for_boiler[room.id], t["use_for_boiler"], ICON, "orange"
                )
                comfort_card = _m_number(
                    ids.comfort[room.id], t["comfort"], "mdi:sun-thermometer", "orange"
                )
                eco_card = _m_number(ids.eco[room.id], t["eco"], "mdi:leaf", "green")
            else:
                climate_card = {"type": "tile", "entity": room.climate, "name": room.name}
                temperature_card = (
                    {"type": "tile", "entity": room.sensor, "name": t["room_temp"]}
                    if room.sensor
                    else None
                )
                boiler_card = (
                    {
                        "type": "tile",
                        "entity": ids.use_for_boiler[room.id],
                        "name": t["use_for_boiler"],
                        "tap_action": {"action": "toggle"},
                    }
                    if ids.use_for_boiler[room.id]
                    else None
                )
                comfort_card = (
                    {"type": "tile", "entity": ids.comfort[room.id], "name": t["comfort"]}
                    if ids.comfort[room.id]
                    else None
                )
                eco_card = (
                    {"type": "tile", "entity": ids.eco[room.id], "name": t["eco"]}
                    if ids.eco[room.id]
                    else None
                )
            room_cards.append(
                {
                    "type": "custom:aquecimento-ninjas-beta-room",
                    "name": room.name,
                    "entity": room.climate,
                    "sensor": room.sensor,
                    "boiler_entity": ids.boiler,
                    "valves": room.valves,
                    "cards": {
                        "climate": climate_card,
                        "temperature": temperature_card,
                        "use_for_boiler": boiler_card,
                        "comfort": comfort_card,
                        "eco": eco_card,
                    },
                }
            )
        sections.insert(
            1 if controls_section else 0,
            {"type": "grid", "column_span": 4, "cards": [beta_heating]},
        )
        deferred_groups.sort(key=lambda group: group["title"] != t["boost"])
        multizone_group = _multizone_beta_group(ids.multizone, t)
        if multizone_group:
            boost_index = next(
                (
                    index
                    for index, group in enumerate(deferred_groups)
                    if group["title"] == t["boost"]
                ),
                len(deferred_groups),
            )
            deferred_groups.insert(boost_index, multizone_group)
        room_cards.extend(deferred_groups)
        sections.append({"type": "grid", "column_span": 4, "cards": room_cards})
        heating_view["sections"] = sections
    for view_path in ("maintenance", "charts"):
        view = next(
            (view for view in dashboard["views"] if view.get("path") == view_path), None
        )
        if view is None:
            continue
        groups = []
        for section in view.get("sections", []):
            section_cards = section.get("cards", [])
            heading = next(
                (
                    card
                    for card in section_cards
                    if isinstance(card, dict) and card.get("type") == "heading"
                ),
                None,
            )
            if heading is None:
                groups.extend(section_cards)
                continue
            content = [card for card in section_cards if card is not heading]
            if view_path == "charts":
                content = [
                    {
                        **card,
                        "grid_options": {
                            **card.get("grid_options", {}),
                            "columns": 12,
                        },
                    }
                    if isinstance(card, dict)
                    else card
                    for card in content
                ]
            if content:
                groups.append(
                    {
                        "type": "custom:aquecimento-ninjas-beta-group",
                        "title": heading.get("heading", t[view_path]),
                        "icon": heading.get(
                            "icon", "mdi:wrench" if view_path == "maintenance" else "mdi:chart-line"
                        ),
                        "cards": content,
                    }
                )
        view["sections"] = [
            {"type": "grid", "column_span": 4, "cards": groups}
        ]
    _set_custom_card_language(dashboard["views"], c.lang)
    primary_title = c.config.get(CONF_DASHBOARD_TITLE) or c.config.get(CONF_NAME) or t["heating"]
    return {
        "title": primary_title if primary else t["beta_title"],
        "views": [
            {
                "title": t["heating"] if primary else t["beta_subtitle"],
                "path": "heating" if primary else "beta-labs",
                "icon": ICON if primary else "mdi:flask-outline",
                "type": "panel",
                "cards": [
                    {
                        "type": "custom:aquecimento-ninjas-beta-dashboard",
                        "language": c.lang,
                        "views": dashboard["views"],
                    }
                ],
            }
        ],
    }


# ---------- helpers ----------


def _clean(items: list[Any]) -> list[Any]:
    return [i for i in items if i]


def _entities(title: str, entities: list[Any], **extra: Any) -> dict[str, Any]:
    return {"type": "entities", "title": title, "entities": _clean(entities), **extra}


def _history(title: str, entities: list[dict[str, Any]], hours: int) -> dict[str, Any]:
    return {
        "type": "history-graph",
        "title": title,
        "hours_to_show": hours,
        "entities": [e for e in entities if e.get("entity")],
    }


def _statistics(title: str, entities: list[Any], period: str, chart: str, stat: str) -> dict[str, Any]:
    return {
        "type": "statistics-graph",
        "title": title,
        "days_to_show": 7,
        "period": period,
        "chart_type": chart,
        "stat_types": [stat],
        "entities": _clean(entities),
    }


def _heading(text: str, icon: str, **extra: Any) -> dict[str, Any]:
    return {"type": "heading", "heading": text, "icon": icon, **extra}


def _section(cards: list[Any], span: int | None = None) -> dict[str, Any]:
    section: dict[str, Any] = {"type": "grid", "cards": _clean(cards)}
    if span:
        section["column_span"] = span
    return section


def _full_width_cards(cards: list[Any]) -> list[Any]:
    return [
        {
            **card,
            "grid_options": {**card.get("grid_options", {}), "columns": 12},
        }
        if isinstance(card, dict) and card.get("type") != "heading"
        else card
        for card in cards
    ]


def _view(title: str, path: str, icon: str, sections: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "title": title,
        "path": path,
        "icon": icon,
        "type": "sections",
        "max_columns": 4,
        "sections": sections,
        **extra,
    }


def _room_icon(index: int) -> str:
    return "mdi:sofa" if index == 0 else "mdi:bed"


def _room_chart_series(c: HeatingController, ids: Ids, t: dict[str, str]) -> list[dict[str, Any]]:
    sensors: list[dict[str, Any]] = []
    for room in c.rooms:
        sensors.append({"entity": room.sensor, "name": room.name})
        if target := ids.target_temperature.get(room.id):
            sensors.append({"entity": target, "name": f"{room.name} · {t['target']}"})
    return sensors


def _room_humidity_series(c: HeatingController, ids: Ids) -> list[dict[str, Any]]:
    sensors: list[dict[str, Any]] = []
    for room in c.rooms:
        entity = ids.humidity.get(room.id)
        if not entity:
            continue
        if not room.humidity_sensor:
            has_humidity = False
            for source, attributes in (
                (room.sensor, ("humidity", "relative_humidity")),
                (room.climate, ("current_humidity", "humidity", "relative_humidity")),
            ):
                state = c.hass.states.get(source)
                if state and any(state.attributes.get(key) is not None for key in attributes):
                    has_humidity = True
                    break
            if not has_humidity:
                continue
        sensors.append({"entity": entity, "name": room.name})
    return sensors


def _room_sensors(c: HeatingController, t: dict[str, str], ids: Ids) -> list[dict[str, Any]]:
    sensors = _room_chart_series(c, ids, t)
    if ids.average:
        sensors.append({"entity": ids.average, "name": t["average"]})
    return sensors


def _room_reading_cards(
    c: HeatingController, ids: Ids, t: dict[str, str]
) -> list[dict[str, Any]]:
    cards = []
    for room in c.rooms:
        humidity_entity = ids.humidity.get(room.id)
        if humidity_entity:
            humidity_template = (
                f"{{% set humidity = states('{humidity_entity}') %}}"
                "{% if humidity in ['unknown', 'unavailable', ''] %}"
                f"{{% set humidity = state_attr('{room.climate}', 'current_humidity') %}}"
                "{% endif %}"
            )
        else:
            humidity_template = (
                f"{{% set humidity = state_attr('{room.climate}', 'current_humidity') %}}"
            )
        cards.append(
            {
                "type": "custom:mushroom-template-card",
                "primary": room.name,
                "secondary": (
                    f"{{{{ states('{room.sensor}') }}}} °C · "
                    + humidity_template
                    + "{{ (humidity | float | round(0) | int) if humidity not in [none, 'unknown', 'unavailable', ''] else '-' }}%"
                    + f"\n{{% set reading = expand('{room.sensor}') %}}"
                    + f"{{% if reading and reading[0].last_updated %}}{{{{ relative_time(reading[0].last_updated) }}}} {t['ago']}{{% endif %}}"
                ),
                "multiline_secondary": True,
                "icon": "mdi:thermometer-water",
                "icon_color": "blue",
                "entity": room.sensor,
                "grid_options": {"columns": 12},
            }
        )
    return cards


def _chart_export_card(
    c: HeatingController, ids: Ids, t: dict[str, str]
) -> dict[str, Any]:
    series: list[dict[str, Any]] = []

    def add(
        entity: str | None,
        name: str,
        groups: str | list[str],
        attribute: str | None = None,
        binary_state: bool = False,
    ) -> None:
        if entity:
            item = {
                "entity": entity,
                "name": name,
                "groups": groups if isinstance(groups, list) else [groups],
            }
            if attribute:
                item["attribute"] = attribute
            if binary_state:
                item["binary_state"] = True
            series.append(item)

    room_series = _room_chart_series(c, ids, t)
    if ids.average:
        room_series.append({"entity": ids.average, "name": t["average"]})
    for item in room_series:
        add(item["entity"], item["name"], ["rooms24h", "temperatureWeekly"])
    for item in _room_humidity_series(c, ids):
        add(item["entity"], item["name"], ["humidity24h", "humidityWeekly"])

    if ids.boiler:
        add(ids.boiler, t["boiler"], "boiler24h", "current_temperature")
        add(
            ids.boiler,
            f"{t['boiler']} · {t['target']}",
            "boiler24h",
            "temperature",
        )
    add(ids.on_time, t["hours_on"], "boilerHours7d")
    for room in c.rooms:
        for battery in room.batteries:
            add(battery, f"{room.name} · {t['battery_sensor']}", "valves7d")
        add(
            ids.window_open.get(room.id),
            room.name,
            "windows7d",
            binary_state=True,
        )
    return {
        "type": "custom:aquecimento-ninjas-chart-export",
        "language": c.lang,
        "series": series,
    }


def _common_charts(c: HeatingController, ids: Ids, t: dict[str, str]) -> list[dict[str, Any]]:
    room_series = _room_chart_series(c, ids, t)
    if ids.average:
        room_series.append({"entity": ids.average, "name": t["average"]})
    charts = [
        _history(t["rooms_24h"], room_series, 24)
    ]
    humidity_series = _room_humidity_series(c, ids)
    if humidity_series:
        charts.append(_history(t["humidity_24h"], humidity_series, 24))
    if ids.boiler:
        charts.append(_history(t["boiler_24h"], [{"entity": ids.boiler, "name": t["boiler"]}], 24))
    return charts


def _weekly_charts(c: HeatingController, ids: Ids, t: dict[str, str]) -> list[dict[str, Any]]:
    charts = [_statistics(t["weekly"], _room_sensors(c, t, ids), "hour", "line", "mean")]
    humidity_series = _room_humidity_series(c, ids)
    if humidity_series:
        charts.append(
            _statistics(t["humidity_weekly"], humidity_series, "hour", "line", "mean")
        )
    if ids.on_time:
        charts.append(
            _statistics(
                t["boiler_hours"], [{"entity": ids.on_time, "name": t["hours_on"]}],
                "day", "bar", "change",
            )
        )
    batteries = [{"entity": b} for r in c.rooms for b in r.batteries]
    if batteries:
        charts.append(_history(t["battery_7d"], batteries, 168))
    windows = [
        {"entity": entity, "name": room.name}
        for room in c.rooms
        if room.windows and (entity := ids.window_open.get(room.id))
    ]
    if windows:
        charts.append(_history(t["windows_7d"], windows, 168))
    return charts


# ---------- standard layout (built-in cards only) ----------


def _standard_views(c: HeatingController, ids: Ids, t: dict[str, str]) -> list[dict[str, Any]]:
    sliders: list[str | None] = []
    sensor_tiles: list[dict[str, Any]] = []
    thermostats: list[dict[str, Any]] = []
    for room in c.rooms:
        sliders += [ids.comfort[room.id], ids.eco[room.id]]
        sensor_tiles += [
            {"type": "tile", "entity": room.sensor, "name": room.name},
            {
                "type": "tile",
                "entity": ids.use_for_boiler[room.id],
                "name": t["use_for_boiler"],
                "tap_action": {"action": "toggle"},
            },
        ]
        thermostats.append(
            {
                "type": "thermostat",
                "entity": room.climate,
                "name": room.name,
                "grid_options": {"columns": 6, "rows": 3},
            }
        )
    valves = [{"entity": e} for r in c.rooms for e in r.batteries + r.windows]
    for r in c.rooms:
        if ids.last_command.get(r.id):
            valves.append({"entity": ids.last_command[r.id], "name": f"{r.name} - {t['last_cmd']}"})
        valves += [{"entity": v, "secondary_info": "last-updated"} for v in r.valves]

    heating_cards: list[Any] = [
        _entities(
            t["mode_presence"],
            [ids.master, ids.multizone, ids.mode, ids.away, ids.away_temp, *c.persons],
            show_header_toggle=False,
        ),
        _entities(
            t["boost"],
            [ids.boost, ids.boost_end, ids.boost_hours, ids.boost_temp,
             *[ids.boost_room[r.id] for r in c.rooms]],
            show_header_toggle=False,
        ),
        _entities(t["temperatures"], sliders),
        {
            "type": "grid",
            "title": t["room_sensors"],
            "columns": 2,
            "square": False,
            "cards": sensor_tiles,
        },
        {
            "type": "tile",
            "entity": ids.reference,
            "name": t["boiler_reads"],
            "state_content": ["state", "rooms"],
            "grid_options": {"columns": 12, "rows": 1},
        },
    ]
    if ids.boiler:
        heating_cards.append({"type": "thermostat", "entity": ids.boiler, "name": t["boiler"]})
    heating_cards += thermostats
    maintenance_cards: list[Any] = [_diagnostics_entities(c, ids, t)]
    if ids.emergency:
        maintenance_cards.append(
            {
                "type": "alarm-panel",
                "entity": ids.emergency,
                "name": t["emergency_btn"],
                "states": ["arm_away"],
            }
        )
    if valves:
        maintenance_cards.append(_entities(t["valves"], valves))
    maintenance_cards.append(_docs_button(t))

    room_sensors = [{"entity": r.sensor, "name": r.name} for r in c.rooms]
    summary = [
        _entities(
            t["current"],
            room_sensors + [{"type": "divider"}, ids.average, ids.minimum, ids.maximum, ids.reference],
        ),
        _entities(t["summary"], [ids.on_time, ids.cycles, ids.avg_cycle]),
        _entities(
            t["last_reading"], [{**s, "secondary_info": "last-updated"} for s in room_sensors]
        ),
        _entities(t["balance"], [ids.spread]),
    ]
    graphs = (
        [_chart_export_card(c, ids, t)]
        + _common_charts(c, ids, t)
        + _weekly_charts(c, ids, t)
    )
    return [
        _view(t["heating"], "heating", ICON, [_section(heating_cards, 4)]),
        _schedule_view(t),
        _view(
            t["maintenance"], "maintenance", "mdi:wrench",
            [_section(maintenance_cards, 4)],
        ),
        _view(
            t["charts"], "charts", "mdi:chart-line",
            [_section(summary), _section(_full_width_cards(graphs), 4)],
        ),
    ]


def _docs_button(t: dict[str, str]) -> dict[str, Any]:
    return {
        "type": "button",
        "name": t["docs"],
        "icon": "mdi:book-open-variant",
        "tap_action": {"action": "url", "url_path": DOCS_URL},
        "grid_options": {"columns": 12, "rows": 1},
    }


def _diagnostics_entities(c: HeatingController, ids: Ids, t: dict[str, str]) -> dict[str, Any]:
    rows: list[Any] = [ids.window_temp]
    for room in c.rooms:
        rows += [
            {"type": "section", "label": room.name},
            ids.window_open[room.id],
            ids.sensor_problem[room.id],
            ids.not_heating[room.id],
        ]
    return _entities(t["diagnostics"], rows, show_header_toggle=False)


# ---------- enhanced layout (Mushroom & friends) ----------


def _chip(entity: str | None, icon: str, color: str, toggle: bool = False) -> dict[str, Any] | None:
    if not entity:
        return None
    chip: dict[str, Any] = {"type": "entity", "entity": entity, "icon": icon, "icon_color": color}
    if toggle:
        chip["tap_action"] = {"action": "toggle"}
    return chip


def _m_entity(entity: str | None, name: str, icon: str, color: str, **extra: Any) -> dict[str, Any] | None:
    if not entity:
        return None
    card: dict[str, Any] = {
        "type": "custom:mushroom-entity-card",
        "entity": entity,
        "icon": icon,
        "icon_color": color,
        **extra,
    }
    if name:
        card["name"] = name
    return card


def _m_toggle(entity: str | None, name: str, icon: str, color: str, **extra: Any) -> dict[str, Any] | None:
    return _m_entity(entity, name, icon, color, tap_action={"action": "toggle"}, **extra)


def _m_number(entity: str | None, name: str, icon: str, color: str) -> dict[str, Any] | None:
    if not entity:
        return None
    return {
        "type": "custom:mushroom-number-card",
        "entity": entity,
        "name": name,
        "icon": icon,
        "icon_color": color,
        "display_mode": "buttons",
    }


def _m_climate(entity: str | None, name: str) -> dict[str, Any] | None:
    if not entity:
        return None
    return {
        "type": "custom:mushroom-climate-card",
        "entity": entity,
        "name": name,
        "show_temperature_control": True,
        "collapsible_controls": False,
        "layout": "horizontal",
    }


def _m_action(primary: str, icon: str, color: str, service: str, data: dict[str, Any] | None = None,
              secondary: str | None = None, columns: int = 12, vertical: bool = False) -> dict[str, Any]:
    action: dict[str, Any] = {"action": "perform-action", "perform_action": service}
    if data:
        action["data"] = data
    card: dict[str, Any] = {
        "type": "custom:mushroom-template-card",
        "primary": primary,
        "icon": icon,
        "icon_color": color,
        "tap_action": action,
        "grid_options": {"columns": columns},
    }
    if secondary:
        card["secondary"] = secondary
    if vertical:
        card["layout"] = "vertical"
    return card


def _enhanced_views(
    c: HeatingController, ids: Ids, t: dict[str, str], cards: set[str]
) -> list[dict[str, Any]]:
    views = [_enhanced_heating(c, ids, t)]
    views.append(_schedule_view(t))
    views.append(_maintenance_view(c, ids, t))
    views.append(_enhanced_charts(c, ids, t, cards))
    return views


def _enhanced_heating(c: HeatingController, ids: Ids, t: dict[str, str]) -> dict[str, Any]:
    header = _section(
        [
            {"type": "heading", "heading": t["heating"], "heading_style": "title", "icon": ICON},
            {
                "type": "custom:mushroom-chips-card",
                "alignment": "start",
                "chips": _clean(
                    [
                        _chip(ids.master, "mdi:power", "orange", toggle=True),
                        _chip(ids.multizone, "mdi:home-thermometer", "teal", toggle=True),
                        _chip(ids.mode, "mdi:tune-variant", "purple"),
                        _chip(ids.away, "mdi:home-export-outline", "blue", toggle=True),
                        _chip(ids.boiler, "mdi:fire", "red"),
                        _chip(ids.boost, "mdi:fire-circle", "red", toggle=True),
                        _chip(ids.average, "mdi:home-thermometer", "green"),
                    ]
                ),
            },
        ],
        4,
    )

    boiler = _section(
        [
            _heading(t["boiler"], "mdi:fire"),
            _m_climate(ids.boiler, t["boiler"]),
            {
                "type": "custom:mushroom-template-card",
                "entity": ids.reference,
                "primary": t["boiler_reads"],
                "secondary": (
                    f"{{{{ states('{ids.reference}') }}}}°C · "
                    f"{{{{ state_attr('{ids.reference}', 'rooms') }}}}"
                ),
                "icon": "mdi:thermometer-auto",
                "icon_color": "orange",
                "layout": "horizontal",
                "grid_options": {"columns": 12},
            },
        ]
    )

    presence = _section(
        [
            _heading(t["mode_presence"], "mdi:account-clock"),
            _m_toggle(ids.master, t["heating_on"], "mdi:power", "orange", grid_options={"columns": 12}),
            _m_toggle(ids.multizone, "Multizone", "mdi:home-thermometer", "teal", grid_options={"columns": 12}),
            _m_toggle(ids.away, t["away"], "mdi:home-export-outline", "blue", grid_options={"columns": 12}),
            {
                "type": "custom:mushroom-select-card",
                "entity": ids.mode,
                "name": t["mode"],
                "icon": "mdi:tune-variant",
                "icon_color": "purple",
            }
            if ids.mode
            else None,
            _m_number(ids.away_temp, t["away_temp"], "mdi:snowflake-thermometer", "blue"),
            *[
                _m_entity(p, "", "mdi:account", "teal", grid_options={"columns": 6})
                for p in c.persons
            ],
        ]
    )

    sections = [header, boiler, presence, _boost_section(c, ids, t)]
    for index, room in enumerate(c.rooms):
        icon = _room_icon(index)
        sections.append(
            _section(
                [
                    _heading(room.name, icon),
                    _m_climate(room.climate, room.name),
                    _m_entity(room.sensor, t["room_temp"], "mdi:thermometer", "red"),
                    _m_toggle(ids.use_for_boiler[room.id], t["use_for_boiler"], ICON, "orange"),
                    _m_number(ids.comfort[room.id], t["comfort"], "mdi:sun-thermometer", "orange"),
                    _m_number(ids.eco[room.id], t["eco"], "mdi:leaf", "green"),
                ]
            )
        )
    return _view(t["heating"], "heating", ICON, sections, dense_section_placement=True)


def _boost_section(c: HeatingController, ids: Ids, t: dict[str, str]) -> dict[str, Any]:
    boost, end = ids.boost, ids.boost_end
    service = f"{DOMAIN}.start_boost"
    columns = max(3, 12 // max(1, len(c.rooms)))
    status = (
        {
            "type": "custom:mushroom-template-card",
            "entity": boost,
            "primary": (
                f"{{{{ '{t['boost_on']}' if is_state('{boost}', 'on') else '{t['boost_off']}' }}}}"
            ),
            "secondary": (
                f"{{% if is_state('{boost}', 'on') and states('{end}') not in ['unknown', 'unavailable'] %}}"
                f"{t['ends_at']} {{{{ as_local(as_datetime(states('{end}'))).strftime('%H:%M') }}}} · "
                f"{t['left']} {{{{ ((as_datetime(states('{end}')) - now()).total_seconds() / 60) | round(0) | int }}}} min"
                f"{{% else %}}{t['no_boost']}{{% endif %}}"
            ),
            "icon": "mdi:fire-circle",
            "icon_color": f"{{{{ 'red' if is_state('{boost}', 'on') else 'disabled' }}}}",
            "tap_action": {"action": "toggle"},
            "grid_options": {"columns": 12},
        }
        if boost and end
        else None
    )
    return _section(
        [
            _heading(t["boost"], "mdi:fire-circle"),
            status,
            *[
                _m_toggle(
                    ids.boost_room[room.id], room.name, _room_icon(i), "red",
                    layout="vertical", secondary_info="none", grid_options={"columns": columns},
                )
                for i, room in enumerate(c.rooms)
            ],
            _m_number(ids.boost_hours, t["duration"], "mdi:timer-outline", "orange"),
            _m_number(ids.boost_temp, t["temperature"], "mdi:thermometer-plus", "red"),
            _m_action(t["start_boost"], "mdi:fire", "red", service, secondary=t["start_boost_sub"]),
            _m_action(t["half_hour"], "mdi:timer-outline", "orange", service, {"hours": 0.5}, columns=4, vertical=True),
            _m_action(t["one_hour"], "mdi:timer-outline", "orange", service, {"hours": 1}, columns=4, vertical=True),
            _m_action(t["two_hours"], "mdi:timer-outline", "orange", service, {"hours": 2}, columns=4, vertical=True),
            _m_action(
                t["stop_boost"], "mdi:fire-off", "blue", f"{DOMAIN}.stop_boost",
                secondary=t["stop_boost_sub"],
            ),
        ]
    )


def _schedule_view(t: dict[str, str]) -> dict[str, Any]:
    return _view(
        t["schedule"], "schedule", "mdi:calendar-clock",
        [
            _section(
                [
                    {"type": "custom:aquecimento-ninjas-schedule-card"},
                ],
                4,
            )
        ],
    )


def _valve_card(room: Room, ids: Ids, t: dict[str, str]) -> dict[str, Any]:
    batteries = ", ".join(f"states('{b}')" for b in room.batteries)
    windows = ", ".join(f"'{w}'" for w in room.windows)
    battery_txt = (
        f"🔋 {{{{ [{batteries}] | map('int', 0) | map('string') | join('% / ') }}}}%"
        if room.batteries
        else ""
    )
    window_txt = (
        f"{{{{ '{t['window_open']}' if [{windows}] | select('is_state', 'on') | list | count > 0 "
        f"else '{t['window_closed']}' }}}}"
        if room.windows
        else ""
    )
    cmd = ids.last_command.get(room.id)
    lines = [" · ".join(x for x in (battery_txt, window_txt) if x)]
    if cmd:
        lines.append(
            f"{t['last_cmd']}: {{% if states('{cmd}') not in ['unknown', 'unavailable'] %}}"
            f"{{{{ relative_time(as_datetime(states('{cmd}'))) }}}} {t['ago']}"
            f"{{% if state_attr('{cmd}', 'pending') %}} · {t['unconfirmed']}"
            f"{{% elif state_attr('{cmd}', 'command_status') == 'failed' %}} · "
            f"{t['confirmation_failed']}"
            f"{{% elif state_attr('{cmd}', 'command_status') == 'confirmed' %}} · {t['confirmed']}{{% endif %}}"
            f"{{% else %}}{t['never']}{{% endif %}}"
        )
    if cmd:
        reasons = "{" + ", ".join(f"'{k}': '{t['r_' + k]}'" for k in _REASONS) + "}"
        lines.append(
            f"{t['plan']}: {{% set p = state_attr('{cmd}', 'plan_target') %}}"
            "{{ (p ~ ' °C · ') if p is not none else '' }}"
            "{{ " + reasons + ".get(state_attr('" + cmd + "', 'plan_reason'), '') }}"
        )
    sensor = room.sensor
    lines.append(
        f"{t['sensor']}: {{{{ states('{sensor}') }}}} °C"
        f"{{% set r = expand('{sensor}') %}}"
        f"{{% if r and r[0].last_reported %}} · {{{{ relative_time(r[0].last_reported) }}}} {t['ago']}{{% endif %}}"
    )
    clim = room.climate
    lines.append(
        f"{t['thermostat']}: {{{{ states('{clim}') }}}} · {{{{ state_attr('{clim}', 'temperature') }}}} °C"
        f" · {{{{ state_attr('{clim}', 'hvac_action') or '-' }}}}"
    )
    for valve in room.valves:
        lines.append(
            f"{{{{ state_attr('{valve}', 'friendly_name') or '{valve}' }}}}: "
            f"{{% set r = expand('{valve}') %}}"
            f"{{% if r and r[0].last_reported %}}{{{{ relative_time(r[0].last_reported) }}}} {t['ago']}"
            f"{{% else %}}{t['never']}{{% endif %}}"
        )
    pending = (
        f"state_attr('{cmd}', 'command_status') == 'failed' or "
        f"(state_attr('{cmd}', 'pending') and (now() - as_datetime(states('{cmd}'))).total_seconds() > 180)"
        if cmd
        else "false"
    )
    open_test = f"[{windows}] | select('is_state', 'on') | list | count > 0" if room.windows else "false"
    low_test = (
        f"[{batteries}] | map('int', 100) | min < 20" if room.batteries else "false"
    )
    return {
        "type": "custom:mushroom-template-card",
        "primary": room.name,
        "secondary": "\n".join(x for x in lines if x),
        "multiline_secondary": True,
        "icon": "mdi:valve",
        "icon_color": (
            f"{{{{ 'red' if {open_test} or {pending} else ('orange' if {low_test} else 'green') }}}}"
        ),
        "entity": (room.batteries or room.windows or [room.climate])[0],
        "grid_options": {"columns": 12},
    }


def _status_card(room: Room, ids: Ids, t: dict[str, str]) -> dict[str, Any]:
    win, sensor, heating = ids.window_open[room.id], ids.sensor_problem[room.id], ids.not_heating[room.id]
    checks = [(win, t["paused"]), (sensor, t["sensor_problem"]), (heating, t["not_heating"])]
    parts = " ".join(
        f"{{% if is_state('{e}', 'on') %}}{{% set ns.l = ns.l + ['{label}'] %}}{{% endif %}}"
        for e, label in checks
        if e
    )
    any_on = " or ".join(f"is_state('{e}', 'on')" for e, _ in checks if e) or "false"
    return {
        "type": "custom:mushroom-template-card",
        "primary": room.name,
        "secondary": (
            f"{{% set ns = namespace(l=[]) %}}{parts}"
            f"{{{{ ns.l | join(' · ') if ns.l else '{t['all_ok']}' }}}}"
        ),
        "icon": "mdi:stethoscope",
        "icon_color": f"{{{{ 'red' if {any_on} else 'green' }}}}",
        "entity": heating or room.climate,
        "grid_options": {"columns": 12},
    }


def _maintenance_view(c: HeatingController, ids: Ids, t: dict[str, str]) -> dict[str, Any]:
    sections = [
        _section(
            [
                _heading(t["diagnostics"], "mdi:stethoscope"),
                _m_toggle(ids.window_temp, t["window_temp"], "mdi:window-open-variant", "blue",
                          grid_options={"columns": 12}),
                *[_status_card(r, ids, t) for r in c.rooms],
            ],
            2,
        )
    ]
    sections.append(
        _section(
            [_heading(t["valves"], "mdi:valve")] + [_valve_card(r, ids, t) for r in c.rooms],
            2,
        )
    )
    if ids.emergency:
        sections.append(
            _section(
                [
                    _heading(t["emergency"], "mdi:fire-alert"),
                    {
                        "type": "custom:mushroom-alarm-control-panel-card",
                        "entity": ids.emergency,
                        "name": t["emergency_btn"],
                        "states": ["armed_away"],
                        "grid_options": {"columns": 12},
                    },
                ],
                2,
            )
        )
    sections.append(
        _section(
            [
                _heading(t["docs"], "mdi:book-open-variant"),
                {
                    "type": "custom:mushroom-template-card",
                    "primary": t["docs"],
                    "secondary": t["docs_sub"],
                    "icon": "mdi:book-open-variant",
                    "icon_color": "blue",
                    "tap_action": {"action": "url", "url_path": DOCS_URL},
                    "grid_options": {"columns": 12},
                },
            ],
            2,
        )
    )
    return _view(t["maintenance"], "maintenance", "mdi:wrench", sections)


def _enhanced_charts(
    c: HeatingController, ids: Ids, t: dict[str, str], cards: set[str]
) -> dict[str, Any]:
    summary = _section(
        _full_width_cards([
            _heading(t["summary"], "mdi:chart-box-outline"),
            {
                "type": "custom:mushroom-chips-card",
                "alignment": "start",
                "chips": _clean(
                    [
                        _chip(ids.average, "mdi:home-thermometer", "green"),
                        _chip(ids.minimum, "mdi:thermometer-low", "blue"),
                        _chip(ids.maximum, "mdi:thermometer-high", "red"),
                        _chip(ids.reference, "mdi:fire", "orange"),
                        _chip(ids.on_time, "mdi:timer-outline", "orange"),
                        _chip(ids.cycles, "mdi:sync", "purple"),
                        _chip(ids.avg_cycle, "mdi:timer-sand", "purple"),
                    ]
                ),
            },
        ]),
        4,
    )
    current = _section(
        _full_width_cards([_heading(t["current"], "mdi:thermometer")]
        + [
            _m_entity(r.sensor, r.name, _room_icon(i), "red")
            for i, r in enumerate(c.rooms)
        ]),
        4,
    )
    balance = _section(
        _full_width_cards([
            _heading(t["balance"], "mdi:scale-balance"),
            _m_entity(ids.spread, t["spread"], "mdi:arrow-expand-vertical", "blue"),
            _heading(t["last_reading"], "mdi:thermometer-water"),
            *_room_reading_cards(c, ids, t),
        ]),
        4,
    )

    history: list[Any] = [
        _heading(t["history"], "mdi:chart-line"),
        _chart_export_card(c, ids, t),
        _history(
            t["rooms_temp_24h"],
            [{"entity": r.sensor, "name": r.name} for r in c.rooms],
            24,
        ),
    ]
    history += _common_charts(c, ids, t)
    sensors = _room_sensors(c, t, ids)
    if "mini_graph" in cards:
        history.append(
            {
                "type": "custom:mini-graph-card",
                "name": t["sensors_24h"],
                "hours_to_show": 24,
                "points_per_hour": 4,
                "line_width": 2,
                "smoothing": True,
                "show": {"legend": True, "fill": False, "points": False},
                "entities": sensors,
            }
        )
    else:
        history.append(_history(t["sensors_24h"], sensors, 24))
    history += _weekly_charts(c, ids, t)

    return _view(
        t["charts"], "charts", "mdi:chart-line",
        [summary, current, balance, _section(_full_width_cards(history), 4)],
    )
