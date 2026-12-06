"""Sensors: boiler reference temperature, house statistics and boiler usage."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, PERCENTAGE, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from . import AquecimentoConfigEntry
from .calibration import CalibrationManager
from .controller import HeatingController, Room
from .entity import AquecimentoEntity
from .thermosync import ThermoSyncCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquecimentoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    c = entry.runtime_data

    def _temps() -> list[float]:
        return c.room_temperatures()

    def _avg() -> float | None:
        t = _temps()
        return round(sum(t) / len(t), 1) if t else None

    def _spread() -> float | None:
        t = _temps()
        return round(max(t) - min(t), 1) if len(t) > 1 else None

    async_add_entities(
        [
            ReferenceSensor(c),
            *[RoomTargetTemperatureSensor(c, room) for room in c.rooms],
            *[
                RoomHumiditySensor(c, room)
                for room in c.rooms
                if _room_has_humidity_source(c, room)
            ],
            TemperatureSensor(c, "average_temperature", "mdi:home-thermometer-outline", _avg),
            TemperatureSensor(
                c, "minimum_temperature", "mdi:thermometer-chevron-down",
                lambda: min(_temps()) if _temps() else None,
            ),
            TemperatureSensor(
                c, "maximum_temperature", "mdi:thermometer-chevron-up",
                lambda: max(_temps()) if _temps() else None,
            ),
            TemperatureSensor(
                c, "temperature_spread", "mdi:arrow-expand-vertical", _spread, is_delta=True
            ),
            BoilerOnTimeSensor(c),
            BoilerCyclesSensor(c),
            BoilerAverageCycleSensor(c),
            BoostEndSensor(c),
            *[LastCommandSensor(c, room) for room in c.rooms],
        ]
    )
    if coordinator := getattr(c, "thermosync_coordinator", None):
        async_add_entities([ThermoSyncNextStartSensor(c, coordinator)])
    if calibration := getattr(c, "calibration", None):
        async_add_entities([ThermoSyncCalibrationSensor(c, calibration)])


def _room_has_humidity_source(controller: HeatingController, room: Room) -> bool:
    if room.humidity_sensor:
        return True
    for entity, attributes in (
        (room.sensor, ("humidity", "relative_humidity")),
        (room.climate, ("current_humidity", "humidity", "relative_humidity")),
    ):
        state = controller.hass.states.get(entity)
        if state and any(state.attributes.get(key) is not None for key in attributes):
            return True
    return False


class _TemperatureBase(AquecimentoEntity, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.controller.signal_temperatures, self._handle_update
            )
        )
        self._handle_update()

    @callback
    def _handle_update(self) -> None:
        self._refresh()
        if self.hass is not None:
            self.async_write_ha_state()

    def _refresh(self) -> None:
        raise NotImplementedError


class ReferenceSensor(_TemperatureBase):
    """Boiler reference, encoding the greatest active-zone deficit in Multizone mode."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_icon = "mdi:home-thermometer"

    def __init__(self, controller: HeatingController) -> None:
        super().__init__(controller, "reference_temperature")

    def _refresh(self) -> None:
        value, rooms = self.controller.reference()
        self._attr_native_value = value
        self._attr_extra_state_attributes = {"rooms": ", ".join(rooms)}


class TemperatureSensor(_TemperatureBase):
    """House temperature statistic."""

    def __init__(
        self,
        controller: HeatingController,
        key: str,
        icon: str,
        compute: Callable[[], float | None],
        is_delta: bool = False,
    ) -> None:
        super().__init__(controller, key)
        self._attr_icon = icon
        self._compute = compute
        if not is_delta:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE

    def _refresh(self) -> None:
        self._attr_native_value = self._compute()


