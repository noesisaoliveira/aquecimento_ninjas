from __future__ import annotations

import math
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

model_path = (
    Path(__file__).parents[1]
    / "custom_components"
    / "aquecimento_ninjas"
    / "thermosync_model.py"
)
model_spec = importlib.util.spec_from_file_location("thermosync_model", model_path)
if model_spec is None or model_spec.loader is None:
    raise RuntimeError("Could not load the ThermoSync model module")
model_module = importlib.util.module_from_spec(model_spec)
sys.modules[model_spec.name] = model_module
model_spec.loader.exec_module(model_module)

ThermalModel = model_module.ThermalModel
ThermalSample = model_module.ThermalSample
fit_thermal_model = model_module.fit_thermal_model
heating_needed = model_module.heating_needed
latest_start_time = model_module.latest_start_time
predict_temperature = model_module.predict_temperature
parse_forecast_datetime = model_module.parse_forecast_datetime
parse_schedule_time = model_module.parse_schedule_time
schedule_response_diagnostics = model_module.schedule_response_diagnostics


class ThermalModelTests(unittest.TestCase):
    def test_forecast_datetime_accepts_native_datetime(self) -> None:
        timestamp = datetime(2026, 12, 4, 22, tzinfo=timezone.utc)

        self.assertIs(parse_forecast_datetime(timestamp), timestamp)

    def test_forecast_datetime_accepts_iso_string(self) -> None:
        timestamp = "2026-12-04T22:00:00Z"

        self.assertEqual(
            parse_forecast_datetime(timestamp),
            datetime(2026, 12, 4, 22, tzinfo=timezone.utc),
        )

    def test_forecast_datetime_rejects_invalid_values(self) -> None:
        self.assertIsNone(parse_forecast_datetime("not-a-datetime"))
        self.assertIsNone(parse_forecast_datetime(None))

    def test_schedule_time_accepts_native_time(self) -> None:
        schedule_time = datetime.min.time().replace(hour=18, minute=30)

        self.assertIs(parse_schedule_time(schedule_time), schedule_time)

    def test_schedule_time_accepts_iso_string(self) -> None:
        expected = datetime.min.time().replace(hour=18, minute=30)
        self.assertEqual(parse_schedule_time("18:30:00"), expected)

    def test_schedule_time_rejects_invalid_values(self) -> None:
        self.assertIsNone(parse_schedule_time("not-a-time"))
        self.assertIsNone(parse_schedule_time(None))

    def test_heating_needed_compares_projection_with_comfort_target(self) -> None:
        self.assertTrue(heating_needed(20.9, 21.0))
        self.assertFalse(heating_needed(21.0, 21.0))
        self.assertFalse(heating_needed(21.2, 21.0))
        self.assertIsNone(heating_needed(None, 21.0))

    def test_schedule_response_diagnostics_reports_shape_only(self) -> None:
        response = {
            "schedule.teste": {
                "friday": [{"from": "18:30:00", "to": "23:30:00"}],
                "saturday": [{"from": "06:00:00", "to": "07:30:00"}],
            }
        }

        self.assertEqual(
            schedule_response_diagnostics(response, "schedule.teste"),
            {
                "schedule_entity": "schedule.teste",
                "schedule_response_type": "dict",
                "schedule_response_keys": ["schedule.teste"],
                "schedule_week_keys": ["friday", "saturday"],
            },
        )

    def test_fit_recovers_heating_and_heat_loss_rates(self) -> None:
        samples = _synthetic_samples()

        model = fit_thermal_model(samples)

        self.assertIsNotNone(model)
        assert model is not None
        self.assertAlmostEqual(model.heat_gain_c_per_hour, 2.0, delta=0.15)
        self.assertAlmostEqual(model.heat_loss_per_hour, 0.08, delta=0.015)
        self.assertGreater(model.confidence, 0.5)
        self.assertEqual(model.heating_sample_count, 72)
        self.assertEqual(model.cooling_sample_count, 72)

    def test_fit_requires_heating_and_cooling_observations(self) -> None:
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        samples = [
            ThermalSample(
                at=start + timedelta(minutes=15 * index),
                indoor_c=18 + index * 0.1,
                outdoor_c=5,
                heating_on=True,
            )
            for index in range(20)
        ]

        self.assertIsNone(fit_thermal_model(samples))

    def test_fit_handles_high_frequency_quantized_sensor_history(self) -> None:
        samples = _quantized_high_frequency_samples()

        model = fit_thermal_model(samples)

        self.assertIsNotNone(model)
        assert model is not None
        self.assertGreater(model.confidence, 0.05)
        self.assertAlmostEqual(model.heat_gain_c_per_hour, 2.0, delta=0.3)
        self.assertAlmostEqual(model.heat_loss_per_hour, 0.08, delta=0.02)
        self.assertLess(model.rmse_c_per_hour, 0.6)

    def test_fit_rejects_high_error_model(self) -> None:
        self.assertIsNone(fit_thermal_model(_high_error_samples()))

    def test_prediction_interpolates_outdoor_forecast(self) -> None:
        model = _model()
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        forecast = [
            (start, 4.0),
            (start + timedelta(hours=1), 8.0),
        ]

        projected = predict_temperature(
            model,
            indoor_c=18,
            at=start,
            heat_start=start,
            until=start + timedelta(hours=1),
            outdoor_forecast=forecast,
        )

        self.assertIsNotNone(projected)
        assert projected is not None
        self.assertGreater(projected, 18)
        self.assertLess(projected, 20)

    def test_latest_start_reaches_target_but_later_start_does_not(self) -> None:
        model = _model()
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        comfort_at = start + timedelta(hours=8)
        forecast = [
            (start, 5.0),
            (comfort_at, 5.0),
        ]

        recommendation = latest_start_time(
            model,
            indoor_c=16,
            target_c=19,
            now=start,
            comfort_at=comfort_at,
            outdoor_forecast=forecast,
        )

        self.assertIsNotNone(recommendation)
        assert recommendation is not None
        reached = predict_temperature(
            model,
            indoor_c=16,
            at=start,
            heat_start=recommendation,
            until=comfort_at,
            outdoor_forecast=forecast,
        )
        missed = predict_temperature(
            model,
            indoor_c=16,
            at=start,
            heat_start=recommendation + timedelta(minutes=5),
            until=comfort_at,
            outdoor_forecast=forecast,
        )

        self.assertIsNotNone(reached)
        self.assertIsNotNone(missed)
        assert reached is not None and missed is not None
        self.assertGreaterEqual(reached, 19)
        self.assertLess(missed, 19)

    def test_prediction_returns_none_when_forecast_does_not_cover_interval(self) -> None:
        model = _model()
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)

        projected = predict_temperature(
            model,
            indoor_c=18,
            at=start,
            heat_start=start,
            until=start + timedelta(hours=2),
            outdoor_forecast=[
                (start, 5.0),
                (start + timedelta(hours=1), 5.0),
            ],
        )

        self.assertIsNone(projected)


