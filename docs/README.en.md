# Aquecimento Ninjas

Per-room radiator heating for Home Assistant, built on **Better Thermostat**.
Up to **5 radiator valves (TRVs)**, a setup wizard, and an automatically created dashboard with charts.

🇵🇹 **Documentação em português:** [README.md](../README.md)

---

## Features

- **Master switch** – turns the boiler and every room on/off. *Off* has priority over everything.
- **Comfort / Eco mode** – one selector for the whole house; each room has its own comfort and eco temperature.
- **Manual mode** – in the mode selector, the temperature set on the boiler card becomes the target of all valves, and turning the boiler on/off on that card turns the heating on/off. Schedules do not change the mode while it is Manual.
- **Change on the thermostat = new setting** – changing a room's target on its thermostat card (or the valve knob)
  saves it as that room's comfort or eco temperature.
- **Away mode** – automatic when everyone has been away for a configurable time, or manual; uses an away temperature.
- **Multizone** – a switch in the Aquecimento dashboard's Heating header, beside master heating. When on, heat demand stays active while any participating room is below its current target. Its live ON/OFF state also appears below the boiler reference temperature. Rooms paused by windows or excluded from Boost do not block the others.
- **Boiler reference rooms** – when Multizone is off, choose which room sensors the boiler thermostat reads; with two or more it uses their average. When Multizone is on, this selection is ignored and the reference represents the largest temperature-to-target deficit among active rooms.
- **Boiler thermostat** – use an existing one (e.g. `generic_thermostat`) or let the integration create one.
- **Direct TRV test** – in a room's configuration, enable "Control this valve directly" and select the Zigbee2MQTT climate entity for the valve. The integration sends mode and temperature directly, bypassing Better Thermostat. Remove that valve from Better Thermostat first to prevent competing commands; Better Thermostat remains required for other rooms.
- **Boost** – heat only the selected rooms to a boost temperature for 30 min to 6 h; the other rooms are turned off and everything is restored at the end.
- **Emergency** – a button in the Maintenance panel that turns the heating on without looking at any temperature sensor: the boiler is switched on and the valves get the temperature of the boiler card (which you can change during the emergency). It asks for the PIN set in Settings > Boiler (4 to 8 digits; without a PIN the button is not shown), stops by itself after the maximum duration (default 2 h) and locks for 5 minutes after 5 wrong PINs. Turning it off does not ask for the PIN.
- **Windows** – pauses the room 10 s after the window sensor opens and resumes 10 s after it closes; without a sensor, detects an open window from a fast temperature drop.
- **Reliability** – every command to the valve is verified and resent up to 3 times; if the room sensor fails, the room switches to emergency mode (eco temperature).
- **Danfoss ECO TRV command sequencing** – an optional setting under *Configure → TRV Valves* that spaces commands from this integration at least 30 seconds apart between room control groups; off by default.
- **Diagnostics** – "room not heating", "sensor problem", failed command count and diagnostics download. In the Maintenance panel, per room: the requested target and why, the sensor reading, the thermostat state, the last command sent and the last report from each valve.
- **Notifications** – open windows, low batteries, sensor problems and rooms not heating.
- **Statistics** – average, minimum, maximum, spread between rooms, boiler hours/cycles today.
- **ThermoSync** – an advisory dashboard that estimates the lead time to reach Comfort from seven days of Recorder history, the weekly schedule and hourly forecasts. It reads the schedule even when Schedule control is off; it never turns the boiler on.
- **Dashboard** – *Heating*, *Schedule*, *Maintenance* and *Charts* (Enhanced), or *Heating*, *Schedule* and *Charts* (Standard).
- **Aquecimento dashboard** – the main dashboard now uses the integrated neumorphic navigation and current controls and views.
- Portuguese and English.

## Requirements

