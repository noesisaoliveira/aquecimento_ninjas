# Changelog

## 2.2.3 - 2026-12-07

- Fix the ThermoSync calibration card showing "Custom element doesn't exist" after an update: the Lovelace module resources (ThermoSync, schedule editor, Beta Labs) are now registered with a version query (?v=VERSION) and existing resources are updated, so browsers no longer keep the old cached card code.

## 2.2.2 - 2026-12-07

- Calibration: the temperature-drop open-window detection is ignored during a calibration (only window contact sensors can abort it), and an aborted run now records which room and pause cause stopped it, shown in the history.

## 2.2.1 - 2026-12-07

- ThermoSync calibration card: each run in the history can now be expanded to show its full results (gain, loss, time constant, error, confidence and samples per room, plus durations and outdoor temperature).

## 2.2.0 – 2026-12-07

- Add ThermoSync calibration: a step-response test (heating step followed by free cooling, adaptive duration, all rooms at once, manual start) that identifies heat gain and heat loss with controlled excitation. Includes a dashboard card with requirements, countdown and history, `start_calibration`/`cancel_calibration` services and a calibration sensor.
- Calibrations complement the 7-day history through a confidence-weighted average (60-day half-life). Scientific basis documented in the manuals.

## 2.1.18 – 2026-12-06

- Add *Enable ThermoSync notifications* to the ThermoSync options to turn the mobile notifications on or off without removing the notification service. On by default.

## 2.1.17 – 2026-12-06

- Fix ThermoSync mobile notifications never being sent. The start time is recalculated every refresh and drifted a few minutes ahead, so the timer kept being postponed; once the start passed, the period was dropped for the next day. A period now stays current until its comfort time, and the notification is sent when the start is 10 minutes away or less ("start now" if it has already passed).
- When the target is reachable with heating but no longer by the comfort time, recommend starting now instead of dropping the period.

## 2.1.16 – 2026-12-05

- Replace the archived ApexCharts room-temperature chart with Home Assistant's built-in history graph. The chart now appears for every Enhanced dashboard, not only when ApexCharts was installed; ApexCharts is no longer used or detected.

## 2.1.15 – 2026-12-05

- Use the native climate temperature API (`native_temperature_unit`, `native_current_temperature`, `native_target_temperature`) for the boiler thermostat, removing the deprecation warnings that would stop working in Home Assistant 2027.11. Older Home Assistant releases keep the previous API.

## 2.1.14 – 2026-12-05

- Make manual diagrams readable in the dark theme: text, lines and boxes switch to dark-theme colours; the light theme is unchanged.

## 2.1.13 – 2026-12-05

- Expand the ThermoSync manual section with its scientific framing (1R1C grey-box model, OLS normal equations, zero-order-hold projection, optimum start), illustrative figures, the analytical solution that justifies binary search, decision rules and limitations.
- Rename the ThermoSync dashboard heading card to "Ninjas ThermoSync", including saved dashboards; the sidebar entry stays "ThermoSync".

## 2.1.12 – 2026-12-05

- Add a Recommendations chapter to the manuals and READMEs: tolerance settings that open valves before the boiler fires and use residual heat, plus boiler water temperature guidance.
- Document the 0.4 °C cold-tolerance default and update manual version stamps.

## 2.1.11 – 2026-12-04

- Raise the default boiler cold tolerance to 0.4 °C and migrate existing installations below that value, so Better Thermostat (0.3 °C) opens valves before the boiler starts.

## 2.1.10 – 2026-12-04

- Show a room circuit as open when one of its TRV climate entities reports `hvac_action: heating`, even if the room thermostat is idle.

## 2.1.9 – 2026-12-04

- Resample Recorder history into five-minute medians to prevent quantized, high-frequency updates from inflating thermal rates.
- Reject ThermoSync fits below 5% confidence so unstable models cannot produce heating recommendations.

## 2.1.8 – 2026-12-04

- Report when the no-heating projection already meets the next comfort target, and show its projected temperature at the scheduled time.

