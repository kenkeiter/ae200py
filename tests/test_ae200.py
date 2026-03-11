"""Tests for the ae200 package (no live AE-200 required)."""

import asyncio
import xml.etree.ElementTree as ET

import pytest

from ae200.enums import (
    AirDirection,
    DriveMode,
    FanSpeed,
    IndoorMode,
    LossnayMode,
    ZoneType,
)
from ae200.password import decrypt, encrypt, make_password_key
from ae200.protocol import (
    build_get_request,
    build_set_request,
    mnet_set,
    mnet_wildcard,
    parse_packet,
)
from ae200.zone import DdcZone, IndoorZone, LossnayZone, Zone


# ── helpers ─────────────────────────────────────────────────────────────

_DEFAULT_IC_CAPS = {
    "AutoModeSW": "ENABLE",
    "AutoModeSWEx": "TWO_SETPOINT",
    "DryModeSW": "ENABLE",
    "FanModeSW": "ENABLE",
    "SetbackModeSW": "ENABLE",
    "FanSpeedSW": "4STAGES",
    "AirDirectionSW": "ENABLE",
    "SwingSW": "ENABLE",
    "VentilationSW": "DISABLE",
    "TempRange1Low1": "19",
    "TempRange1High1": "30",
    "TempRange1Low2": "19",
    "TempRange1High2": "28",
    "TempRange1Low3": "17",
    "TempRange1High3": "28",
    "Deadband": "2.5",
}

_DEFAULT_IC_STATE = {
    "Drive": "ON",
    "Mode": "HEAT",
    "SetTemp": "25",
    "SetTemp1": "24.0",
    "SetTemp2": "21.5",
    "InletTemp": "22.0",
    "FanSpeed": "HIGH",
    "AirDirection": "SWING",
    "FilterSign": "OFF",
    "ErrorSign": "OFF",
    "RemoCon": "PERMIT",
    "VentiDrive": "OFF",
}

_DEFAULT_LC_CAPS = {
    "FanSpeedSW": "2STAGES",
    "HeatRecoverySW": "ENABLE",
    "LcAutoSW": "ENABLE",
    "BypassSW": "ENABLE",
}

_DEFAULT_LC_STATE = {
    "Drive": "ON",
    "Mode": "HEATRECOVERY",
    "InletTemp": "20.0",
    "FanSpeed": "LOW",
    "FilterSign": "OFF",
    "ErrorSign": "OFF",
    "RemoCon": "PERMIT",
}

_DEFAULT_DC_CAPS: dict[str, str] = {}

_DEFAULT_DC_STATE = {
    "Drive": "ON",
    "InletTemp": "18.0",
    "FilterSign": "OFF",
    "ErrorSign": "OFF",
    "RemoCon": "PERMIT",
}


def _make_indoor_zone(
    caps: dict | None = None,
    state: dict | None = None,
    group: int = 1,
    name: str = "Test Zone",
    address: int = 1,
) -> IndoorZone:
    return IndoorZone(
        client=None,  # type: ignore[arg-type]
        group=group,
        name=name,
        zone_type=ZoneType.IC,
        address=address,
        caps=caps if caps is not None else _DEFAULT_IC_CAPS,
        state=state if state is not None else _DEFAULT_IC_STATE,
    )


def _make_lossnay_zone(
    caps: dict | None = None,
    state: dict | None = None,
    group: int = 1,
    name: str = "Test Zone",
    address: int = 1,
) -> LossnayZone:
    return LossnayZone(
        client=None,  # type: ignore[arg-type]
        group=group,
        name=name,
        zone_type=ZoneType.LC,
        address=address,
        caps=caps if caps is not None else _DEFAULT_LC_CAPS,
        state=state if state is not None else _DEFAULT_LC_STATE,
    )


def _make_ddc_zone(
    state: dict | None = None,
    group: int = 1,
    name: str = "Test Zone",
    address: int = 1,
) -> DdcZone:
    return DdcZone(
        client=None,  # type: ignore[arg-type]
        group=group,
        name=name,
        zone_type=ZoneType.DC,
        address=address,
        caps=_DEFAULT_DC_CAPS,
        state=state if state is not None else _DEFAULT_DC_STATE,
    )


# ── password tests ──────────────────────────────────────────────────────


