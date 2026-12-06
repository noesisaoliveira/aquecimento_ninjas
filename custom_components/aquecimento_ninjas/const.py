"""Constants for Aquecimento Ninjas."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "aquecimento_ninjas"
VERSION = "2.1.18"
DOCS_URL = "https://github.com/noesisaoliveira/aquecimento_ninjas"

PLATFORMS: list[Platform] = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.CLIMATE,
]

BETTER_THERMOSTAT_DOMAIN = "better_thermostat"
MAX_VALVES = 5

CONF_BOILER_MODE = "boiler_mode"
CONF_BOILER_CLIMATE = "boiler_climate"
CONF_BOILER_SWITCH = "boiler_switch"
CONF_PUMP_OVERRUN_PROTECTION = "pump_overrun_protection"
CONF_COLD_TOLERANCE = "cold_tolerance"
CONF_HOT_TOLERANCE = "hot_tolerance"
CONF_MIN_CYCLE = "min_cycle"
CONF_EMERGENCY_PIN = "emergency_pin"
CONF_EMERGENCY_HOURS = "emergency_hours"
CONF_SLOW_SENSORS = "slow_sensors"

CONF_ROOMS = "rooms"
CONF_ROOM_ID = "id"
CONF_ROOM_NAME = "room_name"
CONF_ROOM_CLIMATE = "climate"
CONF_ROOM_DIRECT = "direct_control"
CONF_ROOM_VALVES = "valves"
CONF_ROOM_SENSOR = "sensor"
CONF_ROOM_HUMIDITY_SENSOR = "humidity_sensor"
CONF_ROOM_BATTERIES = "batteries"
CONF_ROOM_WINDOWS = "windows"
CONF_ADD_ANOTHER = "add_another"

CONF_PERSONS = "persons"
CONF_AWAY_DELAY = "away_delay"
CONF_NOTIFY = "notify_service"
CONF_NOTIFY_WINDOWS = "notify_windows"
CONF_NOTIFY_BATTERY = "notify_battery"
CONF_NOTIFY_SENSOR_FAILURE = "notify_sensor_failure"
CONF_NOTIFY_NOT_HEATING = "notify_not_heating"
CONF_BATTERY_THRESHOLD = "battery_threshold"
CONF_ENABLE_MODE_APPLY = "enable_mode_apply"
CONF_ENABLE_SLIDER_SYNC = "enable_slider_sync"
CONF_ENABLE_PRESENCE = "enable_presence"
CONF_ENABLE_AWAY_TARGET = "enable_away_target"
CONF_ENABLE_MASTER = "enable_master"
CONF_ENABLE_WINDOWS = "enable_windows"
CONF_TRV_DANFOSS_ECO_SEQUENCE = "trv_danfoss_eco_sequence_commands"
CONF_APPLY_INTERVAL = "apply_interval"
CONF_MASTER_SETTLE_SECONDS = "master_settle_seconds"
CONF_MAX_RUNTIME_HOURS = "max_runtime_hours"
CONF_NOTIFY_RUNTIME_WARNING = "notify_runtime_warning"
CONF_VERIFY_SECONDS = "verify_seconds"
CONF_VERIFY_RETRIES = "verify_retries"
CONF_BATTERY_CHECK_HOUR = "battery_check_hour"
CONF_BATTERY_CHECK_MINUTE = "battery_check_minute"
CONF_WINDOW_CONTACT_SECONDS = "window_contact_seconds"
CONF_WINDOW_DROP_DEGREES = "window_drop_degrees"
CONF_WINDOW_DROP_MINUTES = "window_drop_minutes"
CONF_WINDOW_MIN_PAUSE_MINUTES = "window_min_pause_minutes"
CONF_WINDOW_MAX_PAUSE_MINUTES = "window_max_pause_minutes"

CONF_CREATE_DASHBOARD = "create_dashboard"
CONF_BETA_LABS = "beta_labs"
CONF_MIGRATE_BETA_TO_MAIN = "migrate_beta_to_main"
CONF_DASHBOARD_TITLE = "dashboard_title"
CONF_DASHBOARD_STYLE = "dashboard_style"
CONF_LANGUAGE = "language"
CONF_REGENERATE_DASHBOARD = "regenerate_dashboard"
CONF_SCHEDULER_TYPE = "scheduler_type"
CONF_SCHEDULE_ENTITY = "schedule_entity"
CONF_SCHEDULE_ENABLED = "schedule_enabled"
CONF_SCHEDULE_ACTION = "schedule_action"
CONF_THERMOSYNC_ENABLED = "thermosync_enabled"
CONF_THERMOSYNC_WEATHER = "thermosync_weather"
CONF_THERMOSYNC_OUTDOOR_SENSOR = "thermosync_outdoor_sensor"
CONF_THERMOSYNC_ROOMS = "thermosync_rooms"
CONF_THERMOSYNC_NOTIFY = "thermosync_notify"
CONF_THERMOSYNC_NOTIFY_ENABLED = "thermosync_notify_enabled"

STYLE_AUTO = "auto"
STYLE_ENHANCED = "enhanced"
STYLE_STANDARD = "standard"

LANGUAGE_EN = "en"
LANGUAGE_PT = "pt"

SCHEDULER_CARD = "scheduler_card"
SCHEDULER_ENTITY = "schedule_entity"
SCHEDULE_ACTION_MODE = "mode"
SCHEDULE_ACTION_HEATING = "heating"

BOILER_EXISTING = "existing"
BOILER_CREATE = "create"

MODE_ECO = "eco"
MODE_COMFORT = "comfort"
MODE_MANUAL = "manual"

DEFAULT_NAME = "Aquecimento"
DEFAULT_COMFORT = 20.0
DEFAULT_ECO = 17.0
DEFAULT_AWAY = 15.0
DEFAULT_COLD_TOLERANCE = 0.4
DEFAULT_HOT_TOLERANCE = 0.0
PUMP_OVERRUN_OFFSET = 0.1
DEFAULT_MIN_CYCLE = 5
DEFAULT_AWAY_DELAY = 30
DEFAULT_BATTERY_THRESHOLD = 20
DEFAULT_BATTERY_CHECK_HOUR = 9
DEFAULT_BATTERY_CHECK_MINUTE = 0
DEFAULT_MAX_RUNTIME_HOURS = 0.0
DEFAULT_BOILER_TARGET = 20.0
DEFAULT_BOOST_HOURS = 1.0
DEFAULT_BOOST_TEMPERATURE = 23.0
DEFAULT_EMERGENCY_HOURS = 2.0
EMERGENCY_MAX_ATTEMPTS = 5
EMERGENCY_LOCK_MINUTES = 5

MIN_TEMP = 5.0
MAX_TEMP = 30.0
TEMP_STEP = 0.5

DASHBOARD_URL = "aquecimento-ninjas"
DASHBOARD_ID = "aquecimento_ninjas"
BETA_DASHBOARD_URL = "aquecimento-ninjas-beta"
BETA_DASHBOARD_ID = "aquecimento_ninjas_beta"
THERMOSYNC_DASHBOARD_URL = "thermosync"
THERMOSYNC_DASHBOARD_ID = "thermosync"

APPLY_INTERVAL_MINUTES = 30
SUPPRESS_SECONDS = 10
MASTER_SETTLE_SECONDS = 5
TRV_GROUP_COMMAND_INTERVAL_SECONDS = 30
RUNTIME_WARNING_MINUTES = 10

# Verified commands: check the thermostat accepted it, resend otherwise.
VERIFY_SECONDS = 90
MAX_RETRIES = 3

# Windows: contact debounce, and open window detected from a fast temperature drop.
WINDOW_CONTACT_SECONDS = 10
WINDOW_DROP_DEGREES = 1.0
WINDOW_DROP_MINUTES = 5
WINDOW_MIN_PAUSE_MINUTES = 15
WINDOW_MAX_PAUSE_MINUTES = 60

# Diagnostics
SENSOR_STALE_HOURS = 3
SLOW_SENSOR_STALE_HOURS = 8
NOT_HEATING_DELTA = 1.0
NOT_HEATING_HOURS = 2

SIGNAL_TEMPERATURES = f"{DOMAIN}_temperatures"
SIGNAL_STATS = f"{DOMAIN}_stats"
SIGNAL_BOOST = f"{DOMAIN}_boost"
SIGNAL_EMERGENCY = f"{DOMAIN}_emergency"
SIGNAL_DIAGNOSTICS = f"{DOMAIN}_diagnostics"