## 2.1.7 – 2026-12-04

- Calculate ThermoSync start times against the configured comfort target without an added uncertainty margin.
- Update the report and manuals to explain the projection assumptions.

## 2.1.6 – 2026-12-04

- Add a detailed ThermoSync analysis report with the scheduled comfort period, recommended start, data sources, per-room model metrics and projected comfort temperature.

## 2.1.5 – 2026-12-04

- Parse native time values returned by Schedule helpers so ThermoSync can find upcoming comfort periods.

## 2.1.4 – 2026-12-04

- Expose ThermoSync Schedule response shape, parsed period count and forecast point count for diagnostics.

## 2.1.3 – 2026-12-04

- Accept native datetime values in hourly weather forecasts so ThermoSync can build projections.

## 2.1.2 – 2026-12-04

- Keep ThermoSync recommendations available when Schedule heating control is disabled.
- Expand Portuguese and English ThermoSync setup, model and formula documentation.

## 2.1.1 – 2026-12-04

- Fix ThermoSync setup by avoiding a collision with Home Assistant's coordinator refresh callback.

## 2.1.0 – 2026-12-04

- Add ThermoSync, an independent advisory dashboard that estimates room warm-up time from seven days of Recorder history and hourly weather forecasts.
- Show a projected comfort-period temperature curve, historical room/outdoor temperatures, model confidence and data coverage.
- Add optional mobile notifications at the recommended start time, deduplicated and persisted per comfort period.
- Keep heating control unchanged; ThermoSync does not measure or guarantee gas savings.

## 2.0.24 – 2026-12-04

- Update the English and Portuguese manuals with Multizone and Danfoss ECO command sequencing guidance.
- Fix text overflow in the system overview diagram across all manual copies.
- Add a Portuguese release summary PDF covering v1.9.0 through v2.0.23.

## 2.0.23 – 2026-12-04

- Automatically regenerate the dashboard once per integration version when dashboard creation is enabled; manual edits are replaced.
- Use a home-and-thermometer icon for the Multizone card.

## 2.0.22 – 2026-12-04

- Place the Multizone card after room cards and before Boost, including when updating saved dashboards.

## 2.0.21 – 2026-12-04

- Promote the former Beta Labs interface to the Aquecimento dashboard and remove the separate Beta Labs panel during upgrade.
- Show live Multizone ON/OFF status below the boiler reference temperature.
- Add optional 30-second pacing between room-group TRV commands.

## 2.0.20 – 2026-12-04

- Fix Home Assistant manifest validation by declaring the HTTP dependency and removing the obsolete minimum-version field.

## 2.0.19 – 2026-12-04

- Add an optional Multizone mode that keeps boiler demand active until every participating room reaches its target.
- Add the Multizone switch to Beta Labs and regular dashboards, including a non-destructive update for saved dashboards.
- Fix missing room-step placeholders in the custom settings page.

## 2.0.18 – 2026-12-04

- Add a branded Beta Labs settings page with bilingual helper text and native Options Flow validation.

## 2.0.17 – 2026-12-04

- Register the Portuguese manual route so language switching works in Home Assistant.

## 2.0.16 – 2026-12-04

- Add a complete Portuguese (Portugal) manual with in-dashboard language switching and dark-theme support.

## 2.0.15 – 2026-12-04

- Add an in-dashboard Manual tab to Beta Labs and package the manual and screenshots with the integration.
- Track valve commands as pending, confirmed or failed, and show confirmation failures in Maintenance.
- Improve manual cover sizing for desktop and mobile, and make dense tables scrollable on narrow screens.
- Expand the manual's boiler, PumpOverrun Protection and operating-default documentation.

## 2.0.14 – 2026-12-03

- Add optional PumpOverrun Protection to stop the boiler 0.1 °C before its target.

## 2.0.13 – 2026-12-03

- Match exported charts more closely to Home Assistant History with its colors, dark plot, stepped lines, temperature scale, two-hour ticks, and titles.

