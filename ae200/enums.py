"""Enumerations for Mitsubishi AE-200 HVAC attributes."""

from enum import Enum

__all__ = [
    "DriveMode",
    "IndoorMode",
    "LossnayMode",
    "FanSpeed",
    "AirDirection",
    "ZoneType",
]


class DriveMode(str, Enum):
    """Unit on/off state."""

    ON = "ON"
    OFF = "OFF"


class IndoorMode(str, Enum):
    """Operating mode for indoor units (IC).

    ``AUTO_HEAT``, ``AUTO_COOL``, ``SETBACK_HEAT``, and ``SETBACK_COOL``
    are read-only effective sub-modes reported in state — they cannot be
    sent in a setRequest.  Use :attr:`is_settable` to check.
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

    @property
    def is_settable(self) -> bool:
        """True if this mode can be sent in a set request."""
        return self not in _INDOOR_READ_ONLY_MODES


_INDOOR_READ_ONLY_MODES = frozenset({
    IndoorMode.AUTO_HEAT,
    IndoorMode.AUTO_COOL,
    IndoorMode.SETBACK_HEAT,
    IndoorMode.SETBACK_COOL,
})


class LossnayMode(str, Enum):
    """Operating mode for Lossnay / energy recovery ventilator units (LC)."""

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