class TestPassword:
    def test_known_capture(self):
        assert decrypt("xjfmemhgjkjfdb", "19401") == "ad04864133"

    def test_round_trip(self):
        for pw in ["adm", "admin", "test123", "Ad04864133", "xYz789"]:
            for _ in range(20):
                key = make_password_key()
                assert decrypt(encrypt(pw, key), key) == pw

    def test_key_format(self):
        for _ in range(100):
            key = make_password_key()
            assert len(key) == 5
            assert key.isdigit()
            assert int(key[-1]) in (1, 2, 3, 4)

    def test_different_keys_different_ciphertext(self):
        ct1 = encrypt("admin", "12341")
        ct2 = encrypt("admin", "56782")
        assert ct1 != ct2


# ── protocol tests ──────────────────────────────────────────────────────


class TestProtocol:
    def test_build_get_request(self):
        xml = build_get_request('<SystemData MnetStatus="*" />')
        assert "<Command>getRequest</Command>" in xml
        assert 'MnetStatus="*"' in xml

    def test_build_set_request(self):
        xml = build_set_request(mnet_set(16, Drive="OFF"))
        assert "<Command>setRequest</Command>" in xml
        assert 'Group="16"' in xml
        assert 'Drive="OFF"' in xml

    def test_build_with_servlet(self):
        xml = build_get_request("<Test />", servlet="/servlet/Foo")
        assert xml.startswith("POST /servlet/Foo HTTP/1.1")

    def test_mnet_wildcard(self):
        frag = mnet_wildcard(["Drive", "Mode"], group=5)
        assert 'Group="5"' in frag
        assert 'Drive="*"' in frag
        assert 'Mode="*"' in frag

    def test_parse_get_response(self):
        raw = (
            '<?xml version="1.0" encoding="UTF-8"?>\r\n'
            "<Packet>\r\n"
            "  <Command>getResponse</Command>\r\n"
            "  <DatabaseManager>\r\n"
            '    <SystemData MnetStatus="NORMAL" />\r\n'
            "  </DatabaseManager>\r\n"
            "</Packet>"
        )
        cmd, db = parse_packet(raw)
        assert cmd == "getResponse"
        sd = db.find("SystemData")
        assert sd is not None
        assert sd.get("MnetStatus") == "NORMAL"

    def test_parse_notify(self):
        raw = (
            '<?xml version="1.0" encoding="UTF-8"?>\r\n'
            "<Packet>\r\n"
            "  <Command>notifyRequest</Command>\r\n"
            "  <DatabaseManager>\r\n"
            '    <Mnet Group="4" InletTemp="20.5" />\r\n'
            '    <Mnet Group="7" InletTemp="24.5" />\r\n'
            "  </DatabaseManager>\r\n"
            "</Packet>"
        )
        cmd, db = parse_packet(raw)
        assert cmd == "notifyRequest"
        mnets = db.findall("Mnet")
        assert len(mnets) == 2
        assert mnets[0].get("InletTemp") == "20.5"

    def test_parse_with_http_framing(self):
        raw = (
            "POST /servlet/AdvancedWebServlet HTTP/1.1\r\n\r\n"
            '<?xml version="1.0" encoding="UTF-8"?>\r\n'
            "<Packet>\r\n"
            "  <Command>getResponse</Command>\r\n"
            "  <DatabaseManager>\r\n"
            '    <SystemData Model="AE-200A" />\r\n'
            "  </DatabaseManager>\r\n"
            "</Packet>"
        )
        cmd, db = parse_packet(raw)
        assert cmd == "getResponse"
        assert db.find("SystemData").get("Model") == "AE-200A"


# ── enum tests ──────────────────────────────────────────────────────────


class TestIndoorModeSettable:
    def test_settable_modes(self):
        for mode in (
            IndoorMode.HEAT,
            IndoorMode.COOL,
            IndoorMode.AUTO,
            IndoorMode.FAN,
            IndoorMode.DRY,
            IndoorMode.SETBACK,
        ):
            assert mode.is_settable is True

    def test_read_only_modes(self):
        for mode in (
            IndoorMode.AUTO_HEAT,
            IndoorMode.AUTO_COOL,
            IndoorMode.SETBACK_HEAT,
            IndoorMode.SETBACK_COOL,
        ):
            assert mode.is_settable is False


# ── zone property tests ────────────────────────────────────────────────


