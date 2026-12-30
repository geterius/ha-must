"""Constants for the MUST inverter integration."""

DOMAIN = "must"
MANUFACTURER = "Must Solar"
DEVICE_NAME = "MUST"

CONF_PORT = "port"
CONF_BAUDRATE = "baudrate"
CONF_DEVICE_ID = "device_id"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_TIMEOUT = "timeout"
CONF_RETRIES = "retries"

DEFAULT_BAUDRATE = 19200
DEFAULT_DEVICE_ID = 4
DEFAULT_SCAN_INTERVAL = 10  # seconds, live data
DEFAULT_TIMEOUT = 2.0
DEFAULT_RETRIES = 3

# How many scan intervals between reads of the slower blocks.
CHARGER_EVERY = 3  # ~30 s
SETTINGS_EVERY = 30  # ~5 min

# After a write the setting is read back, up to this many times.
VERIFY_ATTEMPTS = 3
VERIFY_DELAY = 1.0  # seconds before each read-back

# Entities turn unavailable only after the live block has failed this long.
STALE_AFTER = 60  # seconds