## 2.0.12 – 2026-12-03

- Improve XLSX temperature charts with bottom legends, dashed target lines, and a boiler setpoint comparison.

## 2.0.11 – 2026-12-03

- Fix Excel rejecting exported charts by using supported date-axis units for 24-hour chart intervals.

## 2.0.10 – 2026-12-03

- Version the XLSX export resource URL and remove stale Lovelace registrations so browsers load the current chart exporter after an update.

## 2.0.9 – 2026-12-03

- Align exported XLSX chart series and time ranges with the Beta Labs History view, including weekly statistics and daily boiler-on hours.

## 2.0.8 – 2026-12-03

- Make Beta Labs Charts groups span the full width of the dashboard.

## 2.0.7 – 2026-12-03

- Make all Mushroom cards and charts span the full width of the Charts view.
- Align exported chart readings by minute, carry values forward, and interpret compact history timestamps in seconds correctly.

## 2.0.6 – 2026-12-03

- Read room humidity from thermostat attributes when no separate humidity sensor is configured, and show it alongside room temperature in Beta Labs readings.
- Support Home Assistant's compact, entity-keyed history response when exporting chart data to XLSX.

## 2.0.5 – 2026-12-03

- Add room humidity sensor configuration and 24-hour and weekly humidity charts.
- Export seven days of chart data to XLSX with native charts linked to their data sheets.

## 2.0.4 – 2026-12-03

- Migrate existing installations to turn heating on during active schedule blocks and off when inactive.

## 2.0.3 – 2026-12-03

- Default new installations to turning the master heating switch on for active schedule blocks and off when inactive; retain each existing installation's saved choice.

## 2.0.2 – 2026-12-03

- Add plus and minus controls beside the Beta Labs boiler target, using the climate entity's step and temperature limits.
- Show the Schedule enabled state in the Beta Labs Schedule header, restore Boost before Mode and Presence, and hide window history when no room has a configured window sensor.

## 2.0.1 – 2026-12-03

- Move the Schedule enable control to the Beta Labs Schedule view header, keeping it in the weekly editor on the standard dashboard.
- Chart room temperatures against their targets over 24 hours and by weekly hourly averages, and add seven-day open-window history.

## 2.0.0 – 2026-12-03

- Add a persistent Schedule toggle to the weekly schedule card. When disabled, the selected Schedule helper no longer controls heating; it remains enabled by default for existing setups.

## 1.9.9.72 – 2026-12-03

- Add a Portuguese (Portugal) / English language setting for integration-created dashboards and messages.
- Show the boiler target below its illustration, keep mobile circuit readings fully visible, and rename the Beta Labs dashboard to "Aquecimento - Beta Labs".

## 1.9.9.71 – 2026-12-03

- Apply the Maintenance card style to Charts groups and keep charts full-width within each group.
- Format room temperatures to two decimal places and align circuit readings after room names.

## 1.9.9.7 – 2026-12-03

- Keep the schedule editor open when selecting or creating a Schedule helper, and add confirmed deletion for storage schedules.
- Refine Beta Labs room readings with aligned current and target temperatures, show selected boiler rooms, remove the dashboard masthead, and compact the Maintenance layout.

## 1.9.9.6 – 2026-12-03

- Remove the redundant Boiler heading, keep the heating controls below the view title and above the boiler, and place Mode and presence after the room cards.
- Reformat the Charts view by aligning section headings and summary across the full width.

## 1.9.9.5 – 2026-12-03

- Reissue version 1.9.9.4 without functional code changes.

## 1.9.9.4 – 2026-12-03

- Refine Beta Labs with current room temperatures, the boiler reference temperature and selected rooms, and remove redundant heating and boiler indicators.
- Group Boost and mode/presence controls into room-style cards, and move documentation to Maintenance.

## 1.9.9.3 – 2026-12-03

- Restore the integration-owned Beta Labs dashboard and keep its existing heating-only visualization, controls, and other views.
- Remove the full Aura bundle and migrate the generated Aura-only dashboard back to Beta Labs without overwriting customized dashboards.

