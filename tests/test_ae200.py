"""Tests for the ae200 package (no live AE-200 required)."""

import asyncio
import xml.etree.ElementTree as ET

import pytest

from ae200.enums import (
    AirDirection,
    DriveMode,
    FanSpeed,
    OperatingMode,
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
from ae200.zone import Zone


# ── helpers ─────────────────────────────────────────────────────────────

def _make_zone(
    zone_type: ZoneType = ZoneType.IC,
    caps: dict | None = None,
    state: dict | None = None,
    group: int = 1,
    name: str = "Test Zone",
    address: int = 1,
) -> Zone:
    """Build a Zone with no client (control methods will fail, but
    properties and validation work)."""
    default_ic_caps = {
        "AutoModeSW": "ENABLE",
        "AutoModeSWEx": "TWO_SETPOINT",
        "DryModeSW": "ENABLE",
        "FanModeSW": "ENABLE",
        "SetbackModeSW": "ENABLE",
        "FanSpeedSW": "4STAGES",
        "AirDirectionSW": "ENABLE",
        "SwingSW": "ENABLE",
        "VentilationSW": "DISABLE",
        "HeatRecoverySW": "DISABLE",
        "LcAutoSW": "DISABLE",
        "BypassSW": "DISABLE",
        "TempRange1Low1": "19",
        "TempRange1High1": "30",
        "TempRange1Low2": "19",
        "TempRange1High2": "28",
        "TempRange1Low3": "17",
        "TempRange1High3": "28",
        "Deadband": "2.5",
    }
    default_lc_caps = {
        "AutoModeSW": "DISABLE",
        "DryModeSW": "DISABLE",
        "FanModeSW": "ENABLE",
        "SetbackModeSW": "DISABLE",
        "FanSpeedSW": "2STAGES",
        "AirDirectionSW": "DISABLE",
        "SwingSW": "DISABLE",
        "VentilationSW": "DISABLE",
        "HeatRecoverySW": "ENABLE",
        "LcAutoSW": "ENABLE",
        "BypassSW": "ENABLE",
    }
    default_dc_caps = {
        "FanSpeedSW": "DISABLE",
        "AirDirectionSW": "DISABLE",
        "VentilationSW": "DISABLE",
    }

    if caps is None:
        if zone_type == ZoneType.IC:
            caps = default_ic_caps
        elif zone_type == ZoneType.LC:
            caps = default_lc_caps
        else:
            caps = default_dc_caps

    default_state = {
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
        "ModeStatus": "ENABLE",
    }
    return Zone(
        client=None,  # type: ignore[arg-type]
        group=group,
        name=name,
        zone_type=zone_type,
        address=address,
        caps=caps,
        state=state if state is not None else default_state,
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


# ── zone property tests ────────────────────────────────────────────────


class TestZoneProperties:
    def test_identity(self):
        z = _make_zone(group=5, name="Room 205")
        assert z.group == 5
        assert z.name == "Room 205"
        assert z.zone_type == ZoneType.IC

    def test_state_properties(self):
        z = _make_zone()
        assert z.drive == DriveMode.ON
        assert z.mode == OperatingMode.HEAT
        assert z.setpoint == 25.0
        assert z.setpoint_heating == 24.0
        assert z.setpoint_cooling == 21.5
        assert z.zone_temperature == 22.0
        assert z.fan_speed == FanSpeed.HIGH
        assert z.air_direction == AirDirection.SWING
        assert z.ventilation is False
        assert z.filter_sign is False
        assert z.error is False
        assert z.remote_prohibited is False

    def test_capabilities(self):
        z = _make_zone()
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

    def test_lc_capabilities(self):
        z = _make_zone(ZoneType.LC)
        assert z.supports_auto is False
        assert z.fan_speed_steps == 2
        assert z.temperature_range_cooling is None

    def test_update(self):
        z = _make_zone()
        assert z.zone_temperature == 22.0
        z._update({"InletTemp": "23.5"})
        assert z.zone_temperature == 23.5

    def test_repr(self):
        z = _make_zone(group=1, name="Room 204")
        r = repr(z)
        assert "group=1" in r
        assert "Room 204" in r
        assert "IC" in r

    def test_none_for_empty_values(self):
        z = _make_zone(state={"SetTemp1": "", "InletTemp": ""})
        assert z.setpoint_heating is None
        assert z.zone_temperature is None


# ── zone validation tests ──────────────────────────────────────────────


class TestZoneValidation:
    # ── mode ────────────────────────────────────────────────────────────

    def test_ic_valid_modes(self):
        z = _make_zone(ZoneType.IC)
        for mode in (
            OperatingMode.HEAT,
            OperatingMode.COOL,
            OperatingMode.AUTO,
            OperatingMode.FAN,
            OperatingMode.DRY,
            OperatingMode.SETBACK,
        ):
            z.validate_mode(mode)  # should not raise

    def test_ic_rejects_lc_modes(self):
        z = _make_zone(ZoneType.IC)
        for mode in (
            OperatingMode.HEAT_RECOVERY,
            OperatingMode.LC_AUTO,
            OperatingMode.BYPASS,
        ):
            with pytest.raises(ValueError, match="not valid for indoor"):
                z.validate_mode(mode)

    def test_ic_rejects_disabled_mode(self):
        z = _make_zone(ZoneType.IC, caps={
            "AutoModeSW": "DISABLE",
            "DryModeSW": "DISABLE",
            "FanModeSW": "ENABLE",
            "SetbackModeSW": "ENABLE",
        })
        with pytest.raises(ValueError, match="not enabled"):
            z.validate_mode(OperatingMode.AUTO)
        with pytest.raises(ValueError, match="not enabled"):
            z.validate_mode(OperatingMode.DRY)
        # HEAT/COOL always available.
        z.validate_mode(OperatingMode.HEAT)
        z.validate_mode(OperatingMode.COOL)

    def test_lc_valid_modes(self):
        z = _make_zone(ZoneType.LC)
        for mode in (
            OperatingMode.HEAT_RECOVERY,
            OperatingMode.LC_AUTO,
            OperatingMode.BYPASS,
        ):
            z.validate_mode(mode)

    def test_lc_rejects_ic_modes(self):
        z = _make_zone(ZoneType.LC)
        for mode in (
            OperatingMode.HEAT,
            OperatingMode.COOL,
            OperatingMode.AUTO,
            OperatingMode.FAN,
        ):
            with pytest.raises(ValueError, match="not valid for Lossnay"):
                z.validate_mode(mode)

    def test_lc_rejects_disabled_mode(self):
        z = _make_zone(ZoneType.LC, caps={
            "HeatRecoverySW": "ENABLE",
            "LcAutoSW": "ENABLE",
            "BypassSW": "DISABLE",
        })
        with pytest.raises(ValueError, match="not enabled"):
            z.validate_mode(OperatingMode.BYPASS)

    def test_dc_rejects_all_modes(self):
        z = _make_zone(ZoneType.DC, state={"ModeStatus": "DISABLE"})
        with pytest.raises(ValueError, match="DDC"):
            z.validate_mode(OperatingMode.HEAT)

    # ── fan speed ───────────────────────────────────────────────────────

    def test_fan_speed_4stages(self):
        z = _make_zone(ZoneType.IC, caps={"FanSpeedSW": "4STAGES"})
        for speed in FanSpeed:
            z.validate_fan_speed(speed)

    def test_fan_speed_2stages(self):
        z = _make_zone(ZoneType.IC, caps={"FanSpeedSW": "2STAGES"})
        z.validate_fan_speed(FanSpeed.LOW)
        z.validate_fan_speed(FanSpeed.HIGH)
        with pytest.raises(ValueError, match="not available"):
            z.validate_fan_speed(FanSpeed.MID1)
        with pytest.raises(ValueError, match="not available"):
            z.validate_fan_speed(FanSpeed.MID2)

    def test_fan_speed_disabled(self):
        z = _make_zone(ZoneType.IC, caps={"FanSpeedSW": "DISABLE"})
        with pytest.raises(ValueError, match="disabled"):
            z.validate_fan_speed(FanSpeed.HIGH)

    def test_fan_speed_dc_rejected(self):
        z = _make_zone(ZoneType.DC)
        with pytest.raises(ValueError, match="DDC"):
            z.validate_fan_speed(FanSpeed.HIGH)

    def test_fan_speed_lc_valid(self):
        z = _make_zone(ZoneType.LC, caps={
            "FanSpeedSW": "2STAGES",
            "HeatRecoverySW": "ENABLE",
            "LcAutoSW": "ENABLE",
            "BypassSW": "ENABLE",
        })
        z.validate_fan_speed(FanSpeed.LOW)
        z.validate_fan_speed(FanSpeed.HIGH)

    # ── air direction ───────────────────────────────────────────────────

    def test_air_direction_valid(self):
        z = _make_zone(ZoneType.IC)
        z.validate_air_direction(AirDirection.HORIZONTAL)
        z.validate_air_direction(AirDirection.SWING)

    def test_air_direction_disabled(self):
        z = _make_zone(ZoneType.IC, caps={"AirDirectionSW": "DISABLE"})
        with pytest.raises(ValueError, match="disabled"):
            z.validate_air_direction(AirDirection.HORIZONTAL)

    def test_air_direction_lc_rejected(self):
        z = _make_zone(ZoneType.LC)
        with pytest.raises(ValueError, match="indoor"):
            z.validate_air_direction(AirDirection.SWING)

    def test_swing_rejected_when_unsupported(self):
        z = _make_zone(ZoneType.IC, caps={
            "AirDirectionSW": "ENABLE",
            "SwingSW": "DISABLE",
        })
        z.validate_air_direction(AirDirection.HORIZONTAL)  # OK
        with pytest.raises(ValueError, match="Swing"):
            z.validate_air_direction(AirDirection.SWING)

    # ── temperature ─────────────────────────────────────────────────────

    def test_temperature_valid(self):
        z = _make_zone(ZoneType.IC)
        z.validate_temperature(heating_c=24.0, cooling_c=25.0)

    def test_temperature_out_of_range(self):
        z = _make_zone(ZoneType.IC)
        with pytest.raises(ValueError, match="outside the valid range"):
            z.validate_temperature(heating_c=35.0)
        with pytest.raises(ValueError, match="outside the valid range"):
            z.validate_temperature(cooling_c=5.0)

    def test_temperature_lc_rejected(self):
        z = _make_zone(ZoneType.LC)
        with pytest.raises(ValueError, match="indoor"):
            z.validate_temperature(heating_c=24.0)

    # ── ventilation ─────────────────────────────────────────────────────

    def test_ventilation_supported(self):
        z = _make_zone(ZoneType.IC, caps={"VentilationSW": "ENABLE"})
        z.validate_ventilation()

    def test_ventilation_not_supported(self):
        z = _make_zone(ZoneType.IC, caps={"VentilationSW": "DISABLE"})
        with pytest.raises(ValueError, match="not available"):
            z.validate_ventilation()

    def test_ventilation_lc_rejected(self):
        z = _make_zone(ZoneType.LC)
        with pytest.raises(ValueError, match="indoor"):
            z.validate_ventilation()
