"""Pure thermal-response estimation and heating-start prediction."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import exp, isfinite, prod, sqrt
from statistics import median

_FIT_INTERVAL = timedelta(minutes=5)
_MIN_FIT_CONFIDENCE = 0.05


def parse_forecast_datetime(value: object) -> datetime | None:
    """Accept native datetimes and ISO strings from weather providers."""
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def parse_schedule_time(value: object) -> time | None:
    """Accept native time objects and ISO strings from Schedule helpers."""
    if isinstance(value, time):
        return value
    if not isinstance(value, str):
        return None
    try:
        return time.fromisoformat(value)
    except ValueError:
        return None


def heating_needed(projected_c: float | None, target_c: float | None) -> bool | None:
    """Return whether projected temperature falls below the comfort target."""
    if projected_c is None or target_c is None:
        return None
    if not isfinite(projected_c) or not isfinite(target_c):
        return None
    return projected_c < target_c


def schedule_response_diagnostics(
    response: object, schedule_entity: str | None
) -> dict[str, object]:
    """Return non-sensitive shape details for a Schedule response."""
    response_keys = sorted(str(key) for key in response) if isinstance(response, dict) else []
    week = response.get(schedule_entity, {}) if isinstance(response, dict) and schedule_entity else {}
    week_keys = sorted(str(key) for key in week) if isinstance(week, dict) else []
    return {
        "schedule_entity": schedule_entity,
        "schedule_response_type": type(response).__name__,
        "schedule_response_keys": response_keys,
        "schedule_week_keys": week_keys,
    }


@dataclass(frozen=True)
class ThermalSample:
    """A synchronized room, outdoor and heating-state observation."""

    at: datetime
    indoor_c: float
    outdoor_c: float
    heating_on: bool


@dataclass(frozen=True)
class ThermalModel:
    """First-order room model with an empirical confidence estimate."""

    heat_gain_c_per_hour: float
    heat_loss_per_hour: float
    rmse_c_per_hour: float
    sample_count: int
    heating_sample_count: int
    cooling_sample_count: int
    confidence: float
    calibration_count: int = 0


def fit_thermal_model(
    samples: Sequence[ThermalSample],
    *,
    minimum_pairs: int = 12,
    minimum_state_pairs: int = 3,
    maximum_gap: timedelta = timedelta(hours=1, minutes=30),
) -> ThermalModel | None:
    """Fit dT/dt = heat_gain * heating + heat_loss * (Tout - Tin)."""
    ordered = _resample_samples(samples)
    if ordered is None:
        return None

    rows: list[tuple[float, float, float]] = []
    heating_count = 0
    cooling_count = 0
    for before, after in zip(ordered, ordered[1:]):
        try:
            elapsed = (after.at - before.at).total_seconds()
        except TypeError:
            return None
        if elapsed <= 0 or elapsed > maximum_gap.total_seconds():
            continue
        if before.heating_on != after.heating_on:
            continue
        values = (before.indoor_c, after.indoor_c, before.outdoor_c, after.outdoor_c)
        if not all(isfinite(value) for value in values):
            continue

        elapsed_hours = elapsed / 3600
        outdoor_minus_indoor = (
            (before.outdoor_c + after.outdoor_c)
            - (before.indoor_c + after.indoor_c)
        ) / 2
        temperature_rate = (after.indoor_c - before.indoor_c) / elapsed_hours
        heating = 1.0 if before.heating_on else 0.0
        rows.append((outdoor_minus_indoor, heating, temperature_rate))
        if before.heating_on:
            heating_count += 1
        else:
            cooling_count += 1

    if (
        len(rows) < minimum_pairs
        or heating_count < minimum_state_pairs
        or cooling_count < minimum_state_pairs
    ):
        return None

    xx = sum(outdoor_delta * outdoor_delta for outdoor_delta, _, _ in rows)
    xu = sum(outdoor_delta * heating for outdoor_delta, heating, _ in rows)
    uu = sum(heating * heating for _, heating, _ in rows)
    xy = sum(outdoor_delta * rate for outdoor_delta, _, rate in rows)
    uy = sum(heating * rate for _, heating, rate in rows)
    determinant = xx * uu - xu * xu
    scale = xx * uu
    if scale <= 0 or determinant <= scale * 1e-6:
        return None

    heat_loss = (xy * uu - xu * uy) / determinant
    heat_gain = (xx * uy - xu * xy) / determinant
    if not isfinite(heat_loss) or not isfinite(heat_gain) or heat_loss <= 0 or heat_gain <= 0:
        return None

    squared_error = sum(
        (
            rate
            - heat_gain * heating
            - heat_loss * outdoor_delta
        )
        ** 2
        for outdoor_delta, heating, rate in rows
    )
    rmse = sqrt(squared_error / len(rows))
    conditioning = min(1.0, determinant / scale)
    coverage = min(1.0, heating_count / 8, cooling_count / 8)
    confidence = coverage * sqrt(conditioning) * exp(-rmse / 0.5)
    if confidence < _MIN_FIT_CONFIDENCE:
        return None

    return ThermalModel(
        heat_gain_c_per_hour=heat_gain,
        heat_loss_per_hour=heat_loss,
        rmse_c_per_hour=rmse,
        sample_count=len(rows),
        heating_sample_count=heating_count,
        cooling_sample_count=cooling_count,
        confidence=max(0.0, min(1.0, confidence)),
    )


def _resample_samples(
    samples: Sequence[ThermalSample],
) -> list[ThermalSample] | None:
    try:
        ordered = sorted(samples, key=lambda sample: sample.at)
    except TypeError:
        return None
    if not ordered:
        return []

    origin = ordered[0].at
    buckets: dict[int, list[ThermalSample]] = {}
    for sample in ordered:
        try:
            elapsed = (sample.at - origin).total_seconds()
        except TypeError:
            return None
        bucket_index = int(elapsed // _FIT_INTERVAL.total_seconds())
        buckets.setdefault(bucket_index, []).append(sample)

    resampled: list[ThermalSample] = []
    for bucket in buckets.values():
        if len({sample.heating_on for sample in bucket}) != 1:
            continue
        valid = [
            sample
            for sample in bucket
            if isfinite(sample.indoor_c) and isfinite(sample.outdoor_c)
        ]
        if not valid:
            continue
        middle = valid[len(valid) // 2]
        resampled.append(
            ThermalSample(
                at=middle.at,
                indoor_c=median(sample.indoor_c for sample in valid),
                outdoor_c=median(sample.outdoor_c for sample in valid),
                heating_on=middle.heating_on,
            )
        )
    return resampled


def predict_temperature(
    model: ThermalModel,
    *,
    indoor_c: float,
    at: datetime,
    heat_start: datetime,
    until: datetime,
    outdoor_forecast: Sequence[tuple[datetime, float]],
    step_minutes: int = 5,
) -> float | None:
    """Project room temperature to ``until`` using hourly outdoor forecast points."""
    if (
        not isfinite(indoor_c)
        or not isfinite(model.heat_gain_c_per_hour)
        or not isfinite(model.heat_loss_per_hour)
        or model.heat_gain_c_per_hour <= 0
        or model.heat_loss_per_hour <= 0
        or step_minutes <= 0
        or until <= at
    ):
        return None

    points = _validated_forecast(outdoor_forecast)
    if points is None:
        return None

    boundaries = {at, until}
    if at < heat_start < until:
        boundaries.add(heat_start)
    step = timedelta(minutes=step_minutes)
    cursor = at + step
    while cursor < until:
        boundaries.add(cursor)
        cursor += step

    temperature = indoor_c
    ordered_boundaries = sorted(boundaries)
    for start, end in zip(ordered_boundaries, ordered_boundaries[1:]):
        midpoint = start + (end - start) / 2
        outdoor_c = _outdoor_at(midpoint, points)
        if outdoor_c is None:
            return None
        heating = start >= heat_start
        equilibrium = outdoor_c
        if heating:
            equilibrium += model.heat_gain_c_per_hour / model.heat_loss_per_hour
        elapsed_hours = (end - start).total_seconds() / 3600
        temperature = equilibrium + (temperature - equilibrium) * exp(
            -model.heat_loss_per_hour * elapsed_hours
        )

    return temperature if isfinite(temperature) else None


def latest_start_time(
    model: ThermalModel,
    *,
    indoor_c: float,
    target_c: float,
    now: datetime,
    comfort_at: datetime,
    outdoor_forecast: Sequence[tuple[datetime, float]],
    step_minutes: int = 5,
) -> datetime | None:
    """Find the latest step-aligned heating start that reaches target by comfort_at."""
    if not isfinite(target_c) or comfort_at <= now or step_minutes <= 0:
        return None

    def reaches_target(heat_start: datetime) -> bool:
        projected = predict_temperature(
            model,
            indoor_c=indoor_c,
            at=now,
            heat_start=heat_start,
            until=comfort_at,
            outdoor_forecast=outdoor_forecast,
            step_minutes=step_minutes,
        )
        return projected is not None and projected >= target_c

    if not reaches_target(now):
        return None
    if reaches_target(comfort_at):
        return comfort_at

    step_seconds = step_minutes * 60
    maximum_step = int((comfort_at - now).total_seconds() // step_seconds)
    lower = 0
    upper = maximum_step
    best = now
    while lower <= upper:
        middle = (lower + upper) // 2
        candidate = now + timedelta(seconds=middle * step_seconds)
        if reaches_target(candidate):
            best = candidate
            lower = middle + 1
        else:
            upper = middle - 1
    return best


@dataclass(frozen=True)
class CalibrationLimits:
    """Adaptive thresholds of the step-response test."""

    transient: timedelta = timedelta(minutes=15)
    heating_min: timedelta = timedelta(minutes=45)
    heating_max: timedelta = timedelta(hours=3)
    heating_rise_c: float = 1.0
    cooling_min: timedelta = timedelta(hours=1)
    cooling_max: timedelta = timedelta(hours=4)
    cooling_drop_c: float = 0.5
    cap_above_target_c: float = 2.0
    absolute_cap_c: float = 26.0


DEFAULT_CALIBRATION_LIMITS = CalibrationLimits()


def calibration_temperature_cap(
    target_c: float, start_c: float, limits: CalibrationLimits = DEFAULT_CALIBRATION_LIMITS
) -> float:
    """Highest room temperature allowed during the heating step."""
    reachable = max(target_c + limits.cap_above_target_c, start_c + limits.heating_rise_c + 0.5)
    return min(reachable, limits.absolute_cap_c)


def heating_phase_done(
    elapsed: timedelta,
    rises_c: Sequence[float],
    capped: bool,
    limits: CalibrationLimits = DEFAULT_CALIBRATION_LIMITS,
) -> bool:
    """End the heating step once every room rose enough, one hit its cap, or time ran out."""
    if capped or elapsed >= limits.heating_max:
        return True
    return (
        elapsed >= limits.heating_min
        and bool(rises_c)
        and min(rises_c) >= limits.heating_rise_c
    )


def cooling_phase_done(
    elapsed: timedelta,
    drops_c: Sequence[float],
    limits: CalibrationLimits = DEFAULT_CALIBRATION_LIMITS,
) -> bool:
    """End the free-cooling step once every room dropped enough or time ran out."""
    if elapsed >= limits.cooling_max:
        return True
    return (
        elapsed >= limits.cooling_min
        and bool(drops_c)
        and min(drops_c) >= limits.cooling_drop_c
    )


def estimate_calibration_steps(
    rooms: Sequence[tuple[ThermalModel | None, float, float]],
    limits: CalibrationLimits = DEFAULT_CALIBRATION_LIMITS,
) -> tuple[timedelta, timedelta]:
    """Estimate (heating, cooling) from (model, indoor, outdoor) per room; unknown rooms take the maximum."""
    longest = (limits.heating_max, limits.cooling_max)
    if not rooms:
        return longest
    heating = limits.heating_min
    cooling = limits.cooling_min
    for model, indoor_c, outdoor_c in rooms:
        if model is None:
            return longest
        heat_rate = model.heat_gain_c_per_hour + model.heat_loss_per_hour * (
            outdoor_c - indoor_c
        )
        cool_rate = model.heat_loss_per_hour * (
            indoor_c + limits.heating_rise_c - outdoor_c
        )
        if heat_rate <= 0 or cool_rate <= 0:
            return longest
        heating = max(
            heating, limits.transient + timedelta(hours=limits.heating_rise_c / heat_rate)
        )
        cooling = max(
            cooling, limits.transient + timedelta(hours=limits.cooling_drop_c / cool_rate)
        )
    return min(heating, limits.heating_max), min(cooling, limits.cooling_max)


def estimate_calibration_duration(
    rooms: Sequence[tuple[ThermalModel | None, float, float]],
    limits: CalibrationLimits = DEFAULT_CALIBRATION_LIMITS,
) -> timedelta:
    """Total estimated duration of the step-response test."""
    heating, cooling = estimate_calibration_steps(rooms, limits)
    return heating + cooling


def step_response_samples(
    samples: Sequence[ThermalSample],
    heating_started: datetime,
    cooling_started: datetime,
    limits: CalibrationLimits = DEFAULT_CALIBRATION_LIMITS,
) -> list[ThermalSample]:
    """Drop the transport-delay transient at the start of each step."""
    return [
        sample
        for sample in samples
        if sample.at
        >= (heating_started if sample.heating_on else cooling_started) + limits.transient
    ]


def combine_models(
    history: ThermalModel | None,
    calibrations: Sequence[tuple[ThermalModel, float]],
    *,
    half_life_days: float = 60.0,
) -> ThermalModel | None:
    """Blend the history fit with calibrations given as (model, age in days).

    Parameters are averaged with weights equal to each source's confidence, halved
    for every ``half_life_days`` of calibration age. Confidence combines as
    1 - Π(1 - wᵢ), so agreeing independent sources raise it.
    """
    sources: list[tuple[ThermalModel, float]] = []
    if history is not None and history.confidence > 0:
        sources.append((history, history.confidence))
    for model, age_days in calibrations:
        weight = model.confidence * 0.5 ** (max(age_days, 0.0) / half_life_days)
        if weight > 0:
            sources.append((model, weight))
    used = len(sources) - (1 if history is not None and history.confidence > 0 else 0)
    if used == 0:
        return history
    total = sum(weight for _, weight in sources)

    def weighted(attribute: str) -> float:
        return sum(getattr(model, attribute) * weight for model, weight in sources) / total

    return ThermalModel(
        heat_gain_c_per_hour=weighted("heat_gain_c_per_hour"),
        heat_loss_per_hour=weighted("heat_loss_per_hour"),
        rmse_c_per_hour=weighted("rmse_c_per_hour"),
        sample_count=sum(model.sample_count for model, _ in sources),
        heating_sample_count=sum(model.heating_sample_count for model, _ in sources),
        cooling_sample_count=sum(model.cooling_sample_count for model, _ in sources),
        confidence=min(1.0, 1 - prod(1 - min(weight, 0.95) for _, weight in sources)),
        calibration_count=used,
    )


def _validated_forecast(
    forecast: Sequence[tuple[datetime, float]],
) -> list[tuple[datetime, float]] | None:
    try:
        points = sorted(forecast, key=lambda point: point[0])
    except (TypeError, IndexError):
        return None
    if len(points) < 2:
        return None
    previous: datetime | None = None
    for at, temperature in points:
        if not isfinite(temperature) or (previous is not None and at <= previous):
            return None
        previous = at
    return points


def _outdoor_at(
    at: datetime, forecast: Sequence[tuple[datetime, float]]
) -> float | None:
    if at < forecast[0][0] or at > forecast[-1][0]:
        return None
    for (before_at, before_c), (after_at, after_c) in zip(forecast, forecast[1:]):
        if before_at <= at <= after_at:
            interval = (after_at - before_at).total_seconds()
            if interval <= 0:
                return None
            fraction = (at - before_at).total_seconds() / interval
            return before_c + (after_c - before_c) * fraction
    return None