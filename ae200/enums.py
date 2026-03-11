"""Enumerations for Mitsubishi AE-200 HVAC attributes."""

from enum import Enum

__all__ = [
    "DriveMode",
    "OperatingMode",
    "FanSpeed",
    "AirDirection",
    "ZoneType",
]


class DriveMode(str, Enum):
    """Unit on/off state."""

    ON = "ON"
    OFF = "OFF"


class OperatingMode(str, Enum):
    """HVAC operating mode.

    IC (indoor unit) modes: HEAT, COOL, AUTO, FAN, DRY, SETBACK.
    LC (Lossnay/ERV) modes: HEAT_RECOVERY, LC_AUTO, BYPASS.
    """

    HEAT = "HEAT"
    COOL = "COOL"
    AUTO = "AUTO"
    AUTO_HEAT = "AUTOHEAT"
    AUTO_COOL = "AUTOCOOL"
    FAN = "FAN"
    DRY = "DRY"
    SETBACK = "SETBACK"
    SETBACK_HEAT = "SETBACKHEAT"
    SETBACK_COOL = "SETBACKCOOL"
    HEAT_RECOVERY = "HEATRECOVERY"
    LC_AUTO = "LC_AUTO"
    BYPASS = "BYPASS"


class FanSpeed(str, Enum):
    """Fan speed settings."""

    LOW = "LOW"
    MID1 = "MID1"
    MID2 = "MID2"
    HIGH = "HIGH"


class AirDirection(str, Enum):
    """Vane / air direction position."""

    SWING = "SWING"
    HORIZONTAL = "HORIZONTAL"
    MID1 = "MID1"
    MID2 = "MID2"
    VERTICAL = "VERTICAL"


class ZoneType(str, Enum):
    """Unit type as reported by the M-NET bus.

    IC — Indoor unit (air conditioner / heat pump)
    LC — Lossnay / energy recovery ventilator
    DC — DDC (direct digital controller) / heat recovery unit
    """

    IC = "IC"
    LC = "LC"
    DC = "DC"
