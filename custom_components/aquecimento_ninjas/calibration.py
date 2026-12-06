"""ThermoSync step-response test: a controlled heating step followed by free cooling."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_THERMOSYNC_OUTDOOR_SENSOR,
    CONF_THERMOSYNC_ROOMS,
    CONF_THERMOSYNC_WEATHER,
    DOMAIN,
)
from .controller import HeatingController, Room
from .thermosync import _temperature_celsius, _weather_temperature
from .thermosync_model import (
    DEFAULT_CALIBRATION_LIMITS,
    ThermalModel,
    ThermalSample,
    calibration_temperature_cap,
    cooling_phase_done,
    estimate_calibration_steps,
    fit_thermal_model,
    heating_phase_done,
    step_response_samples,
)

_LOGGER = logging.getLogger(__name__)
_MAX_RUNS = 50
# Better Thermostat setpoint that keeps every valve fully open during the heating step.
_HEAT_SETPOINT_C = 28.0
_PHASE_HEATING = "heating"
_PHASE_COOLING = "cooling"


class CalibrationManager:
    """Run, persist and expose ThermoSync step-response tests."""

    def __init__(self, hass: HomeAssistant, controller: HeatingController) -> None:
        self.hass = hass
        self.controller = controller
        self.limits = DEFAULT_CALIBRATION_LIMITS
        self._store = Store(
            hass, 1, f"{DOMAIN}_{controller.entry.entry_id}_thermosync_calibrations"
        )
        self.runs: list[dict[str, Any]] = []
        self.active: dict[str, Any] | None = None
        self._samples: dict[str, list[ThermalSample]] = {}
        self._tick_unsub: CALLBACK_TYPE | None = None
        self._busy = False

    @property
    def signal(self) -> str:
        return f"{DOMAIN}_calibration_{self.controller.entry.entry_id}"

    @property
    def rooms(self) -> list[Room]:
        selected = set(self.controller.config.get(CONF_THERMOSYNC_ROOMS, []))
        return [room for room in self.controller.rooms if room.id in selected]

    @property
    def successful_runs(self) -> int:
        return sum(run.get("status") == "success" for run in self.runs)

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if not isinstance(stored, dict):
            return
        runs = stored.get("runs")
        self.runs = list(runs)[-_MAX_RUNS:] if isinstance(runs, list) else []
        interrupted = stored.get("active")
        if isinstance(interrupted, dict):

            async def _recover(_hass: HomeAssistant) -> None:
                await self._async_recover(interrupted)

            async_at_started(self.hass, _recover)

    async def _async_recover(self, interrupted: dict[str, Any]) -> None:
        """A restart interrupted a test: give the heating back to the normal rules."""
        _LOGGER.warning("ThermoSync calibration was interrupted by a restart")
        self.runs.append(
            {
                "started_at": interrupted.get("started_at"),
                "finished_at": dt_util.utcnow().isoformat(),
                "status": "aborted",
                "reason": "restart",
                "rooms": {},
            }
        )
        self.runs = self.runs[-_MAX_RUNS:]
        await self.controller.async_calibration_finish(
            bool(interrupted.get("master_was_on", False))
        )
        await self._async_save()
        async_dispatcher_send(self.hass, self.signal)

    async def _async_save(self) -> None:
        active = None
        if self.active is not None:
            active = {
                "started_at": self.active["started_at"].isoformat(),
                "master_was_on": self.active["master_was_on"],
            }
        await self._store.async_save({"runs": self.runs, "active": active})

    def _outdoor(self) -> float | None:
        config = self.controller.config
        if sensor := config.get(CONF_THERMOSYNC_OUTDOOR_SENSOR):
            return _temperature_celsius(self.hass, self.hass.states.get(sensor))
        if weather := config.get(CONF_THERMOSYNC_WEATHER):
            return _weather_temperature(self.hass, self.hass.states.get(weather))
        return None

    def _target(self, room: Room) -> float | None:
        helper = self.controller.comfort.get(room.id)
        value = helper.native_value if helper is not None else None
        return float(value) if value is not None else None

    def _current_models(self) -> dict[str, ThermalModel | None]:
        coordinator = getattr(self.controller, "thermosync_coordinator", None)
        rooms = (coordinator.data or {}).get("rooms", {}) if coordinator else {}
        return {room.id: (rooms.get(room.id) or {}).get("model") for room in self.rooms}

    def estimate(self) -> tuple[timedelta, timedelta]:
        outdoor = self._outdoor()
        models = self._current_models()
        inputs: list[tuple[ThermalModel | None, float, float]] = []
        for room in self.rooms:
            indoor = self.controller.room_temperature(room)
            if indoor is None or outdoor is None:
                return self.limits.heating_max, self.limits.cooling_max
            inputs.append((models.get(room.id), indoor, outdoor))
        return estimate_calibration_steps(inputs, self.limits)

    def calibration_models(self, room_id: str) -> list[tuple[ThermalModel, float]]:
        """Accepted results for a room as (model, age in days)."""
        now = dt_util.utcnow()
        models: list[tuple[ThermalModel, float]] = []
        for run in self.runs:
            result = (run.get("rooms") or {}).get(room_id)
            finished = dt_util.parse_datetime(run.get("finished_at") or "")
            if run.get("status") != "success" or not result or not result.get("accepted"):
                continue
            if finished is None:
                continue
            try:
                model = ThermalModel(
                    heat_gain_c_per_hour=float(result["heat_gain_c_per_hour"]),
                    heat_loss_per_hour=float(result["heat_loss_per_hour"]),
                    rmse_c_per_hour=float(result["rmse_c_per_hour"]),
                    sample_count=int(result["sample_count"]),
                    heating_sample_count=int(result["heating_sample_count"]),
                    cooling_sample_count=int(result["cooling_sample_count"]),
                    confidence=float(result["confidence"]),
                )
            except (KeyError, TypeError, ValueError):
                continue
            age_days = (now - dt_util.as_utc(finished)).total_seconds() / 86400
            models.append((model, age_days))
        return models

    async def async_start(self) -> None:
        if self.active is not None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="calibration_running"
            )
        controller = self.controller
        if controller.emergency_active or controller.boost_active:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="calibration_busy"
            )
        rooms = self.rooms
        if not rooms:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="calibration_no_rooms"
            )
        outdoor = self._outdoor()
        if outdoor is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="calibration_no_outdoor"
            )
        temperatures: dict[str, float] = {}
        for room in rooms:
            value = controller.room_temperature(room)
            if value is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="calibration_no_sensor",
                    translation_placeholders={"room": room.name},
                )
            if controller.runtime[room.id].paused:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="calibration_window",
                    translation_placeholders={"room": room.name},
                )
            temperatures[room.id] = value

        heating_estimate, cooling_estimate = self.estimate()
        now = dt_util.utcnow()
        self.active = {
            "started_at": now,
            "phase": _PHASE_HEATING,
            "phase_started_at": now,
            "heating_started_at": now,
            "cooling_started_at": None,
            "heating_estimate": heating_estimate,
            "cooling_estimate": cooling_estimate,
            "outdoor_start_c": outdoor,
            "master_was_on": controller.master_on,
            "rooms": {
                room.id: {
                    "name": room.name,
                    "start_c": temperatures[room.id],
                    "min_c": temperatures[room.id],
                    "peak_c": temperatures[room.id],
                    "current_c": temperatures[room.id],
                    "cap_c": calibration_temperature_cap(
                        self._target(room) or temperatures[room.id],
                        temperatures[room.id],
                        self.limits,
                    ),
                }
                for room in rooms
            },
        }
        self._samples = {room.id: [] for room in rooms}
        await self._async_save()
        _LOGGER.warning("ThermoSync calibration started for %s rooms", len(rooms))
        controller.calibration_cancel = self.async_cancel
        await controller.async_calibration_heat(_HEAT_SETPOINT_C, {room.id for room in rooms})
        self._record(now)
        self._tick_unsub = async_track_time_interval(
            self.hass, self._async_tick, timedelta(minutes=1)
        )
        async_dispatcher_send(self.hass, self.signal)

    async def async_cancel(self, reason: str = "user") -> None:
        if self.active is None:
            return
        await self._async_end("aborted", reason, {})

    def _record(self, now: datetime) -> None:
        run = self.active
        outdoor = self._outdoor()
        if run is None or outdoor is None:
            return
        heating = run["phase"] == _PHASE_HEATING
        for room in self.rooms:
            value = self.controller.room_temperature(room)
            info = run["rooms"].get(room.id)
            if value is None or info is None:
                continue
            info["current_c"] = value
            self._samples[room.id].append(ThermalSample(now, value, outdoor, heating))

    async def _async_tick(self, now: datetime) -> None:
        run = self.active
        if run is None or self._busy:
            return
        self._busy = True
        try:
            for room in self.rooms:
                runtime = self.controller.runtime[room.id]
                if runtime.paused:
                    detail = f"{room.name} ({runtime.pause_reason})"
                    await self._async_end("aborted", "window", {}, detail)
                    return
                if self.controller.room_temperature(room) is None:
                    await self._async_end("aborted", "sensor", {})
                    return
            self._record(now)
            elapsed = now - run["phase_started_at"]
            rooms = run["rooms"].values()
            if run["phase"] == _PHASE_HEATING:
                for info in rooms:
                    info["min_c"] = min(info["min_c"], info["current_c"])
                rises = [info["current_c"] - info["min_c"] for info in rooms]
                capped = any(info["current_c"] >= info["cap_c"] for info in rooms)
                if heating_phase_done(elapsed, rises, capped, self.limits):
                    run["phase"] = _PHASE_COOLING
                    run["phase_started_at"] = now
                    run["cooling_started_at"] = now
                    for info in rooms:
                        info["peak_c"] = info["current_c"]
                    await self.controller.async_calibration_cool()
            else:
                for info in rooms:
                    info["peak_c"] = max(info["peak_c"], info["current_c"])
                drops = [info["peak_c"] - info["current_c"] for info in rooms]
                if cooling_phase_done(elapsed, drops, self.limits):
                    await self._async_finish()
                    return
            async_dispatcher_send(self.hass, self.signal)
        finally:
            self._busy = False

    async def _async_finish(self) -> None:
        run = self.active
        if run is None:
            return
        results: dict[str, Any] = {}
        for room in self.rooms:
            samples = step_response_samples(
                self._samples.get(room.id, []),
                run["heating_started_at"],
                run["cooling_started_at"],
                self.limits,
            )
            model = fit_thermal_model(samples)
            result: dict[str, Any] = {
                "name": room.name,
                "accepted": model is not None,
                "sample_count": len(samples),
            }
            if model is not None:
                result.update(
                    {
                        "heat_gain_c_per_hour": model.heat_gain_c_per_hour,
                        "heat_loss_per_hour": model.heat_loss_per_hour,
                        "time_constant_h": 1 / model.heat_loss_per_hour,
                        "rmse_c_per_hour": model.rmse_c_per_hour,
                        "confidence": model.confidence,
                        "sample_count": model.sample_count,
                        "heating_sample_count": model.heating_sample_count,
                        "cooling_sample_count": model.cooling_sample_count,
                    }
                )
            results[room.id] = result
        accepted = any(result["accepted"] for result in results.values())
        await self._async_end(
            "success" if accepted else "rejected",
            None if accepted else "insufficient_response",
            results,
        )

    async def _async_end(
        self,
        status: str,
        reason: str | None,
        results: dict[str, Any],
        detail: str | None = None,
    ) -> None:
        run = self.active
        if run is None:
            return
        self.active = None
        if self._tick_unsub is not None:
            self._tick_unsub()
            self._tick_unsub = None
        self.controller.calibration_cancel = None
        now = dt_util.utcnow()
        cooling_started = run.get("cooling_started_at")
        self.runs.append(
            {
                "started_at": run["started_at"].isoformat(),
                "finished_at": now.isoformat(),
                "status": status,
                "reason": reason,
                "detail": detail,
                "outdoor_start_c": run["outdoor_start_c"],
                "heating_minutes": round(
                    ((cooling_started or now) - run["heating_started_at"]).total_seconds() / 60
                ),
                "cooling_minutes": (
                    round((now - cooling_started).total_seconds() / 60)
                    if cooling_started
                    else 0
                ),
                "rooms": results,
            }
        )
        self.runs = self.runs[-_MAX_RUNS:]
        self._samples = {}
        _LOGGER.warning("ThermoSync calibration ended: %s (%s)", status, reason or "-")
        await self.controller.async_calibration_finish(run["master_was_on"])
        await self._async_save()
        async_dispatcher_send(self.hass, self.signal)
        if coordinator := getattr(self.controller, "thermosync_coordinator", None):
            await coordinator.async_request_refresh()

    async def async_stop(self) -> None:
        if self.active is not None:
            await self.async_cancel("unload")

    def state(self) -> str:
        return self.active["phase"] if self.active else "idle"

    def attributes(self) -> dict[str, Any]:
        heating_estimate, cooling_estimate = (
            (self.active["heating_estimate"], self.active["cooling_estimate"])
            if self.active
            else self.estimate()
        )
        attributes: dict[str, Any] = {
            "successful_runs": self.successful_runs,
            "total_runs": len(self.runs),
            "estimated_minutes": round(
                (heating_estimate + cooling_estimate).total_seconds() / 60
            ),
            "maximum_minutes": round(
                (self.limits.heating_max + self.limits.cooling_max).total_seconds() / 60
            ),
            "runs": list(reversed(self.runs[-10:])),
        }
        run = self.active
        if run is None:
            return attributes
        now = dt_util.utcnow()
        if run["phase"] == _PHASE_HEATING:
            heating_end = max(run["heating_started_at"] + heating_estimate, now)
            estimated_end = heating_end + cooling_estimate
            latest_end = (
                run["heating_started_at"] + self.limits.heating_max + self.limits.cooling_max
            )
        else:
            estimated_end = max(run["cooling_started_at"] + cooling_estimate, now)
            latest_end = run["cooling_started_at"] + self.limits.cooling_max
        attributes.update(
            {
                "started_at": run["started_at"],
                "phase_started_at": run["phase_started_at"],
                "estimated_end": min(estimated_end, latest_end),
                "latest_end": latest_end,
                "outdoor_start_c": run["outdoor_start_c"],
                "rooms": [
                    {
                        "name": info["name"],
                        "start_c": info["start_c"],
                        "current_c": info["current_c"],
                        "change_c": round(
                            info["current_c"]
                            - (info["min_c"] if run["phase"] == _PHASE_HEATING else info["peak_c"]),
                            2,
                        ),
                        "cap_c": info["cap_c"],
                    }
                    for info in run["rooms"].values()
                ],
            }
        )
        return attributes