## 1.9.9.2 – 2026-12-03

- Fix Scheduler schedule cleanup on Home Assistant 2026.11.3 and show the no-schedules result instead of an HTTP 500.
- Bundle Aura v0.17.5 locally for Beta Labs, removing the separate Aura HACS installation requirement.

## 1.9.9.1 – 2026-12-03

- Show a friendly no-schedules result before checking whether the Scheduler removal service is loaded.
- Keep the weekly schedule name field stable during Home Assistant state updates so it remains editable.
- Rework Beta Labs heating cards into compact per-room controls, retain the current climate card configuration, and separate Boost from the boiler/circuit overview.

## 1.9.9 – 2026-12-03

- Add an optional Beta Labs dashboard with a responsive neumorphic shell around the integration's existing controls and views; toggling the option creates or removes only the Beta Labs dashboard.
- Add a live heating illustration to Beta Labs with an animated boiler and active room circuits.
- Replace the legacy Scheduler card with an integrated weekly editor for native Home Assistant Schedule helpers; preserve other saved dashboard views and cards during migration.
- Require Home Assistant 2026.5 or newer for Schedule helper editing.
- Add a confirmed configuration action to find and delete all schedules created by the Scheduler integration.

## 1.9.0 – 2026-12-03

- Allow schedules to turn the master heating switch on when active and off when inactive. The Scheduler card can schedule the master switch directly; native Schedule helpers gain a selectable action, while the existing Comfort/Eco behavior remains the default.
- Update the boiler target automatically when a room's Comfort or Eco setpoint changes while heating is on.

## 1.8.0 – 2026-12-02

- Allow a room to control a Zigbee2MQTT TRV climate directly, bypassing Better Thermostat for isolated testing. Better Thermostat remains required for the integration and other rooms; remove the tested TRV from BT to avoid competing commands.

## 1.7.3 – 2026-12-02

- Fix the last-command diagnostic sensor writing Home Assistant state from outside the event loop.

## 1.7.2 – 2026-11-27

- A command to a room thermostat is now confirmed as soon as the thermostat shows the requested mode and temperature, instead of waiting for the verification delay (the retry check is unchanged).

## 1.7.1 – 2026-11-27

- Valve communication in the Maintenance panel: each room shows when the last command was sent to its thermostat (and whether it was confirmed) and when each of its valves last reported to Home Assistant. New diagnostic sensor "<room> last command". Rooms without battery or window sensors now also appear in that section.
- The same section also shows, per room, the target the rules ask for and why (comfort, eco, manual, away, boost, window paused, sensor not reporting...), the room sensor reading and age, and the thermostat state, to explain valves that go idle before the room reaches the target.

## 1.7.0 – 2026-11-27

- Fix the "Boiler - hours on per day" chart repeating the previous day's value on the day after: the on-time sensor is now a resetting total and the chart shows each day's own hours. Recreate the dashboard to update the chart; Home Assistant may ask to reset the old statistics of the sensor (Settings > Repairs).
- Add a "Slow temperature sensors" option (Automation behavior): for room sensors that only report when the temperature changes, a sensor is treated as failed after 8 h without readings instead of 3 h, so the room is not switched to eco by mistake.

## 1.6.1 – 2026-11-24

- The emergency button now also turns the heating on: the boiler shows On and every valve is sent the boiler target temperature. When it ends, heating and valves go back to what they were before. Turning the heating off during an emergency ends it.
- During an emergency, changing the target on the boiler card sends it to every valve.

## 1.6.0 – 2026-11-24

- Add a Manual mode to the mode selector: the target set on the boiler card is applied to every valve, and turning the boiler on or off on that card turns the heating on or off. Slider sync and Schedule changes are ignored while in Manual.

## 1.5.3 – 2026-11-24

- Turning the emergency boiler off no longer asks for the PIN; only turning it on does.
- The emergency maximum duration can be set down to 0.1 h in steps of 0.1 h.

