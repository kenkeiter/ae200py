"""Low-level XML protocol helpers for the AE-200 WebSocket interface."""

from __future__ import annotations

import xml.etree.ElementTree as ET

__all__ = [
    "build_get_request",
    "build_set_request",
    "parse_packet",
    "mnet_wildcard",
]

# ── XML attribute lists used in bulk queries ────────────────────────────

CAPABILITY_ATTRS: list[str] = [
    "Model", "SubModel", "GroupType", "IcKind",
    "AutoModeSW", "AutoModeSWEx", "DryModeSW", "FanModeSW", "SetbackModeSW",
    "FanSpeedSW", "FanAutoSW", "FanExLowSW", "AirDirectionSW", "AirStageSW",
    "AirAutoSW", "SwingSW", "VentilationSW", "BypassSW", "LcAutoSW",
    "HeatRecoverySW", "MidTempSW", "LowTempSW", "HeatingSW", "HeatingEcoSW",
    "HotWaterSW", "AntiFreezeSW", "CoolingSW",
    "TempRange1Low1", "TempRange1High1",
    "TempRange1Low2", "TempRange1High2",
    "TempRange1Low3", "TempRange1High3",
    "TempRange1Low4", "TempRange1High4",
    "TempRange1Low5", "TempRange1High5",
    "Deadband", "TempDetail", "TempDetailC", "TempDetail_C",
    "HumiditySW", "HoldSW", "ProhibitSW", "NightPurgeSW", "Vent24hSW",
    "HumidSW", "HumidAutoSW", "FanExHighSW", "HumidOffSW", "FanHumidSW",
    "CoolHumidSW", "AISmartStartSW", "RemoConProhibitSW",
]

STATE_ATTRS: list[str] = [
    "Drive", "Vent24h", "Mode", "VentMode", "ModeStatus",
    "SetTemp", "SetTemp1", "SetTemp2", "SetTemp3", "SetTemp4", "SetTemp5",
    "SetHumidity", "InletTemp", "InletHumidity",
    "AirDirection", "FanSpeed", "RemoCon",
    "DriveItem", "ModeItem", "SetTempItem", "FilterItem",
    "AirDirItem", "FanSpeedItem", "TimerItem", "CheckWaterItem",
    "FilterSign", "Hold", "EnergyControl", "EnergyControlIC",
    "SetbackControl", "Ventilation", "VentiDrive", "VentiFan",
    "Schedule", "ScheduleAvail", "ErrorSign", "CheckWater",
    "TempLimitCool", "TempLimitHeat", "TempLimit",
    "CoolMin", "CoolMax", "HeatMin", "HeatMax", "AutoMin", "AutoMax",
    "TurnOff", "MaxSaveValue", "RoomHumidity", "Brightness", "Occupancy",
    "NightPurge", "Humid", "Vent24hMode", "SnowFanMode",
    "InletTempHWHP", "OutletTempHWHP", "HeadTempHWHP",
    "OutdoorTemp", "BrineTemp", "HeadInletTempCH",
    "BACnetTurnOff", "AISmartStart",
]

SERVLET_ADVANCED = "/servlet/AdvancedWebServlet"

# ── Packet building ─────────────────────────────────────────────────────


def _wrap_packet(command: str, inner: str, *, servlet: str | None = None) -> str:
    packet = (
        '<?xml version="1.0" encoding="UTF-8" ?>\r\n'
        "<Packet>\r\n"
        f"<Command>{command}</Command>\r\n"
        "<DatabaseManager>\r\n"
        f"{inner}\r\n"
        "</DatabaseManager>\r\n"
        "</Packet>"
    )
    if servlet:
        return f"POST {servlet} HTTP/1.1\r\n\r\n{packet}"
    return packet


def build_get_request(*elements: str, servlet: str | None = None) -> str:
    """Build a ``getRequest`` packet containing the given XML fragments."""
    return _wrap_packet("getRequest", "\n".join(elements), servlet=servlet)


def build_set_request(*elements: str) -> str:
    """Build a ``setRequest`` packet containing the given XML fragments."""
    return _wrap_packet("setRequest", "\n".join(elements))


def mnet_wildcard(
    attrs: list[str],
    *,
    group: int | None = None,
    address: int | None = None,
) -> str:
    """Build ``<Mnet Group="N" Attr1="*" Attr2="*" ... />``."""
    parts: list[str] = []
    if group is not None:
        parts.append(f'Group="{group}"')
    if address is not None:
        parts.append(f'Address="{address}"')
    for a in attrs:
        parts.append(f'{a}="*"')
    return f'<Mnet {" ".join(parts)} />'


def mnet_set(group: int, **attrs: str) -> str:
    """Build ``<Mnet Group="N" Attr1="val" ... />`` for a setRequest."""
    parts = [f'Group="{group}"']
    for k, v in attrs.items():
        parts.append(f'{k}="{v}"')
    return f'<Mnet {" ".join(parts)} />'


# ── Packet parsing ──────────────────────────────────────────────────────


def parse_packet(raw: str) -> tuple[str, ET.Element]:
    """Parse a raw WebSocket text frame into ``(command, DatabaseManager)``.

    Strips the ``POST /servlet/… HTTP/1.1`` header if present.
    """
    xml_start = raw.find("<?xml")
    if xml_start > 0:
        raw = raw[xml_start:]
    root = ET.fromstring(raw)
    command = root.findtext("Command", default="")
    db = root.find("DatabaseManager")
    if db is None:
        raise ValueError("Packet has no <DatabaseManager>")
    return command, db