class TestZoneProperties:
    def test_identity(self):
        z = _make_indoor_zone(group=5, name="Room 205")
        assert z.group == 5
        assert z.name == "Room 205"
        assert z.zone_type == ZoneType.IC

    def test_base_state(self):
        z = _make_indoor_zone()
        assert z.drive == DriveMode.ON
        assert z.zone_temperature == 22.0
        assert z.filter_sign is False
        assert z.error is False
        assert z.remote_prohibited is False

    def test_indoor_state(self):
        z = _make_indoor_zone()
        assert z.mode == IndoorMode.HEAT
        assert z.setpoint == 25.0
        assert z.setpoint_heating == 24.0
        assert z.setpoint_cooling == 21.5
        assert z.fan_speed == FanSpeed.HIGH
        assert z.air_direction == AirDirection.SWING
        assert z.ventilation is False

    def test_indoor_capabilities(self):
        z = _make_indoor_zone()
        assert z.supports_auto is True
        assert z.supports_dry is True
        assert z.supports_fan_mode is True
        assert z.supports_setback is True
        assert z.supports_swing is True
        assert z.supports_air_direction is True
        assert z.supports_ventilation is False
        assert z.fan_speed_steps == 4
        assert z.temperature_range_cooling == (19.0, 30.0)
        assert z.temperature_range_heating == (19.0, 28.0)
        assert z.deadband == 2.5

    def test_lossnay_state(self):
        z = _make_lossnay_zone()
        assert z.mode == LossnayMode.HEAT_RECOVERY
        assert z.fan_speed == FanSpeed.LOW
        assert z.fan_speed_steps == 2
        assert z.vent_mode is None

    def test_lossnay_vent_mode(self):
        z = _make_lossnay_zone(state={**_DEFAULT_LC_STATE, "VentMode": "BYPASS"})
        assert z.vent_mode == LossnayMode.BYPASS

    def test_ddc_state(self):
        z = _make_ddc_zone()
        assert z.drive == DriveMode.ON
        assert z.zone_temperature == 18.0
        assert z.filter_sign is False
        assert z.error is False

    def test_update(self):
        z = _make_indoor_zone()
        assert z.zone_temperature == 22.0
        z._update({"InletTemp": "23.5"})
        assert z.zone_temperature == 23.5

    def test_indoor_repr(self):
        z = _make_indoor_zone(group=1, name="Room 204")
        r = repr(z)
        assert "IndoorZone" in r
        assert "Room 204" in r
        assert "HEAT" in r

    def test_lossnay_repr(self):
        z = _make_lossnay_zone(group=2, name="ERV 1")
        r = repr(z)
        assert "LossnayZone" in r
        assert "ERV 1" in r

    def test_ddc_repr(self):
        z = _make_ddc_zone(group=3, name="DDC 1")
        r = repr(z)
        assert "DdcZone" in r
        assert "DDC 1" in r

    def test_none_for_empty_values(self):
        z = _make_indoor_zone(state={"SetTemp1": "", "InletTemp": ""})
        assert z.setpoint_heating is None
        assert z.zone_temperature is None

    def test_isinstance_hierarchy(self):
        ic = _make_indoor_zone()
        lc = _make_lossnay_zone()
        dc = _make_ddc_zone()
        assert isinstance(ic, Zone)
        assert isinstance(ic, IndoorZone)
        assert isinstance(lc, Zone)
        assert isinstance(lc, LossnayZone)
        assert isinstance(dc, Zone)
        assert isinstance(dc, DdcZone)
        assert not isinstance(ic, LossnayZone)
        assert not isinstance(lc, IndoorZone)
        assert not isinstance(dc, IndoorZone)


# ── indoor zone validation tests ──────────────────────────────────────