def _model() -> ThermalModel:
    return ThermalModel(
        heat_gain_c_per_hour=2.0,
        heat_loss_per_hour=0.1,
        rmse_c_per_hour=0.05,
        sample_count=100,
        heating_sample_count=50,
        cooling_sample_count=50,
        confidence=0.8,
    )


def _synthetic_samples() -> list[ThermalSample]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    step = timedelta(minutes=15)
    indoor = 18.0
    samples: list[ThermalSample] = []
    for index in range(193):
        at = start + index * step
        outdoor = 4.0 + 0.03 * index + math.sin(index / 9)
        heating_on = (index // 4) % 2 == 0
        samples.append(ThermalSample(at, indoor, outdoor, heating_on))
        if index < 192:
            elapsed_hours = step.total_seconds() / 3600
            previous_outdoor = 4.0 + 0.03 * index + math.sin(index / 9)
            next_outdoor = 4.0 + 0.03 * (index + 1) + math.sin((index + 1) / 9)
            average_outdoor = (previous_outdoor + next_outdoor) / 2
            equilibrium = average_outdoor + (2.0 / 0.08 if heating_on else 0.0)
            indoor = equilibrium + (indoor - equilibrium) * math.exp(
                -0.08 * elapsed_hours
            )
    return samples


def _quantized_high_frequency_samples() -> list[ThermalSample]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    step = timedelta(seconds=10)
    elapsed_seconds = int(timedelta(hours=24).total_seconds())
    indoor = 18.0
    samples: list[ThermalSample] = []
    for index in range(elapsed_seconds // 10 + 1):
        at = start + index * step
        heating_on = (index // 720) % 2 == 0
        samples.append(
            ThermalSample(
                at,
                round(indoor, 1),
                5.0,
                heating_on,
            )
        )
        equilibrium = 5.0 + (2.0 / 0.08 if heating_on else 0.0)
        indoor = equilibrium + (indoor - equilibrium) * math.exp(
            -0.08 * step.total_seconds() / 3600
        )
    return samples


def _high_error_samples() -> list[ThermalSample]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    step = timedelta(minutes=5)
    indoor = 18.0
    samples: list[ThermalSample] = []
    for index in range(24 * 12 + 1):
        at = start + index * step
        heating_on = (index // 24) % 2 == 0
        outdoor = 5.0 + 2.0 * math.sin(index * math.pi / 144)
        noise = 0.25 if index % 2 == 0 else -0.25
        samples.append(
            ThermalSample(at, round(indoor + noise, 1), outdoor, heating_on)
        )
        next_outdoor = 5.0 + 2.0 * math.sin((index + 1) * math.pi / 144)
        equilibrium = (outdoor + next_outdoor) / 2
        if heating_on:
            equilibrium += 2.0 / 0.08
        indoor = equilibrium + (indoor - equilibrium) * math.exp(
            -0.08 * step.total_seconds() / 3600
        )
    return samples


if __name__ == "__main__":
    unittest.main()