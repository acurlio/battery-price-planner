"""Names shared by the whole integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "battery_price_planner"
SLOT: Final = timedelta(minutes=15)
HORIZON: Final = timedelta(hours=48)

TOKEN: Final = "token"
SERVER: Final = "server"
SERIAL: Final = "serial"
DEVICE_TYPE: Final = "device_type"

CAPACITY: Final = "capacity_kwh"
CHARGE_KW: Final = "max_charge_kw"
DISCHARGE_KW: Final = "max_discharge_kw"
MIN_SOC: Final = "min_soc"
EFFICIENCY: Final = "round_trip_efficiency"
WEAR: Final = "wear_per_kwh"
GRID_CHARGE: Final = "allow_grid_charge"
BATTERY_EXPORT: Final = "allow_battery_export"
ALLOW_CONTROL: Final = "allow_control"

PRICE_SOURCE: Final = "price_source"  # "sensor", "fixed" or "integration".
PRICE_SENSORS: Final = "price_sensors"
PRICE_INTEGRATION: Final = "price_integration"
PRICE_PERIOD: Final = "price_period"  # What the contract settles by: "quarter" or "hour".
BUY_FACTOR: Final = "buy_factor"
BUY_OFFSET: Final = "buy_offset"
DAY_PRICE: Final = "day_price"
NIGHT_PRICE: Final = "night_price"
NIGHT_START: Final = "night_start"
NIGHT_END: Final = "night_end"
WEEKEND_NIGHT: Final = "weekend_is_night"

EXPORT_MODE: Final = "export_mode"
EXPORT_PRICE: Final = "export_price"
EXPORT_SENSORS: Final = "export_sensors"
EXPORT_FACTOR: Final = "export_factor"
EXPORT_OFFSET: Final = "export_offset"

LOAD_SENSOR: Final = "load_sensor"
DAILY_USE: Final = "daily_use_kwh"
SOLAR: Final = "solar_forecasts"