class TestIndoorZoneValidation:
    # ── mode ────────────────────────────────────────────────────────────

    def test_valid_modes(self):
        z = _make_indoor_zone()
        for mode in (
            IndoorMode.HEAT,
            IndoorMode.COOL,
            IndoorMode.AUTO,
            IndoorMode.FAN,
            IndoorMode.DRY,
            IndoorMode.SETBACK,
        ):
            z.validate_mode(mode)  # should not raise

    def test_rejects_read_only_modes(self):
        z = _make_indoor_zone()
        for mode in (
            IndoorMode.AUTO_HEAT,
            IndoorMode.AUTO_COOL,
            IndoorMode.SETBACK_HEAT,
            IndoorMode.SETBACK_COOL,
        ):
            with pytest.raises(ValueError, match="read-only sub-mode"):
                z.validate_mode(mode)

    def test_rejects_disabled_mode(self):
        z = _make_indoor_zone(caps={
            "AutoModeSW": "DISABLE",
            "DryModeSW": "DISABLE",
            "FanModeSW": "ENABLE",
            "SetbackModeSW": "ENABLE",
        })
        with pytest.raises(ValueError, match="not enabled"):
            z.validate_mode(IndoorMode.AUTO)
        with pytest.raises(ValueError, match="not enabled"):
            z.validate_mode(IndoorMode.DRY)
        # HEAT/COOL always available.
        z.validate_mode(IndoorMode.HEAT)
        z.validate_mode(IndoorMode.COOL)

    # ── fan speed ───────────────────────────────────────────────────────

    def test_fan_speed_4stages(self):
        z = _make_indoor_zone(caps={"FanSpeedSW": "4STAGES"})
        for speed in FanSpeed:
            z.validate_fan_speed(speed)

    def test_fan_speed_2stages(self):
        z = _make_indoor_zone(caps={"FanSpeedSW": "2STAGES"})
        z.validate_fan_speed(FanSpeed.LOW)
        z.validate_fan_speed(FanSpeed.HIGH)
        with pytest.raises(ValueError, match="not available"):
            z.validate_fan_speed(FanSpeed.MID1)
        with pytest.raises(ValueError, match="not available"):
            z.validate_fan_speed(FanSpeed.MID2)

    def test_fan_speed_disabled(self):
        z = _make_indoor_zone(caps={"FanSpeedSW": "DISABLE"})
        with pytest.raises(ValueError, match="disabled"):
            z.validate_fan_speed(FanSpeed.HIGH)

    # ── air direction ───────────────────────────────────────────────────

    def test_air_direction_valid(self):
        z = _make_indoor_zone()
        z.validate_air_direction(AirDirection.HORIZONTAL)
        z.validate_air_direction(AirDirection.SWING)

    def test_air_direction_disabled(self):
        z = _make_indoor_zone(caps={"AirDirectionSW": "DISABLE"})
        with pytest.raises(ValueError, match="disabled"):
            z.validate_air_direction(AirDirection.HORIZONTAL)

    def test_swing_rejected_when_unsupported(self):
        z = _make_indoor_zone(caps={
            "AirDirectionSW": "ENABLE",
            "SwingSW": "DISABLE",
        })
        z.validate_air_direction(AirDirection.HORIZONTAL)  # OK
        with pytest.raises(ValueError, match="Swing"):
            z.validate_air_direction(AirDirection.SWING)

    # ── temperature ─────────────────────────────────────────────────────

    def test_temperature_valid(self):
        z = _make_indoor_zone()
        z.validate_temperature(heating_c=24.0, cooling_c=25.0)

    def test_temperature_out_of_range(self):
        z = _make_indoor_zone()
        with pytest.raises(ValueError, match="outside the valid range"):
            z.validate_temperature(heating_c=35.0)
        with pytest.raises(ValueError, match="outside the valid range"):
            z.validate_temperature(cooling_c=5.0)

    # ── ventilation ─────────────────────────────────────────────────────

    def test_ventilation_supported(self):
        z = _make_indoor_zone(caps={"VentilationSW": "ENABLE"})
        z.validate_ventilation()

    def test_ventilation_not_supported(self):
        z = _make_indoor_zone(caps={"VentilationSW": "DISABLE"})
        with pytest.raises(ValueError, match="not available"):
            z.validate_ventilation()


# ── lossnay zone validation tests ──────────────────────────────────────


class TestLossnayZoneValidation:
    def test_valid_modes(self):
        z = _make_lossnay_zone()
        for mode in (
            LossnayMode.HEAT_RECOVERY,
            LossnayMode.LC_AUTO,
            LossnayMode.BYPASS,
        ):
            z.validate_mode(mode)

    def test_rejects_disabled_mode(self):
        z = _make_lossnay_zone(caps={
            "HeatRecoverySW": "ENABLE",
            "LcAutoSW": "ENABLE",
            "BypassSW": "DISABLE",
        })
        with pytest.raises(ValueError, match="not enabled"):
            z.validate_mode(LossnayMode.BYPASS)

    def test_fan_speed_valid(self):
        z = _make_lossnay_zone()
        z.validate_fan_speed(FanSpeed.LOW)
        z.validate_fan_speed(FanSpeed.HIGH)

    def test_fan_speed_rejects_unavailable(self):
        z = _make_lossnay_zone(caps={
            **_DEFAULT_LC_CAPS,
            "FanSpeedSW": "2STAGES",
        })
        with pytest.raises(ValueError, match="not available"):
            z.validate_fan_speed(FanSpeed.MID1)
