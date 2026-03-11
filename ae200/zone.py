"""Zone (group) state container for the AE-200.

Each :class:`Zone` represents a single HVAC group on the M-NET bus.  Its
properties reflect the latest known state, updated in real time from
server-pushed notifications.  Control is performed through
:meth:`AE200.update` (or the convenience methods here, which delegate
to it).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .enums import (
    AirDirection,
    DriveMode,
    FanSpeed,
    OperatingMode,
    ZoneType,
)

if TYPE_CHECKING:
    from .client import AE200

__all__ = ["Zone"]

# ── Mode validation tables ──────────────────────────────────────────────

# IC modes: key -> capability flag (None = always available).
_IC_MODE_CAPS: dict[OperatingMode, str | None] = {
    OperatingMode.HEAT: None,
    OperatingMode.COOL: None,
    OperatingMode.AUTO: "AutoModeSW",
    OperatingMode.FAN: "FanModeSW",
    OperatingMode.DRY: "DryModeSW",
    OperatingMode.SETBACK: "SetbackModeSW",
}

# LC modes: key -> capability flag.
_LC_MODE_CAPS: dict[OperatingMode, str] = {
    OperatingMode.HEAT_RECOVERY: "HeatRecoverySW",
    OperatingMode.LC_AUTO: "LcAutoSW",
    OperatingMode.BYPASS: "BypassSW",
}

# Fan speeds available for each FanSpeedSW value.
_FAN_SPEED_STAGES: dict[str, set[FanSpeed]] = {
    "2STAGES": {FanSpeed.LOW, FanSpeed.HIGH},
    "3STAGES": {FanSpeed.LOW, FanSpeed.MID2, FanSpeed.HIGH},
    "4STAGES": {FanSpeed.LOW, FanSpeed.MID1, FanSpeed.MID2, FanSpeed.HIGH},
}


# ── Helpers ─────────────────────────────────────────────────────────────


def _float_or_none(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _flag(val: str | None) -> bool:
    return val == "ON"


def _enabled(val: str | None) -> bool:
    return val == "ENABLE"


# ── Zone ────────────────────────────────────────────────────────────────


class Zone:
    """A single HVAC zone (group) on the AE-200.

    Construct via :meth:`AE200.connect`; do not instantiate directly.
    """

    __slots__ = (
        "_client",
        "_group",
        "_name",
        "_zone_type",
        "_address",
        "_caps",
        "_state",
    )

    def __init__(
        self,
        client: AE200,
        group: int,
        name: str,
        zone_type: ZoneType,
        address: int,
        caps: dict[str, str],
        state: dict[str, str],
    ) -> None:
        self._client = client
        self._group = group
        self._name = name
        self._zone_type = zone_type
        self._address = address
        self._caps: dict[str, str] = dict(caps)
        self._state: dict[str, str] = dict(state)

    # ── internal ────────────────────────────────────────────────────────

    def _update(self, attrs: dict[str, str]) -> None:
        """Merge notification / response attributes into live state."""
        self._state.update(attrs)

    # ── identity (read-only) ────────────────────────────────────────────

    @property
    def group(self) -> int:
        """Group number (1-based)."""
        return self._group

    @property
    def name(self) -> str:
        """Human-readable zone name, e.g. ``'FC1-1 ROOM 204'``."""
        return self._name

    @property
    def zone_type(self) -> ZoneType:
        """``IC``, ``LC``, or ``DC``."""
        return self._zone_type

    @property
    def address(self) -> int:
        """Physical M-NET bus address."""
        return self._address

    # ── live state ──────────────────────────────────────────────────────

    @property
    def drive(self) -> DriveMode:
        return DriveMode(self._state.get("Drive", "OFF"))

    @property
    def mode(self) -> OperatingMode:
        return OperatingMode(self._state.get("Mode", "FAN"))

    @property
    def vent_mode(self) -> OperatingMode | None:
        """Effective ventilation mode (LC units). ``None`` for IC/DC."""
        v = self._state.get("VentMode")
        return OperatingMode(v) if v else None

    @property
    def setpoint(self) -> float | None:
        """Legacy single setpoint (``SetTemp``)."""
        return _float_or_none(self._state.get("SetTemp"))

    @property
    def setpoint_heating(self) -> float | None:
        """Heating setpoint (``SetTemp1``)."""
        return _float_or_none(self._state.get("SetTemp1"))

    @property
    def setpoint_cooling(self) -> float | None:
        """Cooling setpoint (``SetTemp2``)."""
        return _float_or_none(self._state.get("SetTemp2"))

    @property
    def zone_temperature(self) -> float | None:
        """Current room / inlet temperature."""
        return _float_or_none(self._state.get("InletTemp"))

    @property
    def fan_speed(self) -> FanSpeed | None:
        v = self._state.get("FanSpeed")
        try:
            return FanSpeed(v) if v else None
        except ValueError:
            return None

    @property
    def air_direction(self) -> AirDirection | None:
        v = self._state.get("AirDirection")
        try:
            return AirDirection(v) if v else None
        except ValueError:
            return None

    @property
    def ventilation(self) -> bool:
        """``True`` if VentiDrive is ON."""
        return self._state.get("VentiDrive") == "ON"

    @property
    def filter_sign(self) -> bool:
        """``True`` if filter maintenance is needed."""
        return _flag(self._state.get("FilterSign"))

    @property
    def error(self) -> bool:
        """``True`` if an error is present (``ErrorSign=ON``)."""
        return _flag(self._state.get("ErrorSign"))

    @property
    def remote_prohibited(self) -> bool:
        """``True`` if the wired remote is prohibited."""
        return self._state.get("RemoCon") == "PROHIBIT"

    # ── capabilities ────────────────────────────────────────────────────

    @property
    def supports_auto(self) -> bool:
        return _enabled(self._caps.get("AutoModeSW"))

    @property
    def supports_dry(self) -> bool:
        return _enabled(self._caps.get("DryModeSW"))

    @property
    def supports_fan_mode(self) -> bool:
        return _enabled(self._caps.get("FanModeSW"))

    @property
    def supports_setback(self) -> bool:
        return _enabled(self._caps.get("SetbackModeSW"))

    @property
    def supports_swing(self) -> bool:
        return _enabled(self._caps.get("SwingSW"))

    @property
    def supports_air_direction(self) -> bool:
        return _enabled(self._caps.get("AirDirectionSW"))

    @property
    def supports_ventilation(self) -> bool:
        """True for IC units wired to a Lossnay (VentilationSW=ENABLE)."""
        return _enabled(self._caps.get("VentilationSW"))

    @property
    def fan_speed_steps(self) -> int:
        """Number of discrete fan speed stages (e.g. 2, 3, 4)."""
        sw = self._caps.get("FanSpeedSW", "")
        for n in (2, 3, 4):
            if sw == f"{n}STAGES":
                return n
        return 0

    @property
    def temperature_range_cooling(self) -> tuple[float, float] | None:
        lo = _float_or_none(self._caps.get("TempRange1Low1"))
        hi = _float_or_none(self._caps.get("TempRange1High1"))
        return (lo, hi) if lo is not None and hi is not None else None

    @property
    def temperature_range_heating(self) -> tuple[float, float] | None:
        lo = _float_or_none(self._caps.get("TempRange1Low2"))
        hi = _float_or_none(self._caps.get("TempRange1High2"))
        return (lo, hi) if lo is not None and hi is not None else None

    @property
    def temperature_range_auto(self) -> tuple[float, float] | None:
        lo = _float_or_none(self._caps.get("TempRange1Low3"))
        hi = _float_or_none(self._caps.get("TempRange1High3"))
        return (lo, hi) if lo is not None and hi is not None else None

    @property
    def deadband(self) -> float | None:
        return _float_or_none(self._caps.get("Deadband"))

    # ── validation ──────────────────────────────────────────────────────

    def validate_mode(self, mode: OperatingMode) -> None:
        """Raise :class:`ValueError` if *mode* is invalid for this zone."""
        zt = self._zone_type

        if zt == ZoneType.IC:
            if mode not in _IC_MODE_CAPS:
                valid = ", ".join(m.name for m in _IC_MODE_CAPS)
                raise ValueError(
                    f"{mode.name} is not valid for indoor units "
                    f"(valid: {valid})"
                )
            cap_key = _IC_MODE_CAPS[mode]
            if cap_key is not None and not _enabled(self._caps.get(cap_key)):
                raise ValueError(
                    f"{mode.name} is not enabled on '{self._name}' "
                    f"({cap_key}={self._caps.get(cap_key, 'n/a')})"
                )

        elif zt == ZoneType.LC:
            if mode not in _LC_MODE_CAPS:
                valid = ", ".join(m.name for m in _LC_MODE_CAPS)
                raise ValueError(
                    f"{mode.name} is not valid for Lossnay/ERV units "
                    f"(valid: {valid})"
                )
            cap_key = _LC_MODE_CAPS[mode]
            if not _enabled(self._caps.get(cap_key)):
                raise ValueError(
                    f"{mode.name} is not enabled on '{self._name}' "
                    f"({cap_key}={self._caps.get(cap_key, 'n/a')})"
                )

        elif zt == ZoneType.DC:
            raise ValueError(
                "Mode changes are not supported on DDC units "
                f"(ModeStatus={self._state.get('ModeStatus', 'n/a')})"
            )

    def validate_fan_speed(self, speed: FanSpeed) -> None:
        """Raise :class:`ValueError` if *speed* is invalid for this zone."""
        if self._zone_type == ZoneType.DC:
            raise ValueError("Fan speed control is not available on DDC units")
        sw = self._caps.get("FanSpeedSW", "DISABLE")
        if sw == "DISABLE":
            raise ValueError(f"Fan speed control is disabled on '{self._name}'")
        allowed = _FAN_SPEED_STAGES.get(sw)
        if allowed is not None and speed not in allowed:
            names = ", ".join(sorted(s.name for s in allowed))
            raise ValueError(
                f"{speed.name} is not available on '{self._name}' "
                f"({sw}; valid: {names})"
            )

    def validate_air_direction(self, direction: AirDirection) -> None:
        """Raise :class:`ValueError` if *direction* is invalid."""
        if self._zone_type != ZoneType.IC:
            raise ValueError(
                "Air direction control is only available on indoor units"
            )
        if not _enabled(self._caps.get("AirDirectionSW")):
            raise ValueError(
                f"Air direction control is disabled on '{self._name}'"
            )
        if direction == AirDirection.SWING and not self.supports_swing:
            raise ValueError(f"Swing is not supported on '{self._name}'")

    def validate_temperature(
        self,
        *,
        heating_c: float | None = None,
        cooling_c: float | None = None,
    ) -> None:
        """Raise :class:`ValueError` if setpoints are invalid."""
        if self._zone_type != ZoneType.IC:
            raise ValueError(
                "Temperature control is only available on indoor units"
            )
        if heating_c is not None:
            rng = self.temperature_range_heating
            if rng and not rng[0] <= heating_c <= rng[1]:
                raise ValueError(
                    f"Heating setpoint {heating_c} is outside the valid range "
                    f"{rng[0]}–{rng[1]} for '{self._name}'"
                )
        if cooling_c is not None:
            rng = self.temperature_range_cooling
            if rng and not rng[0] <= cooling_c <= rng[1]:
                raise ValueError(
                    f"Cooling setpoint {cooling_c} is outside the valid range "
                    f"{rng[0]}–{rng[1]} for '{self._name}'"
                )

    def validate_ventilation(self) -> None:
        """Raise :class:`ValueError` if ventilation control is invalid."""
        if self._zone_type != ZoneType.IC:
            raise ValueError(
                "Ventilation control (VentiDrive) is only available on "
                "indoor units wired to a Lossnay"
            )
        if not self.supports_ventilation:
            raise ValueError(
                f"Ventilation is not available on '{self._name}' "
                f"(VentilationSW={self._caps.get('VentilationSW', 'n/a')})"
            )

    # ── convenience control methods ─────────────────────────────────────

    async def turn_on(self) -> None:
        """Turn the unit on."""
        await self._client.update(self, drive=DriveMode.ON)

    async def turn_off(self) -> None:
        """Turn the unit off."""
        await self._client.update(self, drive=DriveMode.OFF)

    async def set_mode(self, mode: OperatingMode) -> None:
        """Change operating mode."""
        await self._client.update(self, mode=mode)

    async def set_temperature(
        self,
        *,
        heating_c: float | None = None,
        cooling_c: float | None = None,
    ) -> None:
        """Set one or both temperature setpoints (Celsius)."""
        await self._client.update(self, heating_c=heating_c, cooling_c=cooling_c)

    async def set_fan_speed(self, speed: FanSpeed) -> None:
        """Change fan speed."""
        await self._client.update(self, fan_speed=speed)

    async def set_air_direction(self, direction: AirDirection) -> None:
        """Change vane / air direction."""
        await self._client.update(self, air_direction=direction)

    async def set_ventilation(self, enabled: bool) -> None:
        """Enable or disable ventilation (VentiDrive)."""
        await self._client.update(self, ventilation=enabled)

    # ── dunder ──────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        temp = self.zone_temperature
        temp_str = f"{temp}" if temp is not None else "n/a"
        return (
            f"Zone(group={self._group}, name={self._name!r}, "
            f"type={self._zone_type.value}, drive={self.drive.value}, "
            f"mode={self.mode.value}, temp={temp_str})"
        )
