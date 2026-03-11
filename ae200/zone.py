"""Zone (group) state containers for the AE-200.

Each zone represents a single HVAC group on the M-NET bus.  Subclasses
provide type-specific state, validation, and control:

- :class:`IndoorZone` — IC (modes, setpoints, fan, air direction, ventilation)
- :class:`LossnayZone` — LC (modes, fan)
- :class:`DdcZone` — DC (drive on/off only)

Control is performed through the zone's own ``update()`` method (or its
convenience wrappers), which delegates to the client's internal
``_send_zone_update``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .enums import (
    AirDirection,
    DriveMode,
    FanSpeed,
    IndoorMode,
    LossnayMode,
    ZoneType,
)

if TYPE_CHECKING:
    from .client import AE200

__all__ = ["Zone", "IndoorZone", "LossnayZone", "DdcZone"]

# ── Mode validation tables ──────────────────────────────────────────────

# IC settable modes: key -> capability flag (None = always available).
_IC_MODE_CAPS: dict[IndoorMode, str | None] = {
    IndoorMode.HEAT: None,
    IndoorMode.COOL: None,
    IndoorMode.AUTO: "AutoModeSW",
    IndoorMode.FAN: "FanModeSW",
    IndoorMode.DRY: "DryModeSW",
    IndoorMode.SETBACK: "SetbackModeSW",
}

# LC modes: key -> capability flag.
_LC_MODE_CAPS: dict[LossnayMode, str] = {
    LossnayMode.HEAT_RECOVERY: "HeatRecoverySW",
    LossnayMode.LC_AUTO: "LcAutoSW",
    LossnayMode.BYPASS: "BypassSW",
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


def _parse_fan_speed_steps(caps: dict[str, str]) -> int:
    sw = caps.get("FanSpeedSW", "")
    for n in (2, 3, 4):
        if sw == f"{n}STAGES":
            return n
    return 0


def _validate_fan_speed(name: str, caps: dict[str, str], speed: FanSpeed) -> None:
    sw = caps.get("FanSpeedSW", "DISABLE")
    if sw == "DISABLE":
        raise ValueError(f"Fan speed control is disabled on '{name}'")
    allowed = _FAN_SPEED_STAGES.get(sw)
    if allowed is not None and speed not in allowed:
        names = ", ".join(sorted(s.name for s in allowed))
        raise ValueError(
            f"{speed.name} is not available on '{name}' "
            f"({sw}; valid: {names})"
        )


# ── Base Zone ──────────────────────────────────────────────────────────


class Zone:
    """Base zone — shared identity, drive, temperature reading, error/filter status.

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

    # ── shared live state ───────────────────────────────────────────────

    @property
    def drive(self) -> DriveMode:
        return DriveMode(self._state.get("Drive", "OFF"))

    @property
    def zone_temperature(self) -> float | None:
        """Current room / inlet temperature."""
        return _float_or_none(self._state.get("InletTemp"))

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

    # ── shared control ──────────────────────────────────────────────────

    async def turn_on(self) -> None:
        """Turn the unit on."""
        await self._client._send_zone_update(
            self, {"Drive": DriveMode.ON.value}
        )

    async def turn_off(self) -> None:
        """Turn the unit off."""
        await self._client._send_zone_update(
            self, {"Drive": DriveMode.OFF.value}
        )

    # ── dunder ──────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        temp = self.zone_temperature
        temp_str = f"{temp}" if temp is not None else "n/a"
        return (
            f"{type(self).__name__}(group={self._group}, name={self._name!r}, "
            f"type={self._zone_type.value}, drive={self.drive.value}, "
            f"temp={temp_str})"
        )


# ── IndoorZone ──────────────────────────────────────────────────────────