| Requirement | Notes |
|---|---|
| Home Assistant 2026.5 or newer | Required to create and edit Schedule helpers in the weekly editor |
| [HACS](https://hacs.xyz) | To install this integration and Better Thermostat |
| **Better Thermostat** (required) | One Better Thermostat per room |
| Radiator valves (TRVs) | Max 5 in total, any brand supported by Better Thermostat |
| One temperature sensor per room | Used by Better Thermostat and by the boiler reference |
| Boiler on/off switch or thermostat | Relay that fires the boiler |

### Optional – for the Enhanced dashboard

Without these the integration works normally and creates the Standard dashboard (built-in cards only).

| Frontend card (HACS → Frontend) | Used for | Without it |
|---|---|---|
| [Mushroom](https://github.com/piitaya/lovelace-mushroom) | Whole Enhanced layout | Standard dashboard is used |
| [ApexCharts card](https://github.com/RomRider/apexcharts-card) | Room temperature chart | Chart is skipped |
| [mini-graph-card](https://github.com/kalkih/mini-graph-card) | Room sensors chart | Built-in history graph is used |
Install the cards **before** creating the dashboard, or recreate it afterwards (*Configure → Dashboard → Recreate*).

## 1. Install Better Thermostat (required)

1. **HACS → Integrations →** search **Better Thermostat** → **Download** → restart Home Assistant.
2. **Settings → Devices & services → Add integration → Better Thermostat**, once per room:
   - **Name:** the room (e.g. `BT_Living room`).
   - **Temperature sensor:** the room sensor.
   - **Thermostat (TRV):** the valve(s) of the room. A room with two radiators uses **one** Better Thermostat with both valves.
   - **Window sensor:** optional.
   - **Cooler:** leave **empty**. A cooler switches the thermostat to a heat/cool range and Aquecimento Ninjas cannot set a single target.
3. Advanced settings (recommended):

   | Setting | Value |
   |---|---|
   | Calibration type | **Offset Based** (if your TRV supports a temperature offset) |
   | Calibration mode | **External Sensor Offset Only** |

## 2. Install Aquecimento Ninjas

### HACS (recommended)
1. **HACS → ⋮ → Custom repositories** → URL `https://github.com/noesisaoliveira/aquecimento_ninjas`, type **Integration**.
2. Search **Aquecimento Ninjas** → **Download** → restart Home Assistant.

### Manual
Copy `custom_components/aquecimento_ninjas` to `/config/custom_components/` and restart.

### Already using the YAML version (packages + automations)? Remove it first
The integration does everything the YAML version did. If both stay active, **they control the same TRVs and the boiler at the same time** (temperatures changing on their own, boost restored twice, boiler switching outside the schedule). The integration's entities also get a `_2` suffix because the IDs are already taken.

Make a **backup** (*Settings → System → Backups*) and, **before** adding the integration, remove:

| Where | What to remove |
|---|---|
| `/config/packages/heating.yaml` | The whole file (`input_number`, `input_boolean`, `input_select.aquecimento_modo`, `group.aquecimento_pessoas`, template sensors `aquecimento_*` and `caldeira_*`) |
| `/config/packages/aquecimento_boost_package.yaml` (or `aquecimento_boost.yaml`) | The whole file (includes the `aquecimento_boost_iniciar/parar` scripts, `timer.aquecimento_boost` and the `aquecimento_boost_fim` and `aquecimento_boost_guarda` automations) |
| `/config/automations.yaml` | The automations `aquecimento_aplicar_horarios`, `aquecimento_valvula_para_slider`, `aquecimento_presenca`, `aquecimento_modo_ausente`, `aquecimento_interruptor_geral`, `aquecimento_janela_aberta`, `aquecimento_bateria_fraca` (or delete them in *Settings → Automations*) |
| `/config/scripts.yaml` | The `aquecimento_configurar_valvulas` script |
| `/config/dashboards/aquecimento.yaml` and the *Aquecimento* dashboard | The old dashboard (*Settings → Dashboards*). The integration creates a new one |
| Scheduler schedules | Schedules that change `input_select.aquecimento_modo`. Recreate them afterwards for the integration's **Mode** select |

The **boiler thermostat** (`generic_thermostat` `climate` in `configuration.yaml`) has two options:
- **Keep** it and choose *use existing* in the wizard. Then change its `target_sensor` to the integration's **Reference temperature** sensor (see [below](#using-an-existing-boiler-thermostat)).
- **Remove** the block and choose *create* in the wizard, with the same relay (e.g. `switch.kitchen_caldeira`).

**Do not remove:** Better Thermostat, the TRVs, the room sensors, Zigbee2MQTT or other packages (e.g. `luzes.yaml`). If the `packages` folder still has other files, keep the `packages: !include_dir_named packages` line.

Then: *Developer tools → Check configuration* → **restart** → in *Settings → Entities* delete the old `aquecimento_*` / `caldeira_*` entities shown as *unavailable* → only then add the integration.

## 3. Setup wizard

**Settings → Devices & services → Add integration → Aquecimento Ninjas**

| Step | What you choose |
|---|---|
| 1. Name | Name and boiler thermostat: *use existing* or *create* |
| 2. Boiler | Existing: the climate entity (+ optional relay for statistics). Create: the relay, tolerances and minimum cycle (5 min recommended); emergency PIN and maximum duration |
| 3. Rooms | Per room: name, Better Thermostat or direct test TRV, room sensor, optional battery and window sensors. Repeat until all rooms are added (max 5 valves) |
| 4. Presence | People for away mode, delay, notification service (`notify.mobile_app_…`), window/battery notifications |
| 5. Automations | Enable/disable Comfort/Eco apply, valve sync, presence, away temperature and master switch; set a maximum heating runtime and adjust verification settings; "Slow temperature sensors" for sensors that only report when the temperature changes (failure after 8 h without readings instead of 3 h) |
| 6. Windows | Enable/disable pausing and adjust debounce, temperature drop and pause duration |
| 7. Schedule | Choose whether active blocks mean Comfort/Eco or turn heating on/off |
| 8. Dashboard | Create dashboard, its title and style (Automatic / Enhanced / Standard) |
| 9. ThermoSync | Optional: enable recommendations and select forecast, rooms, outdoor sensor and mobile service |

Change anything later in **Settings → Devices & services → Aquecimento Ninjas → Configure**.

These options replace the controls from the YAML `aquecimento_*` automations:

| YAML automation | Integration option |
|---|---|
| `aquecimento_aplicar_horarios` | **Automations → Apply Comfort/Eco temperatures**; re-apply interval, verification and retries |
| `aquecimento_valvula_para_slider` | **Automations → Sync thermostat changes to Comfort/Eco** |
| `aquecimento_presenca` | **Automations → Set away mode from presence**; people and delay in **Presence and notifications** |
| `aquecimento_modo_ausente` | **Automations → Apply the away temperature** |
| `aquecimento_interruptor_geral` | **Automations → Enforce the master heating switch** |
| `aquecimento_janela_aberta` | **Windows → Pause heating**; debounce, temperature-drop and pause timings are adjustable. Its notification is controlled in **Presence and notifications** |
| `aquecimento_bateria_fraca` | **Presence and notifications → Notify low batteries**; percentage threshold and daily check time |

The default low-battery threshold is **20%**. In **Presence and notifications**, you can also turn off window, sensor-failure or not-heating alerts independently without disabling heating control.

In the dashboard's **Schedule** view, an administrator can create a Schedule helper, select an existing one, or rename the selected helper. Drag on a day row to create a block, drag a block to move it, and use its edges to resize it; the time fields are also editable. Blocks cannot overlap or cross midnight. The selected helper controls the integration: active blocks select **Comfort** (outside them is **Eco**) or turn heating on, depending on the action chosen in **Configure → Schedule**. The editor requires Home Assistant 2026.5 or later. YAML Schedule helpers are shown read-only. On upgrade, the integration replaces legacy schedule cards in the **Schedule** view while preserving the dashboard's other views and cards.

Schedules made with the legacy Scheduler integration are not converted or deleted automatically. Recreate them in the weekly editor; the old schedules remain until removed using the option below.

To delete all schedules created by the Scheduler integration, go to **Settings → Devices & services → Aquecimento Ninjas → Configure → Delete all Scheduler schedules**. The integration shows how many it found and asks for confirmation before permanently removing them.

### ThermoSync

Configure it under **Settings → Devices & services → Aquecimento Ninjas → Configure → ThermoSync**:

1. Enable recommendations.
2. Select a weather entity with hourly forecasts and the rooms to analyze.
3. Optionally select an outdoor temperature sensor and a `notify.mobile_app_*` service.
4. Keep a weekly Schedule helper with future blocks selected. ThermoSync reads those blocks even when the **Schedule** control is off; that separate control can enable automations that change the mode or turn heating on/off.
5. Ensure Recorder retains room and outdoor temperatures, boiler state and window-sensor history. Open ThermoSync from the sidebar. It refreshes every 30 minutes and 30 seconds after relevant state changes.

ThermoSync fits one independent model per room from the last seven days of Recorder history. It first aggregates observations into five-minute intervals using medians to reduce sensor quantization noise, discarding intervals that contain a boiler-state transition. It then excludes pairs with an open window or a gap longer than 90 minutes. It requires at least 12 valid pairs, including at least 3 with heating on and 3 with heating off; models below 5% confidence are rejected.

For each pair, `xᵢ = average(Tout − Tin)`, `yᵢ = ΔTin/Δt`, and `Hᵢ = 1` when heating is on or `0` when off. Ordinary least squares fits:

$$yᵢ = αHᵢ + βxᵢ = αHᵢ + β(Tout − Tin)$$

`α` is the heating gain (°C/h) and `β` is the heat-loss rate (1/h). The projection linearly interpolates the outdoor forecast and advances in five-minute steps:

$$T_{eq} = T_{out} + αH/β, \qquad T_{in}(t+Δt)=T_{eq}+[T_{in}(t)-T_{eq}]e^{-βΔt}$$

A binary search on five-minute increments finds the latest start whose projected temperature reaches the configured comfort target, without adding a setpoint margin. If the no-heating projection at the start of the next comfort block is at or above the target, the report advises against turning heating on for that period. The projection assumes heating remains on after the proposed start until the scheduled comfort time; it does not simulate the thermostat switching off at the target. The error is `RMSE = sqrt(Σ(yᵢ − ŷᵢ)²/N)`. With `Sxx = Σxᵢ²`, `Sxu = ΣxᵢHᵢ`, `Suu = ΣHᵢ²` and `D = Sxx·Suu − Sxu²`, it calculates `conditioning = min(1, D/(Sxx·Suu))` and `coverage = min(1, N_on/8, N_off/8)`. Confidence is `coverage × sqrt(conditioning) × exp(−RMSE/0.5)`: a quality score, not a probability. If history, a future block or forecast coverage is insufficient, no start time is suggested. The dashboard report shows the comfort period, recommendation or do-not-heat decision, projected comfort temperature, input sources and per-room model metrics; it can send at most one notification per period, persisting deduplication across restarts. Estimates do not control heating or measure/guarantee gas savings.

Times are estimates and do not control the master heating switch. Without a gas meter, the integration cannot measure or guarantee gas savings; sun, wind and occupancy can also change the result.

**Maximum heating runtime:** in **Automation behavior**, set *Maximum heating runtime* (default `0`, disabled). For example, `2` turns off the master heating switch after two continuous hours. With *Notify 10 minutes before automatic shutdown* enabled and a notification service configured, you receive a warning before shutdown. The limit and warning state survive Home Assistant restarts.

**Danfoss ECO TRV command sequencing:** under **Settings → Devices & services → Aquecimento Ninjas → Configure → TRV Valves**, enable *TRV Danfoss ECO sequence commands* to leave at least 30 seconds between commands sent to different room control groups. It covers heating, shutdown, target changes, pauses, resumes and retries. Commands for the same room are sent together; the first room does not wait. It is off by default and does not control Better Thermostat's internal commands or other automations.

### Using an existing boiler thermostat
Set its target sensor to the integration's **Reference temperature** sensor, e.g. for `generic_thermostat`:

```yaml
climate:
  - platform: generic_thermostat
    name: Boiler
    heater: switch.boiler_relay
    target_sensor: sensor.aquecimento_reference_temperature   # check the exact entity id
    min_cycle_duration:
      minutes: 5
```

## Entities

| Entity | Purpose |
|---|---|
| `switch.*_heating_on` | Master switch |
| `select.*_mode` | Eco / Comfort |
| `switch.*_away_mode`, `number.*_away_temperature` | Away mode and its temperature |
| `number.*_<room>_comfort`, `number.*_<room>_eco` | Room temperatures |
| `switch.*_<room>_use_for_boiler` | Room used by the boiler reference (first room by default) |
| `sensor.*_reference_temperature` | Average of the selected rooms → boiler |
| `sensor.*_average/minimum/maximum_temperature`, `sensor.*_warmest_to_coldest_room` | House statistics |
| `sensor.*_boiler_on_today`, `…_boiler_cycles_today`, `…_boiler_average_cycle` | Boiler statistics |
| `sensor.*_thermosync_next_start` | Next estimated start, confidence, coverage and projection |
| `climate.*_boiler` | Only when the integration creates the boiler thermostat |
| `switch.*_boost`, `sensor.*_boost_ends` | Boost on/off and when it ends |
| `binary_sensor.*_<room>_window_open` | Room paused by an open window (reason: contact or temperature) |
| `binary_sensor.*_<room>_sensor_problem` | Sensor unavailable or silent for 3 h → emergency mode |
| `binary_sensor.*_<room>_not_heating` | 1 °C or more below target for 2 h |
| `switch.*_window_detection_by_temperature_drop` | Turns the sensor-less window detection on/off |
| `number.*_boost_duration`, `number.*_boost_temperature`, `switch.*_<room>_boost` | Boost settings and rooms |

Entity ids depend on the name you choose and the Home Assistant language.

## How it works

Priority (highest first):

1. **Master switch off** → boiler and all rooms *off*. Turning one back to *heat* is undone.
2. **Away mode on** → every room at the away temperature.
3. **Mode Comfort / Eco** → every room at its comfort / eco temperature.

When the master switch is turned on, the boiler thermostat is set to the **highest** comfort (or eco) temperature among the rooms. You can then change it freely on the boiler thermostat; it is only reset the next time you turn the heating on.

The integration re-applies the targets on every change and every 30 minutes, removes Better Thermostat presets
(they would override the target), and turns a room back to *heat* if the master switch is on.

## Windows, reliability and diagnostics

**Open window – automatic pause and resume** (works with any valve):
- *With a window sensor:* open for 10 s → the room is turned off; closed for 10 s → back to the right temperature.
- *Without a sensor:* if the room temperature drops 1 °C or more within 5 minutes while heating, the room is paused.
  It resumes when the temperature stops falling (at least 15 min, at most 60 min).
  Turn it off with the *Window detection by temperature drop* switch.

**Verified commands:** after every command the integration checks after 90 s that the valve applied it and resends
up to 3 times. Failures are counted in the `command_failures` attribute of *not heating*.

**Emergency mode:** if a room sensor is unavailable or silent for 3 h, the room is left out of the boiler average and
kept at its eco temperature until the sensor is back. If no reference room has a valid sensor, the boiler thermostat
created by the integration turns the boiler off.

**Room not heating:** on when the room is 1 °C or more below target for 2 hours in a row
(weak boiler, unbalanced radiator or stuck valve).

**Diagnostics download:** *Settings → Devices & services → Aquecimento Ninjas → ⋮ → Download diagnostics*.
Includes the configuration, each room's state and the latest readings. Attach it to GitHub issues.

## Boost

Select the rooms (`<room> boost` switches), set duration and temperature, then turn on **Boost** or call
`aquecimento_ninjas.start_boost` (optional `hours`, `temperature`). During the boost:
- the selected rooms and the boiler heat to the boost temperature, other rooms are off;
- the boiler reads only the selected rooms;
- Comfort/Eco, away mode and "change on the thermostat" are paused.

When it ends (or `aquecimento_ninjas.stop_boost`), the previous state is restored. Turning the master switch off cancels it.
A running boost survives a Home Assistant restart.

## Dashboard

Created at `/aquecimento-ninjas`. Two styles (*Configure → Dashboard → Style*):

| Style | Views | Needs |
|---|---|---|
| **Enhanced** | Heating (with Boost), Schedule, Maintenance, Charts | [Mushroom](https://github.com/piitaya/lovelace-mushroom). Optional: [ApexCharts](https://github.com/RomRider/apexcharts-card), [mini-graph](https://github.com/kalkih/mini-graph-card) |
| **Standard** | Heating, Schedule, Charts | Nothing (built-in cards) |
| **Automatic** (default) | Enhanced when Mushroom is installed, otherwise Standard | |
| **Aquecimento dashboard** | Main dashboard with the interface previously available in Beta Labs | Created at `/aquecimento-ninjas` |

It is a normal dashboard: you can edit it.
- On upgrade to 2.0.21, the Aquecimento dashboard adopted the integrated interface and Beta Labs was removed from the sidebar.
- When dashboard creation is enabled, each integration upgrade automatically recreates the Aquecimento dashboard and replaces manual edits.
- **Recreate** (overwrites edits): *Configure → Dashboard → Recreate*, or action `aquecimento_ninjas.create_dashboard`.
- Room changes in *Configure → Rooms* recreate it automatically.
- The dashboard uses internal Home Assistant APIs. If a future Home Assistant version changes them, the heating keeps
  working and a warning is logged; create the dashboard manually in that case.

## Updates

HACS shows an update when a new **GitHub release** is published. See [CHANGELOG.md](../CHANGELOG.md).

## Troubleshooting

| Problem | Check |
|---|---|
| Wizard says Better Thermostat is missing | Install and configure Better Thermostat first, restart |
| A room shows two targets (e.g. 16 / 23) | A cooler is configured in its Better Thermostat → remove it |
| A room does not follow Comfort/Eco | Master switch on? Away mode off? See *Settings → System → Logs* |
| Boiler never fires | Existing thermostat: is its target sensor the reference sensor? Created: is the relay correct? |
| Dashboard missing | Check the log; run `aquecimento_ninjas.create_dashboard` |
| A room stops for no reason | Check *window open* (reason `temperature`): turn off *Window detection by temperature drop* if draughts trigger it |
| Room at eco temperature in Comfort mode | *Sensor problem* is on: the room sensor is not reporting (battery, range) |

## Recommendations

### Tolerances and residual heat

Recommended scenario with one Better Thermostat per room, an integration-created boiler thermostat and Multizone on.
It makes sure valves open before the boiler fires and uses residual heat after it stops. Example with a 21 °C target:

| Setting | Value | Why |
|---|---|---|
| Better Thermostat tolerance (every room) | **0.2 °C** | Valves open at 20.8 °C, before the boiler. With 0.1 °C they would open and close on every small change |
| Boiler cold tolerance | **0.4 °C** (default) | The boiler fires at 20.6 °C with valves already open |
| PumpOverrun Protection | **On** | The boiler stops at 20.9 °C with valves open: residual heat is used |
| Boiler hot tolerance | **0 °C** | Higher values keep the boiler running with no circulation |
| Minimum cycle | **5 min** | Slow rooms already produce long cycles; more only causes overshoot |

Resulting cycle: valves open at 20.8 °C → boiler fires at 20.6 °C → boiler stops at 20.9 °C → hot water left in the
radiators heats up to 21.0 °C → valves close. The boiler cold tolerance must always be higher than the Better Thermostat
tolerance (ideally +0.2 °C); if they are equal, the boiler can fire with no valve open. The saving is moderate and is not
measured without a gas meter.

### Boiler water temperature

On a condensing boiler, start with a **55 °C** radiator flow temperature; 50 °C in mild weather,
60 °C on the coldest days if a room does not reach comfort. Avoid 70–80 °C (no condensing, more swing).


## License

[MIT](../LICENSE)
