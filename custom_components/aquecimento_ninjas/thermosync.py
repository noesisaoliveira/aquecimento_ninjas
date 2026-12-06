"""Recorder-backed ThermoSync analysis coordinator."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from functools import partial
import logging
from typing import Any

from homeassistant.components.recorder import history
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, State, callback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    CONF_SCHEDULE_ENTITY,
    CONF_THERMOSYNC_ENABLED,
    CONF_THERMOSYNC_NOTIFY,
    CONF_THERMOSYNC_NOTIFY_ENABLED,
    CONF_THERMOSYNC_OUTDOOR_SENSOR,
    CONF_THERMOSYNC_ROOMS,
    CONF_THERMOSYNC_WEATHER,
    DOMAIN,
)
from .controller import HeatingController, Room
from .thermosync_model import (
    ThermalSample,
    combine_models,
    fit_thermal_model,
    heating_needed,
    latest_start_time,
    parse_forecast_datetime,
    parse_schedule_time,
    predict_temperature,
    schedule_response_diagnostics,
)

_LOGGER = logging.getLogger(__name__)
_HISTORY_DAYS = 7
_FORECAST_DAYS = 7
# Recalculated start times drift by a few minutes, so notify within this lead.
_NOTIFY_LEAD = timedelta(minutes=10)


class ThermoSyncCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fit room models from Recorder history and project upcoming comfort periods."""

    def __init__(self, hass: HomeAssistant, controller: HeatingController) -> None:
        self.controller = controller
        self.config = controller.config
        self._notification_store = Store(
            hass, 1, f"{DOMAIN}_{controller.entry.entry_id}_thermosync_notifications"
        )
        self._sent_periods: set[str] = set()
        self._notification_unsub = None
        self._sending_periods: set[str] = set()
        self._state_unsubs: list[CALLBACK_TYPE] = []
        self._debounce_unsub: CALLBACK_TYPE | None = None
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_thermosync",
            update_interval=timedelta(minutes=30),
        )

    async def async_load_notification_state(self) -> None:
        stored = await self._notification_store.async_load()
        if isinstance(stored, dict) and isinstance(stored.get("sent_periods"), list):
            cutoff = dt_util.utcnow() - timedelta(days=30)
            self._sent_periods = {
                value
                for value in stored["sent_periods"]
                if isinstance(value, str)
                and (parsed := dt_util.parse_datetime(value)) is not None
                and dt_util.as_utc(parsed) >= cutoff
            }

    async def async_stop(self) -> None:
        for unsubscribe in self._state_unsubs:
            unsubscribe()
        self._state_unsubs.clear()
        if self._debounce_unsub is not None:
            self._debounce_unsub()
            self._debounce_unsub = None
        if self._notification_unsub is not None:
            self._notification_unsub()
            self._notification_unsub = None
        await self.async_shutdown()

    def async_start(self) -> None:
        selected_ids = set(self.config.get(CONF_THERMOSYNC_ROOMS, []))
        rooms = [room for room in self.controller.rooms if room.id in selected_ids]
        entity_ids = [room.sensor for room in rooms]
        entity_ids.extend(window for room in rooms for window in room.windows)
        entity_ids.extend(
            entity
            for entity in (
                self.config.get(CONF_THERMOSYNC_WEATHER),
                self.config.get(CONF_THERMOSYNC_OUTDOOR_SENSOR),
                self.controller.config.get(CONF_SCHEDULE_ENTITY),
                self.controller._stats_source(),
            )
            if entity
        )
        if entity_ids:
            self._state_unsubs.append(
                async_track_state_change_event(
                    self.hass,
                    list(dict.fromkeys(entity_ids)),
                    self._schedule_debounced_refresh,
                )
            )

    @callback
    def _schedule_debounced_refresh(self, _event: Any) -> None:
        if self._debounce_unsub is not None:
            self._debounce_unsub()
        self._debounce_unsub = async_call_later(
            self.hass, 30, self._async_delayed_refresh
        )

    async def _async_delayed_refresh(self, _now: datetime) -> None:
        self._debounce_unsub = None
        await self.async_refresh()

    async def _async_update_data(self) -> dict[str, Any]:
        if not self.config.get(CONF_THERMOSYNC_ENABLED, False):
            return {
                "status": "not_configured",
                "reason": "enable_thermosync",
                "rooms": {},
                "periods": [],
            }
        weather_entity = self.config.get(CONF_THERMOSYNC_WEATHER)
        outdoor_sensor_entity = self.config.get(CONF_THERMOSYNC_OUTDOOR_SENSOR)
        selected_ids = set(self.config.get(CONF_THERMOSYNC_ROOMS, []))
        rooms = [room for room in self.controller.rooms if room.id in selected_ids]
        boiler_entity = self.controller._stats_source()
        if not weather_entity or not rooms or not boiler_entity:
            return {
                "status": "not_configured",
                "reason": "settings_required",
                "rooms": {},
                "periods": [],
            }

        now = dt_util.utcnow()
        start = now - timedelta(days=_HISTORY_DAYS)
        entity_ids = list(
            dict.fromkeys(
                [room.sensor for room in rooms]
                + [window for room in rooms for window in room.windows]
                + [weather_entity, outdoor_sensor_entity or weather_entity, boiler_entity]
            )
        )
        try:
            states = await self.hass.async_add_executor_job(
                partial(
                    history.get_significant_states,
                    self.hass,
                    start,
                    now,
                    entity_ids=entity_ids,
                    significant_changes_only=False,
                    include_start_time_state=True,
                )
            )
            forecast_response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"type": "hourly"},
                target={"entity_id": weather_entity},
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001 - Recorder/weather are optional runtime services
            raise UpdateFailed(f"Could not load ThermoSync input data: {err}") from err

        outdoor_source = outdoor_sensor_entity or weather_entity
        samples = _synchronized_samples(
            self.hass,
            rooms,
            states,
            states.get(outdoor_source, []),
            boiler_entity,
            outdoor_sensor_entity,
        )
        forecast = _forecast_points(self.hass, forecast_response, weather_entity)
        current_outdoor_state = self.hass.states.get(outdoor_source)
        current_outdoor = (
            _temperature_celsius(self.hass, current_outdoor_state)
            if outdoor_sensor_entity
            else _weather_temperature(self.hass, current_outdoor_state)
        )
        if current_outdoor is not None and forecast:
            forecast = [(at, temperature) for at, temperature in forecast if at > now]
            forecast.insert(0, (now, current_outdoor))
        periods, schedule_diagnostics = await self._async_schedule_periods(now)

        room_results: dict[str, dict[str, Any]] = {}
        for room in rooms:
            model = fit_thermal_model(samples.get(room.id, []))
            if calibration := getattr(self.controller, "calibration", None):
                model = combine_models(model, calibration.calibration_models(room.id))
            current = _temperature_celsius(self.hass, self.hass.states.get(room.sensor))
            comfort_helper = self.controller.comfort.get(room.id)
            target = (
                float(comfort_helper.native_value)
                if comfort_helper is not None and comfort_helper.native_value is not None
                else _comfort_target(self.hass, self.hass.states.get(room.climate))
            )
            recommendations = []
            comfort_projections = []
            if model is not None and current is not None and target is not None:
                for comfort_at in periods:
                    projected_without_heating = predict_temperature(
                        model,
                        indoor_c=current,
                        at=now,
                        heat_start=comfort_at,
                        until=comfort_at,
                        outdoor_forecast=forecast,
                    )
                    needs_heating = heating_needed(projected_without_heating, target)
                    comfort_projections.append(
                        {
                            "comfort_at": comfort_at,
                            "projected_without_heating_c": projected_without_heating,
                            "heating_needed": needs_heating,
                            "room_id": room.id,
                            "room_name": room.name,
                            "target_c": target,
                        }
                    )
                    if needs_heating is not True:
                        continue
                    calculation_target = target
                    recommended_at = latest_start_time(
                        model,
                        indoor_c=current,
                        target_c=calculation_target,
                        now=now,
                        comfort_at=comfort_at,
                        outdoor_forecast=forecast,
                    )
                    if (
                        recommended_at is None
                        and predict_temperature(
                            model,
                            indoor_c=current,
                            at=now,
                            heat_start=now,
                            until=comfort_at,
                            outdoor_forecast=forecast,
                        )
                        is not None
                        and min(forecast, key=lambda point: abs(point[0] - comfort_at))[1]
                        + model.heat_gain_c_per_hour / model.heat_loss_per_hour
                        >= target
                    ):
                        # Reachable with heating but too late for the target: start now.
                        recommended_at = now
                    if recommended_at is not None:
                        recommendations.append(
                            {
                                "comfort_at": comfort_at,
                                "start_at": recommended_at,
                                "target_c": target,
                                "calculation_target_c": calculation_target,
                                "projected_without_heating_c": projected_without_heating,
                            }
                        )
            room_results[room.id] = {
                "name": room.name,
                "sensor": room.sensor,
                "current_c": current,
                "target_c": target,
                "model": model,
                "sample_count": len(samples.get(room.id, [])),
                "recommendations": recommendations,
                "comfort_projections": comfort_projections,
            }

        all_recommendations = [
            {**recommendation, "room_id": room_id, "room_name": result["name"]}
            for room_id, result in room_results.items()
            for recommendation in result["recommendations"]
        ]
        models_ready = all(
            room_results[room.id]["model"] is not None
            and room_results[room.id]["current_c"] is not None
            and room_results[room.id]["target_c"] is not None
            for room in rooms
        )
        next_recommendation = None
        no_heat_decision = None
        if models_ready:
            for comfort_at in periods:
                period_key = comfort_at.isoformat()
                if period_key in self._sent_periods:
                    continue
                period_projections = [
                    projection
                    for result in room_results.values()
                    for projection in result["comfort_projections"]
                    if projection["comfort_at"] == comfort_at
                ]
                candidates = [
                    item
                    for item in all_recommendations
                    if item["comfort_at"] == comfort_at
                ]
                if candidates:
                    next_recommendation = min(candidates, key=lambda item: item["start_at"])
                    break
                elif (
                    len(period_projections) == len(rooms)
                    and all(
                        item["heating_needed"] is False
                        for item in period_projections
                    )
                ):
                    reference = min(
                        period_projections,
                        key=lambda item: (
                            item["projected_without_heating_c"] - item["target_c"]
                        ),
                    )
                    no_heat_decision = {
                        **reference,
                        "start_at": None,
                        "decision": "do_not_heat",
                        "calculation_target_c": reference["target_c"],
                    }
                    break
        next_result = next_recommendation or no_heat_decision
        ready = next_recommendation is not None
        if ready:
            status, reason = "ready", ""
        elif no_heat_decision is not None:
            status, reason = "no_heating_needed", "projected_temperature_meets_target"
        elif not forecast:
            status, reason = "forecast_unavailable", "hourly_forecast_missing"
        elif not periods:
            status, reason = "schedule_unavailable", "no_upcoming_comfort_period"
        else:
            status, reason = "insufficient_data", "room_model_or_forecast_coverage_missing"
        if next_result is not None:
            result = room_results[next_result["room_id"]]
            model = result["model"]
            heat_start = next_result.get("start_at") or next_result["comfort_at"]
            projection = [
                {
                    "at": now.isoformat(),
                    "temperature_c": round(result["current_c"], 2),
                }
            ]
            cursor = now + timedelta(minutes=30)
            while cursor < next_result["comfort_at"]:
                temperature = predict_temperature(
                    model,
                    indoor_c=result["current_c"],
                    at=now,
                    heat_start=heat_start,
                    until=cursor,
                    outdoor_forecast=forecast,
                )
                if temperature is None:
                    projection = []
                    break
                projection.append(
                    {"at": cursor.isoformat(), "temperature_c": round(temperature, 2)}
                )
                cursor += timedelta(minutes=30)
            if projection and projection[-1]["at"] != next_result["comfort_at"].isoformat():
                temperature = predict_temperature(
                    model,
                    indoor_c=result["current_c"],
                    at=now,
                    heat_start=heat_start,
                    until=next_result["comfort_at"],
                    outdoor_forecast=forecast,
                )
                if temperature is not None:
                    projection.append(
                        {
                            "at": next_result["comfort_at"].isoformat(),
                            "temperature_c": round(temperature, 2),
                        }
                    )
            if (
                projection
                and projection[-1]["at"] == next_result["comfort_at"].isoformat()
            ):
                next_result["predicted_at_comfort_c"] = projection[-1]["temperature_c"]
            next_result["projection"] = projection
        analysis_rooms = []
        for room_id, result in room_results.items():
            model = result["model"]
            room_projection = next(
                (
                    item
                    for item in result["comfort_projections"]
                    if next_result is not None
                    and item["comfort_at"] == next_result["comfort_at"]
                ),
                None,
            )
            room_recommendation = next(
                (
                    item
                    for item in all_recommendations
                    if next_result is not None
                    and item["room_id"] == room_id
                    and item["comfort_at"] == next_result["comfort_at"]
                ),
                None,
            )
            analysis_rooms.append(
                {
                    "name": result["name"],
                    "current_c": result["current_c"],
                    "target_c": result["target_c"],
                    "sample_count": result["sample_count"],
                    "model_sample_count": model.sample_count if model else 0,
                    "heating_sample_count": model.heating_sample_count if model else 0,
                    "cooling_sample_count": model.cooling_sample_count if model else 0,
                    "heat_gain_c_per_hour": model.heat_gain_c_per_hour if model else None,
                    "heat_loss_per_hour": model.heat_loss_per_hour if model else None,
                    "fit_error_c_per_hour": model.rmse_c_per_hour if model else None,
                    "confidence": model.confidence if model else None,
                    "calibration_count": model.calibration_count if model else 0,
                    "projected_without_heating_c": (
                        room_projection["projected_without_heating_c"]
                        if room_projection
                        else None
                    ),
                    "heating_needed": (
                        room_projection["heating_needed"] if room_projection else None
                    ),
                    "recommended_start_at": (
                        room_recommendation["start_at"] if room_recommendation else None
                    ),
                    "calculation_target_c": (
                        room_recommendation["calculation_target_c"]
                        if room_recommendation
                        else None
                    ),
                }
            )
        analysis = {
            "completed_at": now,
            "history_days": _HISTORY_DAYS,
            "schedule_entity": self.config.get(CONF_SCHEDULE_ENTITY),
            "weather_entity": weather_entity,
            "outdoor_source": outdoor_sensor_entity or weather_entity,
            "boiler_entity": boiler_entity,
            "forecast_point_count": len(forecast),
            "forecast_until": forecast[-1][0] if forecast else None,
            "rooms": analysis_rooms,
        }
        if next_result is not None:
            analysis.update(
                {
                    "decision": next_result.get("decision", "heat"),
                    "comfort_at": next_result["comfort_at"],
                    "start_at": next_result.get("start_at"),
                    "room_name": next_result["room_name"],
                    "target_c": next_result["target_c"],
                    "calculation_target_c": next_result["calculation_target_c"],
                    "projected_without_heating_c": next_result.get(
                        "projected_without_heating_c"
                    ),
                    "predicted_at_comfort_c": next_result.get("predicted_at_comfort_c"),
                }
            )
        self._schedule_notification(next_recommendation)
        return {
            "status": status,
            "reason": reason,
            "updated_at": now,
            "weather_entity": weather_entity,
            "forecast": forecast,
            "schedule_diagnostics": schedule_diagnostics,
            "rooms": room_results,
            "periods": periods,
            "recommendations": all_recommendations,
            "next": next_result,
            "analysis": analysis,
        }

    def _schedule_notification(self, recommendation: dict[str, Any] | None) -> None:
        if self._notification_unsub is not None:
            self._notification_unsub()
            self._notification_unsub = None
        if (
            recommendation is None
            or not self.config.get(CONF_THERMOSYNC_NOTIFY)
            or not self.config.get(CONF_THERMOSYNC_NOTIFY_ENABLED, True)
            or self.controller.calibration_active
        ):
            return
        period_key = recommendation["comfort_at"].isoformat()
        if period_key in self._sent_periods or period_key in self._sending_periods:
            return
        notify_at = recommendation["start_at"] - _NOTIFY_LEAD
        if notify_at <= dt_util.utcnow():
            self._sending_periods.add(period_key)
            self.hass.async_create_task(self._async_send_notification(recommendation))
            return
        self._notification_unsub = async_track_point_in_utc_time(
            self.hass, self._async_notification_due, notify_at
        )

    async def _async_notification_due(self, _now: datetime) -> None:
        self._notification_unsub = None
        await self.async_refresh()

    async def _async_send_notification(self, recommendation: dict[str, Any]) -> None:
        period_key = recommendation["comfort_at"].isoformat()
        try:
            await self._async_deliver_notification(recommendation, period_key)
        finally:
            self._sending_periods.discard(period_key)

    async def _async_deliver_notification(
        self, recommendation: dict[str, Any], period_key: str
    ) -> None:
        service = self.config.get(CONF_THERMOSYNC_NOTIFY, "")
        now = dt_util.utcnow()
        if not service or recommendation["comfort_at"] <= now:
            return
        start_at = recommendation["start_at"]
        start_now = start_at <= now + timedelta(minutes=1)
        local_start = dt_util.as_local(start_at).strftime("%H:%M")
        local_comfort = dt_util.as_local(recommendation["comfort_at"]).strftime("%H:%M")
        room = recommendation["room_name"]
        if self.controller.lang == "pt":
            title = "ThermoSync: hora de iniciar"
            message = (
                f"Liga já o aquecimento para o período de conforto das {local_comfort}."
                if start_now
                else f"Liga o aquecimento às {local_start} para o período de conforto das "
                f"{local_comfort}."
            ) + f" Divisão de referência: {room}."
        else:
            title = "ThermoSync: heating start time"
            message = (
                f"Start heating now for the comfort period at {local_comfort}."
                if start_now
                else f"Start heating at {local_start} for the comfort period at "
                f"{local_comfort}."
            ) + f" Limiting room: {room}."
        try:
            await self.hass.services.async_call(
                "notify",
                service.removeprefix("notify."),
                {"title": title, "message": message},
                blocking=True,
            )
        except Exception:  # noqa: BLE001 - notification service may be removed
            _LOGGER.exception("Could not send the ThermoSync notification")
            return
        self._sent_periods.add(period_key)
        cutoff = dt_util.utcnow() - timedelta(days=30)
        self._sent_periods = {
            value
            for value in self._sent_periods
            if (parsed := dt_util.parse_datetime(value)) is not None
            and dt_util.as_utc(parsed) >= cutoff
        }
        await self._notification_store.async_save(
            {"sent_periods": sorted(self._sent_periods)}
        )
        await self.async_request_refresh()

    async def _async_schedule_periods(
        self, now: datetime
    ) -> tuple[list[datetime], dict[str, Any]]:
        schedule_entity = self.config.get(CONF_SCHEDULE_ENTITY)
        if not schedule_entity:
            return [], schedule_response_diagnostics(None, None)
        try:
            response = await self.hass.services.async_call(
                "schedule",
                "get_schedule",
                {},
                target={"entity_id": schedule_entity},
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001 - schedule helper may be unavailable
            _LOGGER.debug("Could not read the selected ThermoSync schedule", exc_info=True)
            return [], {
                **schedule_response_diagnostics(None, schedule_entity),
                "schedule_error": type(err).__name__,
            }

        diagnostics = schedule_response_diagnostics(response, schedule_entity)
        week = response.get(schedule_entity, {}) if isinstance(response, dict) else {}
        local_now = dt_util.as_local(now)
        periods: list[datetime] = []
        for day_offset in range(_FORECAST_DAYS + 1):
            day = local_now.date() + timedelta(days=day_offset)
            for block in week.get(day.strftime("%A").lower(), []):
                try:
                    start_time = parse_schedule_time(block["from"])
                    if start_time is None:
                        continue
                    comfort_at = datetime.combine(day, start_time, tzinfo=local_now.tzinfo)
                except (KeyError, TypeError, ValueError):
                    continue
                if local_now < comfort_at:
                    periods.append(dt_util.as_utc(comfort_at))
        return sorted(periods), diagnostics


def _synchronized_samples(
    hass: HomeAssistant,
    rooms: list[Room],
    states: dict[str, list[State]],
    outdoor_history: list[State],
    boiler_entity: str,
    outdoor_sensor_entity: str | None,
) -> dict[str, list[ThermalSample]]:
    events: list[tuple[datetime, str, State]] = []
    window_entities = {
        window: room.id for room in rooms for window in room.windows
    }
    for entity_id in (
        [room.sensor for room in rooms]
        + list(window_entities)
        + [boiler_entity]
    ):
        events.extend((state.last_updated, entity_id, state) for state in states.get(entity_id, []))
    events.extend((state.last_updated, "_outdoor", state) for state in outdoor_history)
    events.sort(key=lambda event: event[0])

    indoor: dict[str, float | None] = {room.id: None for room in rooms}
    windows_open: dict[str, bool | None] = {
        room.id: False if not room.windows else None for room in rooms
    }
    entity_to_room = {room.sensor: room for room in rooms}
    outdoor: float | None = None
    heating: bool | None = None
    result: dict[str, list[ThermalSample]] = defaultdict(list)
    index = 0
    while index < len(events):
        at = events[index][0]
        while index < len(events) and events[index][0] == at:
            _, entity_id, state = events[index]
            if entity_id == "_outdoor":
                outdoor = (
                    _temperature_celsius(hass, state)
                    if outdoor_sensor_entity
                    else _weather_temperature(hass, state)
                )
            elif entity_id == boiler_entity:
                heating = _boiler_is_heating(state, boiler_entity)
            elif room_id := window_entities.get(entity_id):
                windows_open[room_id] = (
                    state.state == "on"
                    if state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
                    else None
                )
            elif room := entity_to_room.get(entity_id):
                indoor[room.id] = _temperature_celsius(hass, state)
            index += 1
        if outdoor is None or heating is None:
            continue
        for room in rooms:
            temperature = indoor[room.id]
            if temperature is not None and windows_open[room.id] is False:
                result[room.id].append(ThermalSample(at, temperature, outdoor, heating))
    return result


def _temperature_celsius(hass: HomeAssistant, state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    try:
        value = float(state.state)
        unit = state.attributes.get("unit_of_measurement", hass.config.units.temperature_unit)
        return TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
    except (TypeError, ValueError):
        return None


def _weather_temperature(hass: HomeAssistant, state: State | None) -> float | None:
    if state is None:
        return None
    try:
        value = float(state.attributes["temperature"])
        unit = state.attributes.get("temperature_unit", hass.config.units.temperature_unit)
        return TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
    except (KeyError, TypeError, ValueError):
        return None


def _forecast_points(
    hass: HomeAssistant, response: Any, weather_entity: str
) -> list[tuple[datetime, float]]:
    if not isinstance(response, dict):
        return []
    forecasts = response.get(weather_entity, {}).get("forecast", [])
    weather_state = hass.states.get(weather_entity)
    unit = (
        weather_state.attributes.get("temperature_unit")
        if weather_state is not None
        else None
    ) or hass.config.units.temperature_unit
    points: list[tuple[datetime, float]] = []
    for item in forecasts:
        try:
            at = parse_forecast_datetime(item["datetime"])
            temperature = TemperatureConverter.convert(
                float(item["temperature"]), unit, UnitOfTemperature.CELSIUS
            )
        except (KeyError, TypeError, ValueError):
            continue
        if at is not None:
            points.append((dt_util.as_utc(at), temperature))
    return sorted(points)


def _boiler_is_heating(state: State, entity_id: str) -> bool | None:
    if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    if entity_id.startswith("climate."):
        action = state.attributes.get("hvac_action")
        if action is None:
            return None
        return action == "heating"
    return state.state == "on"


def _comfort_target(hass: HomeAssistant, state: State | None) -> float | None:
    if state is None:
        return None
    for key in ("temperature", "target_temp_high"):
        value = state.attributes.get(key)
        try:
            if value is not None:
                unit = state.attributes.get(
                    "temperature_unit", hass.config.units.temperature_unit
                )
                return TemperatureConverter.convert(
                    float(value), unit, UnitOfTemperature.CELSIUS
                )
        except (TypeError, ValueError):
            continue
    return None