class RoomTargetTemperatureSensor(AquecimentoEntity, SensorEntity):
    """Record each room climate's target temperature for history and statistics."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:thermometer-chevron-up"

    def __init__(self, controller: HeatingController, room: Room) -> None:
        super().__init__(controller, "target_temperature", room)
        self._room = room

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self._room.climate], self._handle_climate_change
            )
        )
        self._refresh()
        self.async_write_ha_state()

    @callback
    def _handle_climate_change(self, _event: Any) -> None:
        self._refresh()
        self.async_write_ha_state()

    def _refresh(self) -> None:
        state = self.hass.states.get(self._room.climate)
        try:
            self._attr_native_value = float(state.attributes["temperature"]) if state else None
        except (KeyError, TypeError, ValueError):
            self._attr_native_value = None


class RoomHumiditySensor(AquecimentoEntity, SensorEntity):
    """Record each room's humidity for history and statistics."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:water-percent"

    def __init__(self, controller: HeatingController, room: Room) -> None:
        super().__init__(controller, "room_humidity", room)
        self._room = room

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        source_entities = (
            [self._room.humidity_sensor]
            if self._room.humidity_sensor
            else [self._room.sensor, self._room.climate]
        )
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, source_entities, self._handle_source_change
            )
        )
        self._refresh()
        self.async_write_ha_state()

    @callback
    def _handle_source_change(self, _event: Any) -> None:
        self._refresh()
        self.async_write_ha_state()

    def _refresh(self) -> None:
        if self._room.humidity_sensor:
            state = self.hass.states.get(self._room.humidity_sensor)
            value = state.state if state else None
        else:
            value = None
            for entity, attributes in (
                (self._room.sensor, ("humidity", "relative_humidity")),
                (self._room.climate, ("current_humidity", "humidity", "relative_humidity")),
            ):
                state = self.hass.states.get(entity)
                if not state:
                    continue
                for attribute in attributes:
                    value = state.attributes.get(attribute)
                    if value is not None:
                        break
                if value is not None:
                    break
        try:
            self._attr_native_value = float(value) if value is not None else None
        except (TypeError, ValueError):
            self._attr_native_value = None


class _StatsBase(AquecimentoEntity, RestoreSensor):
    _attr_state_class = SensorStateClass.MEASUREMENT

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        last_data = await self.async_get_last_sensor_data()
        if (
            last_state is not None
            and last_data is not None
            and last_data.native_value is not None
            and dt_util.as_local(last_state.last_updated).date() == dt_util.now().date()
        ):
            self._restore(last_data.native_value)
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.controller.signal_stats, self._handle_update)
        )
        self._handle_update()

    def _restore(self, value: Any) -> None:
        """Restore today's value after a restart."""

    @callback
    def _handle_update(self) -> None:
        self._attr_native_value = self._value()
        self.async_write_ha_state()

    def _value(self) -> float | int:
        raise NotImplementedError


class BoilerOnTimeSensor(_StatsBase):
    # Resets at midnight: as a total the recorder reports each day's own hours ("change").
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:clock-outline"

    def __init__(self, controller: HeatingController) -> None:
        super().__init__(controller, "boiler_on_time")

    def _restore(self, value: Any) -> None:
        try:
            self.controller.stats.on_seconds = float(value) * 3600
        except (TypeError, ValueError):
            pass

    def _value(self) -> float:
        return self.controller.stats.on_hours


class BoilerCyclesSensor(_StatsBase):
    _attr_icon = "mdi:sync"

    def __init__(self, controller: HeatingController) -> None:
        super().__init__(controller, "boiler_cycles")

    def _restore(self, value: Any) -> None:
        try:
            self.controller.stats.cycles = int(float(value))
        except (TypeError, ValueError):
            pass

    def _value(self) -> int:
        return self.controller.stats.cycles


class BoilerAverageCycleSensor(_StatsBase):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:timer-outline"

    def __init__(self, controller: HeatingController) -> None:
        super().__init__(controller, "boiler_average_cycle")

    def _value(self) -> float:
        return self.controller.stats.average_cycle_minutes