class IndoorZone(Zone):
    """Indoor unit (IC) — modes, setpoints, fan, air direction, ventilation."""

    __slots__ = ()

    # ── live state ──────────────────────────────────────────────────────

    @property
    def mode(self) -> IndoorMode:
        return IndoorMode(self._state.get("Mode", "FAN"))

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
        return _parse_fan_speed_steps(self._caps)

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

    def validate_mode(self, mode: IndoorMode) -> None:
        """Raise :class:`ValueError` if *mode* is invalid for this zone."""
        if not mode.is_settable:
            raise ValueError(
                f"{mode.name} is a read-only sub-mode and cannot be set "
                f"directly"
            )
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

    def validate_fan_speed(self, speed: FanSpeed) -> None:
        """Raise :class:`ValueError` if *speed* is invalid for this zone."""
        _validate_fan_speed(self._name, self._caps, speed)

    def validate_air_direction(self, direction: AirDirection) -> None:
        """Raise :class:`ValueError` if *direction* is invalid."""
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
        if not self.supports_ventilation:
            raise ValueError(
                f"Ventilation is not available on '{self._name}' "
                f"(VentilationSW={self._caps.get('VentilationSW', 'n/a')})"
            )

    # ── control ─────────────────────────────────────────────────────────

    async def update(
        self,
        *,
        drive: DriveMode | None = None,
        mode: IndoorMode | None = None,
        heating_c: float | None = None,
        cooling_c: float | None = None,
        fan_speed: FanSpeed | None = None,
        air_direction: AirDirection | None = None,
        ventilation: bool | None = None,
    ) -> None:
        """Apply one or more changes to this indoor zone.

        All supplied parameters are sent as a single atomic setRequest.
        Parameters are validated against the zone's capabilities before
        the request is sent.

        Raises :class:`ValueError` on invalid parameters.
        """
        if mode is not None:
            self.validate_mode(mode)
        if fan_speed is not None:
            self.validate_fan_speed(fan_speed)
        if air_direction is not None:
            self.validate_air_direction(air_direction)
        if heating_c is not None or cooling_c is not None:
            self.validate_temperature(heating_c=heating_c, cooling_c=cooling_c)
        if ventilation is not None:
            self.validate_ventilation()

        attrs: dict[str, str] = {}
        if drive is not None:
            attrs["Drive"] = drive.value
        if mode is not None:
            attrs["Mode"] = mode.value
        if heating_c is not None:
            attrs["SetTemp1"] = f"{heating_c:.1f}"
        if cooling_c is not None:
            attrs["SetTemp2"] = f"{cooling_c:.1f}"
        if fan_speed is not None:
            attrs["FanSpeed"] = fan_speed.value
        if air_direction is not None:
            attrs["AirDirection"] = air_direction.value
        if ventilation is not None:
            attrs["VentiDrive"] = "ON" if ventilation else "OFF"

        if attrs:
            await self._client._send_zone_update(self, attrs)

    async def set_mode(self, mode: IndoorMode) -> None:
        """Change operating mode."""
        await self.update(mode=mode)

    async def set_temperature(
        self,
        *,
        heating_c: float | None = None,
        cooling_c: float | None = None,
    ) -> None:
        """Set one or both temperature setpoints (Celsius)."""
        await self.update(heating_c=heating_c, cooling_c=cooling_c)

    async def set_fan_speed(self, speed: FanSpeed) -> None:
        """Change fan speed."""
        await self.update(fan_speed=speed)

    async def set_air_direction(self, direction: AirDirection) -> None:
        """Change vane / air direction."""
        await self.update(air_direction=direction)

    async def set_ventilation(self, enabled: bool) -> None:
        """Enable or disable ventilation (VentiDrive)."""
        await self.update(ventilation=enabled)

    # ── dunder ──────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        temp = self.zone_temperature
        temp_str = f"{temp}" if temp is not None else "n/a"
        return (
            f"IndoorZone(group={self._group}, name={self._name!r}, "
            f"drive={self.drive.value}, mode={self.mode.value}, "
            f"temp={temp_str})"
        )


# ── LossnayZone ─────────────────────────────────────────────────────────


class LossnayZone(Zone):
    """Lossnay / energy recovery ventilator (LC) — modes, fan."""

    __slots__ = ()

    # ── live state ──────────────────────────────────────────────────────

    @property
    def mode(self) -> LossnayMode:
        return LossnayMode(self._state.get("Mode", "HEATRECOVERY"))

    @property
    def vent_mode(self) -> LossnayMode | None:
        """Effective ventilation mode. ``None`` if not reported."""
        v = self._state.get("VentMode")
        return LossnayMode(v) if v else None

    @property
    def fan_speed(self) -> FanSpeed | None:
        v = self._state.get("FanSpeed")
        try:
            return FanSpeed(v) if v else None
        except ValueError:
            return None

    @property
    def fan_speed_steps(self) -> int:
        """Number of discrete fan speed stages (e.g. 2, 3, 4)."""
        return _parse_fan_speed_steps(self._caps)

    # ── validation ──────────────────────────────────────────────────────

    def validate_mode(self, mode: LossnayMode) -> None:
        """Raise :class:`ValueError` if *mode* is invalid for this zone."""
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

    def validate_fan_speed(self, speed: FanSpeed) -> None:
        """Raise :class:`ValueError` if *speed* is invalid for this zone."""
        _validate_fan_speed(self._name, self._caps, speed)

    # ── control ─────────────────────────────────────────────────────────

    async def update(
        self,
        *,
        drive: DriveMode | None = None,
        mode: LossnayMode | None = None,
        fan_speed: FanSpeed | None = None,
    ) -> None:
        """Apply one or more changes to this Lossnay zone.

        Raises :class:`ValueError` on invalid parameters.
        """
        if mode is not None:
            self.validate_mode(mode)
        if fan_speed is not None:
            self.validate_fan_speed(fan_speed)

        attrs: dict[str, str] = {}
        if drive is not None:
            attrs["Drive"] = drive.value
        if mode is not None:
            attrs["Mode"] = mode.value
        if fan_speed is not None:
            attrs["FanSpeed"] = fan_speed.value

        if attrs:
            await self._client._send_zone_update(self, attrs)

    async def set_mode(self, mode: LossnayMode) -> None:
        """Change operating mode."""
        await self.update(mode=mode)

    async def set_fan_speed(self, speed: FanSpeed) -> None:
        """Change fan speed."""
        await self.update(fan_speed=speed)

    # ── dunder ──────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        temp = self.zone_temperature
        temp_str = f"{temp}" if temp is not None else "n/a"
        return (
            f"LossnayZone(group={self._group}, name={self._name!r}, "
            f"drive={self.drive.value}, mode={self.mode.value}, "
            f"temp={temp_str})"
        )


# ── DdcZone ─────────────────────────────────────────────────────────────


class DdcZone(Zone):
    """DDC / direct digital controller (DC) — drive on/off only."""

    __slots__ = ()

    def __repr__(self) -> str:
        temp = self.zone_temperature
        temp_str = f"{temp}" if temp is not None else "n/a"
        return (
            f"DdcZone(group={self._group}, name={self._name!r}, "
            f"drive={self.drive.value}, temp={temp_str})"
        )
