"""Pure thermal-response estimation and heating-start prediction."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import exp, isfinite, sqrt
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