class LastCommandSensor(AquecimentoEntity, SensorEntity):
    """When the last command was sent to a room's thermostat, and whether it was confirmed."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:send-clock"

    def __init__(self, controller: HeatingController, room: Room) -> None:
        super().__init__(controller, "last_command", room)
        self._room = room
        self._runtime = controller.runtime[room.id]

    @property
    def native_value(self) -> Any:
        return self._runtime.last_command_at

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        rt = self._runtime
        confirmed = rt.last_confirmed_at
        plan_target, plan_reason = self.controller.room_plan(self._room)
        return {
            **(rt.last_command or {}),
            "confirmed_at": confirmed,
            "pending": rt.desired is not None,
            "command_status": rt.command_status,
            "command_failures": rt.command_failures,
            "plan_target": plan_target,
            "plan_reason": plan_reason,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.controller.signal_diagnostics, self.async_write_ha_state
            )
        )
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._write_periodic_state, timedelta(minutes=1)
            )
        )

    @callback
    def _write_periodic_state(self, _now: Any) -> None:
        self.async_write_ha_state()


class BoostEndSensor(AquecimentoEntity, SensorEntity):
    """When the running boost ends (unknown when no boost)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-sand"

    def __init__(self, controller: HeatingController) -> None:
        super().__init__(controller, "boost_end")

    @property
    def native_value(self) -> Any:
        return self.controller.boost_until

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.controller.signal_boost, self.async_write_ha_state
            )
        )


class ThermoSyncCalibrationSensor(AquecimentoEntity, SensorEntity):
    """Phase, countdown and history of the ThermoSync step-response test."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["idle", "heating", "cooling"]
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(
        self, controller: HeatingController, calibration: CalibrationManager
    ) -> None:
        super().__init__(controller, "thermosync_calibration")
        self._calibration = calibration

    @property
    def native_value(self) -> str:
        return self._calibration.state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._calibration.attributes()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._calibration.signal, self.async_write_ha_state
            )
        )
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._write_periodic_state, timedelta(minutes=5)
            )
        )

    @callback
    def _write_periodic_state(self, _now: Any) -> None:
        self.async_write_ha_state()


class ThermoSyncNextStartSensor(
    CoordinatorEntity, AquecimentoEntity, SensorEntity
):
    """Latest recommended start for the next configured comfort period."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-check-outline"

    def __init__(
        self, controller: HeatingController, coordinator: ThermoSyncCoordinator
    ) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        AquecimentoEntity.__init__(self, controller, "thermosync_next_start")
        self._coordinator = coordinator

    @property
    def native_value(self) -> Any:
        recommendation = (self._coordinator.data or {}).get("next")
        return recommendation.get("start_at") if recommendation else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._coordinator.data or {}
        recommendation = data.get("next")
        if recommendation is None:
            results = data.get("rooms", {})
            schedule_diagnostics = data.get("schedule_diagnostics", {})
            return {
                "status": data.get("status", "not_configured"),
                "reason": data.get("reason"),
                "rooms_with_model": sum(
                    result.get("model") is not None for result in results.values()
                ),
                "selected_rooms": len(results),
                "sample_counts": {
                    result["name"]: result.get("sample_count", 0)
                    for result in results.values()
                },
                **schedule_diagnostics,
                "schedule_error": schedule_diagnostics.get("schedule_error"),
                "schedule_period_count": len(data.get("periods", [])),
                "forecast_point_count": len(data.get("forecast", [])),
                "coordinator_updated_at": data.get("updated_at"),
                "analysis": data.get("analysis", {}),
            }
        results = data.get("rooms", {})
        models = [result["model"] for result in results.values() if result.get("model")]
        confidence = min((model.confidence for model in models), default=0.0)
        return {
            "status": data.get("status"),
            "reason": data.get("reason"),
            "decision": recommendation.get("decision", "heat"),
            "comfort_at": recommendation["comfort_at"],
            "room": recommendation["room_name"],
            "target_c": recommendation["target_c"],
            "start_at": recommendation.get("start_at"),
            "lead_minutes": (
                round(
                    (recommendation["comfort_at"] - recommendation["start_at"])
                    .total_seconds()
                    / 60
                )
                if recommendation.get("start_at") is not None
                else None
            ),
            "confidence": round(confidence, 2),
            "weather_entity": data.get("weather_entity"),
            "projection": recommendation.get("projection", []),
            "calculation_target_c": recommendation.get("calculation_target_c"),
            "predicted_at_comfort_c": recommendation.get(
                "predicted_at_comfort_c"
            ),
            "projected_without_heating_c": recommendation.get(
                "projected_without_heating_c"
            ),
            "analysis": data.get("analysis", {}),
            "sample_counts": {
                result["name"]: result.get("sample_count", 0)
                for result in results.values()
            },
        }