## 1.5.2 – 2026-11-24

- Turning the heating on no longer waits for the boiler minimum cycle (up to 5 minutes) before switching the boiler on.

## 1.5.1 – 2026-11-23

- Fix the integration failing to set up on recent Home Assistant versions (removed `STATE_ALARM_*` constants in the emergency panel).
- Load the platform modules in the executor to avoid the blocking `import_module` warning.

## 1.5.0 – 2026-11-23

- Add an emergency button to the Maintenance panel that turns the boiler on regardless of any temperature sensor. It asks for a numeric PIN (4-8 digits) set in Settings > Boiler, stops by itself after a configurable time (default 2 h), and locks for 5 minutes after 5 wrong PINs. Without a PIN the button is not shown.
- Fix the Schedule entity mode switching failing when the entity turns off (missing imports).

## 1.4.2 – 2026-11-20

- When heating is turned on, the boiler setpoint is set to the highest room target of the current mode (Comfort or Eco); it can still be changed afterwards.

## 1.4.0 – 2026-11-19

- Add a scheduler type option: the existing Scheduler card or a Home Assistant Schedule entity.
- A selected Schedule entity maps active to Comfort and inactive to Eco; the dashboard shows the selected helper.

## 1.3.1 – 2026-11-19

- Add an optional maximum heating runtime, disabled by default, with a configurable 10-minute warning notification.
- Persist the heating cycle start and warning state across Home Assistant restarts.

## 1.3.0 – 2026-11-19

- Add individual controls for the former `aquecimento_*` YAML automations in setup and integration options.
- Make apply interval, thermostat verification delay/retries, daily battery-check time, and window detection/pause timings configurable.
- Keep the low-battery threshold configurable (20% by default).

## 1.2.0 – 2026-11-15

- **Open window pause/resume** for any valve: contact sensors (10 s debounce) or a fast temperature drop
  (≥ 1 °C in 5 min). New entities: `<room> window open`, switch *Window detection by temperature drop*.
- **Verified commands**: room thermostat commands are checked after 90 s and resent up to 3 times.
- **Emergency mode** when a room sensor is unavailable or silent for 3 h: room at eco temperature, left out of the
  boiler reference; the created boiler thermostat turns the boiler off without a valid reference.
- **Diagnostics**: `<room> sensor problem`, `<room> not heating` (≥ 1 °C below target for 2 h), notifications,
  and *Download diagnostics*.
- Dashboard: Diagnostics card (Standard) and Maintenance view always present (Enhanced).

After updating, recreate the dashboard: *Configure → Dashboard → Recreate*.

## 1.1.0 – 2026-11-15

- **Boost**: heat selected rooms to a boost temperature for 30 min–6 h, other rooms off, previous state restored at the end.
  New entities: Boost switch, Boost ends sensor, Boost duration/temperature, per-room boost switches.
  New actions: `aquecimento_ninjas.start_boost`, `aquecimento_ninjas.stop_boost`.
- **Enhanced dashboard** (Mushroom): views Heating, Schedule (Scheduler card), Maintenance and Charts
  (ApexCharts and mini-graph when installed). New option *Dashboard style*: Automatic / Enhanced / Standard.
- Standard dashboard now also shows the Boost.

After updating, recreate the dashboard: *Configure → Dashboard → Recreate*.

## 1.0.1 – 2026-11-09

- Integration icon (`brand/icon.png`, `brand/icon@2x.png`) for Home Assistant and the HACS Marketplace.

## 1.0.0 – 2026-11-09

First release.

- Setup wizard: boiler (existing or created thermostat), up to 5 valves in rooms with Better Thermostat, presence, notifications, dashboard.
- Master switch, Comfort/Eco mode, away mode with away temperature.
- Target changed on a room thermostat becomes the room's comfort/eco value.
- Boiler reference temperature from selected rooms (average).
- House and boiler statistics sensors.
- Automatic dashboard with views Heating and Charts; `aquecimento_ninjas.create_dashboard` action.
- Portuguese and English.
