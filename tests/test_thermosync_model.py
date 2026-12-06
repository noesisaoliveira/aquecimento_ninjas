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
CalibrationLimits = model_module.CalibrationLimits
calibration_temperature_cap = model_module.calibration_temperature_cap
heating_phase_done = model_module.heating_phase_done
cooling_phase_done = model_module.cooling_phase_done
estimate_calibration_duration = model_module.estimate_calibration_duration
step_response_samples = model_module.step_response_samples
combine_models = model_module.combine_models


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


class StepResponseCalibrationTests(unittest.TestCase):
    def test_heating_phase_ends_adaptively(self) -> None:
        limits = CalibrationLimits()
        self.assertFalse(heating_phase_done(timedelta(minutes=30), [1.5, 1.2], False))
        self.assertFalse(heating_phase_done(timedelta(minutes=50), [1.5, 0.6], False))
        self.assertTrue(heating_phase_done(timedelta(minutes=50), [1.5, 1.0], False))
        self.assertTrue(heating_phase_done(timedelta(minutes=5), [0.2], True))
        self.assertTrue(heating_phase_done(limits.heating_max, [0.1], False))

    def test_cooling_phase_ends_adaptively(self) -> None:
        limits = CalibrationLimits()
        self.assertFalse(cooling_phase_done(timedelta(minutes=50), [0.8], ))
        self.assertFalse(cooling_phase_done(timedelta(minutes=70), [0.8, 0.3]))
        self.assertTrue(cooling_phase_done(timedelta(minutes=70), [0.8, 0.5]))
        self.assertTrue(cooling_phase_done(limits.cooling_max, [0.0]))

    def test_temperature_cap_leaves_room_for_the_rise(self) -> None:
        self.assertAlmostEqual(calibration_temperature_cap(21.0, 20.0), 23.0)
        self.assertAlmostEqual(calibration_temperature_cap(21.0, 23.0), 24.5)
        self.assertAlmostEqual(calibration_temperature_cap(21.0, 25.0), 26.0)

    def test_duration_estimate_uses_each_room_model(self) -> None:
        model = ThermalModel(
            heat_gain_c_per_hour=2.0,
            heat_loss_per_hour=0.08,
            rmse_c_per_hour=0.1,
            sample_count=100,
            heating_sample_count=50,
            cooling_sample_count=50,
            confidence=0.6,
        )
        estimate = estimate_calibration_duration([(model, 20.0, 5.0)])
        self.assertEqual(estimate, timedelta(minutes=90) + timedelta(hours=1))
        self.assertEqual(
            estimate_calibration_duration([(model, 20.0, 5.0), (None, 20.0, 5.0)]),
            timedelta(hours=7),
        )

    def test_transient_is_excluded_from_each_step(self) -> None:
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        cooling = start + timedelta(hours=1)
        samples = [
            ThermalSample(start + timedelta(minutes=m), 20.0, 5.0, m < 60)
            for m in range(120)
        ]
        kept = step_response_samples(samples, start, cooling)
        self.assertEqual(kept[0].at, start + timedelta(minutes=15))
        self.assertNotIn(cooling + timedelta(minutes=14), [s.at for s in kept])
        self.assertIn(cooling + timedelta(minutes=15), [s.at for s in kept])
        self.assertEqual(len(kept), 90)

    def test_step_response_test_recovers_room_parameters(self) -> None:
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        cooling = start + timedelta(hours=2)
        samples = _step_response_samples(start, cooling, cooling + timedelta(hours=3))

        model = fit_thermal_model(step_response_samples(samples, start, cooling))

        self.assertIsNotNone(model)
        assert model is not None
        self.assertAlmostEqual(model.heat_gain_c_per_hour, 2.0, delta=0.3)
        self.assertAlmostEqual(model.heat_loss_per_hour, 0.08, delta=0.02)
        self.assertGreater(model.confidence, 0.05)

    def test_combination_weights_sources_by_confidence(self) -> None:
        history = ThermalModel(1.0, 0.1, 0.4, 100, 40, 60, 0.3)
        calibration = ThermalModel(2.0, 0.08, 0.2, 30, 10, 20, 0.6)

        combined = combine_models(history, [(calibration, 0.0)])

        assert combined is not None
        self.assertAlmostEqual(combined.heat_gain_c_per_hour, 1.5 / 0.9)
        self.assertAlmostEqual(combined.heat_loss_per_hour, (0.03 + 0.048) / 0.9)
        self.assertAlmostEqual(combined.confidence, 1 - 0.7 * 0.4)
        self.assertEqual(combined.calibration_count, 1)

    def test_combination_without_calibrations_keeps_history(self) -> None:
        history = ThermalModel(1.0, 0.1, 0.4, 100, 40, 60, 0.3)
        self.assertIs(combine_models(history, []), history)
        self.assertIsNone(combine_models(None, []))

    def test_combination_uses_calibrations_when_history_is_missing(self) -> None:
        calibration = ThermalModel(2.0, 0.08, 0.2, 30, 10, 20, 0.6)
        combined = combine_models(None, [(calibration, 0.0)])
        assert combined is not None
        self.assertAlmostEqual(combined.heat_gain_c_per_hour, 2.0)
        self.assertAlmostEqual(combined.confidence, 0.6)

    def test_older_calibrations_weigh_less(self) -> None:
        history = ThermalModel(1.0, 0.1, 0.4, 100, 40, 60, 0.6)
        calibration = ThermalModel(2.0, 0.1, 0.2, 30, 10, 20, 0.6)
        recent = combine_models(history, [(calibration, 0.0)])
        old = combine_models(history, [(calibration, 60.0)])
        assert recent is not None and old is not None
        self.assertAlmostEqual(recent.heat_gain_c_per_hour, 1.5)
        self.assertAlmostEqual(old.heat_gain_c_per_hour, (0.6 + 0.6) / 0.9)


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


def _step_response_samples(
    start: datetime, cooling: datetime, end: datetime
) -> list[ThermalSample]:
    step = timedelta(seconds=30)
    indoor = 19.0
    samples: list[ThermalSample] = []
    at = start
    while at <= end:
        heating_on = at < cooling
        hours = (at - start).total_seconds() / 3600
        outdoor = 5.0 + 1.5 * math.sin(hours / 2)
        samples.append(ThermalSample(at, round(indoor, 1), round(outdoor, 1), heating_on))
        equilibrium = outdoor + (2.0 / 0.08 if heating_on else 0.0)
        indoor = equilibrium + (indoor - equilibrium) * math.exp(
            -0.08 * step.total_seconds() / 3600
        )
        at += step
    return samples


if __name__ == "__main__":
    unittest.main()