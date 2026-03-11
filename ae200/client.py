"""Async client for the Mitsubishi AE-200 centralised controller."""

from __future__ import annotations

import asyncio
import logging
import xml.etree.ElementTree as ET

import websockets

from .enums import (
    AirDirection,
    DriveMode,
    FanSpeed,
    OperatingMode,
    ZoneType,
)
from .password import encrypt, make_password_key
from .protocol import (
    CAPABILITY_ATTRS,
    SERVLET_ADVANCED,
    STATE_ATTRS,
    build_get_request,
    build_set_request,
    mnet_set,
    mnet_wildcard,
    parse_packet,
)
from .zone import Zone

__all__ = ["AE200"]

_log = logging.getLogger(__name__)


class AE200:
    """Async client for Mitsubishi AE-200 controllers.

    Usage::

        async with AE200("172.20.100.4") as ae:
            await ae.connect(password="mypassword")
            for zone in ae.zones.values():
                print(zone)
    """

    def __init__(self, host: str, *, port: int = 80) -> None:
        self._host = host
        self._port = port
        self._ws: websockets.WebSocketClientProtocol | None = None
        self._recv_task: asyncio.Task | None = None
        self._pending: asyncio.Queue[asyncio.Future[tuple[str, ET.Element]]] = (
            asyncio.Queue()
        )
        self._zones: dict[int, Zone] = {}
        self._addr_to_group: dict[int, int] = {}
        self._model: str = ""
        self._firmware_version: str = ""
        self._serial_number: str = ""
        self._connected: bool = False

    # ── lifecycle ───────────────────────────────────────────────────────

    async def __aenter__(self) -> AE200:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def connect(
        self,
        user: str = "administrator",
        password: str = "",
    ) -> None:
        """Open the WebSocket, authenticate, and populate zones.

        Raises :class:`ConnectionError` on auth failure.
        """
        uri = f"ws://{self._host}:{self._port}/b_xmlproc/"
        self._ws = await websockets.connect(
            uri,
            subprotocols=["b_xmlproc"],
            origin=f"http://{self._host}",
        )
        self._recv_task = asyncio.ensure_future(self._recv_loop())

        try:
            await self._authenticate(user, password)
            await self._init_system_data()
            await self._init_zones()
        except Exception:
            await self.close()
            raise

        self._connected = True
        _log.info(
            "Connected to %s %s (fw %s, %d zones)",
            self._model,
            self._serial_number,
            self._firmware_version,
            len(self._zones),
        )

    async def close(self) -> None:
        """Shut down the connection and background tasks."""
        self._connected = False
        if self._recv_task and not self._recv_task.done():
            self._recv_task.cancel()
            try:
                await self._recv_task
            except asyncio.CancelledError:
                pass
        self._recv_task = None
        if self._ws:
            await self._ws.close()
            self._ws = None

    # ── public state ────────────────────────────────────────────────────

    @property
    def zones(self) -> dict[int, Zone]:
        """All zones keyed by group number.  Populated after connect()."""
        return self._zones

    @property
    def model(self) -> str:
        return self._model

    @property
    def firmware_version(self) -> str:
        return self._firmware_version

    @property
    def serial_number(self) -> str:
        return self._serial_number

    @property
    def connected(self) -> bool:
        return self._connected

    # ── control ─────────────────────────────────────────────────────────

    async def update(
        self,
        zone: Zone | int,
        *,
        drive: DriveMode | None = None,
        mode: OperatingMode | None = None,
        heating_c: float | None = None,
        cooling_c: float | None = None,
        fan_speed: FanSpeed | None = None,
        air_direction: AirDirection | None = None,
        ventilation: bool | None = None,
    ) -> None:
        """Apply one or more changes to a zone.

        All supplied parameters are sent as a single atomic setRequest.
        Parameters are validated against the zone's capabilities before
        the request is sent.

        Raises :class:`ValueError` on invalid parameters.
        """
        z = self._resolve_zone(zone)

        # ── validate ────────────────────────────────────────────────────
        if mode is not None:
            z.validate_mode(mode)
        if fan_speed is not None:
            z.validate_fan_speed(fan_speed)
        if air_direction is not None:
            z.validate_air_direction(air_direction)
        if heating_c is not None or cooling_c is not None:
            z.validate_temperature(heating_c=heating_c, cooling_c=cooling_c)
        if ventilation is not None:
            z.validate_ventilation()

        # ── build attribute dict ────────────────────────────────────────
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

        if not attrs:
            return  # nothing to do

        # ── send ────────────────────────────────────────────────────────
        xml = build_set_request(mnet_set(z.group, **attrs))
        _log.debug("SET group=%d attrs=%s", z.group, attrs)
        _, db = await self._request(xml)

        # Optimistic state update from the setResponse.
        for mnet in db.findall("Mnet"):
            g = mnet.get("Group")
            if g is not None and int(g) == z.group:
                z._update(mnet.attrib)

    # ── internal: request / response ────────────────────────────────────

    async def _request(self, xml: str) -> tuple[str, ET.Element]:
        """Send *xml* and return ``(command, DatabaseManager)``."""
        assert self._ws is not None
        future: asyncio.Future[tuple[str, ET.Element]] = (
            asyncio.get_running_loop().create_future()
        )
        await self._pending.put(future)
        await self._ws.send(xml)
        return await future

    async def _recv_loop(self) -> None:
        """Background task: read frames, dispatch responses & notifications."""
        assert self._ws is not None
        try:
            async for raw in self._ws:
                assert isinstance(raw, str)
                try:
                    command, db = parse_packet(raw)
                except Exception:
                    _log.warning("Failed to parse frame: %s…", raw[:120])
                    continue

                if command in ("getResponse", "setResponse"):
                    try:
                        future = self._pending.get_nowait()
                        if not future.done():
                            future.set_result((command, db))
                    except asyncio.QueueEmpty:
                        _log.warning("Response with no pending request")

                elif command == "notifyRequest":
                    self._dispatch_notification(db)

        except websockets.ConnectionClosed:
            _log.info("WebSocket closed")
        except asyncio.CancelledError:
            raise
        except Exception:
            _log.exception("Receive loop error")
        finally:
            self._connected = False
            # Cancel any pending futures.
            while not self._pending.empty():
                try:
                    fut = self._pending.get_nowait()
                    if not fut.done():
                        fut.set_exception(ConnectionError("WebSocket closed"))
                except asyncio.QueueEmpty:
                    break

    def _dispatch_notification(self, db: ET.Element) -> None:
        """Update zone state from a ``notifyRequest``."""
        for mnet in db.findall("Mnet"):
            attrs = dict(mnet.attrib)
            group_str = attrs.pop("Group", None)
            addr_str = attrs.pop("Address", None)

            if group_str is not None:
                gid = int(group_str)
                if gid in self._zones:
                    self._zones[gid]._update(attrs)
                    _log.debug("Notify group=%d %s", gid, attrs)

            elif addr_str is not None:
                aid = int(addr_str)
                gid = self._addr_to_group.get(aid)
                if gid is not None and gid in self._zones:
                    self._zones[gid]._update(attrs)
                    _log.debug("Notify addr=%d->group=%d %s", aid, gid, attrs)

    def _resolve_zone(self, zone: Zone | int) -> Zone:
        if isinstance(zone, Zone):
            return zone
        if zone not in self._zones:
            raise KeyError(f"Unknown zone group {zone}")
        return self._zones[zone]

    # ── internal: authentication ────────────────────────────────────────

    async def _authenticate(self, user: str, password: str) -> None:
        key = make_password_key()
        obfuscated = encrypt(password, key)
        xml = build_get_request(
            f'<WebUserAuth User="{user}" Password="{obfuscated}" '
            f'PasswordKey="{key}" UserCategory="*" UserName="*" />',
            servlet=SERVLET_ADVANCED,
        )
        _, db = await self._request(xml)
        auth = db.find("WebUserAuth")
        if auth is None:
            raise ConnectionError("Authentication response missing WebUserAuth")
        category = auth.get("UserCategory", "")
        if not category or category.lower() in ("", "none"):
            raise ConnectionError(
                f"Authentication failed for user '{user}'"
            )
        _log.info("Authenticated as %s (category=%s)", user, category)

    # ── internal: initialisation ────────────────────────────────────────

    async def _init_system_data(self) -> None:
        xml = build_get_request(
            '<SystemData Version="*" Model="*" TempUnit="*" '
            'VersionIF="*" Number="*" />'
        )
        _, db = await self._request(xml)
        sd = db.find("SystemData")
        if sd is not None:
            self._model = sd.get("Model", "")
            self._firmware_version = sd.get("Version", "")
            self._serial_number = sd.get("Number", "")

    async def _init_zones(self) -> None:
        """Populate ``self._zones`` from group list, capabilities, and state."""
        # 1. Group → address + model mapping.
        group_map = await self._fetch_group_map()
        # 2. Group names.
        name_map = await self._fetch_group_names()
        # 3. Per-group capabilities.
        groups = sorted(group_map.keys())
        caps_map = await self._fetch_capabilities(groups)
        # 4. Per-group live state.
        state_map = await self._fetch_state(groups)

        # Build Zone objects.
        for g in groups:
            info = group_map[g]
            try:
                zt = ZoneType(info["model"])
            except ValueError:
                _log.warning("Unknown zone type %r for group %d", info["model"], g)
                continue

            self._zones[g] = Zone(
                client=self,
                group=g,
                name=name_map.get(g, f"Group {g}"),
                zone_type=zt,
                address=info["address"],
                caps=caps_map.get(g, {}),
                state=state_map.get(g, {}),
            )
            self._addr_to_group[info["address"]] = g

    async def _fetch_group_map(self) -> dict[int, dict]:
        """Return ``{group: {model, address}}`` from MnetGroupList."""
        xml = build_get_request(
            "<ControlGroup><MnetGroupList /></ControlGroup>"
        )
        _, db = await self._request(xml)
        result: dict[int, dict] = {}
        cg = db.find("ControlGroup")
        if cg is None:
            return result
        for rec in cg.iter("MnetGroupRecord"):
            g = int(rec.get("Group", "0"))
            result[g] = {
                "model": rec.get("Model", ""),
                "address": int(rec.get("Address", "0")),
            }
        return result

    async def _fetch_group_names(self) -> dict[int, str]:
        """Return ``{group: name}`` from MnetList."""
        xml = build_get_request(
            "<ControlGroup><MnetList /></ControlGroup>"
        )
        _, db = await self._request(xml)
        result: dict[int, str] = {}
        cg = db.find("ControlGroup")
        if cg is None:
            return result
        for rec in cg.iter("MnetRecord"):
            g = int(rec.get("Group", "0"))
            result[g] = rec.get("GroupNameWeb", f"Group {g}")
        return result

    async def _fetch_capabilities(
        self, groups: list[int]
    ) -> dict[int, dict[str, str]]:
        """Bulk-query capability flags for all *groups*."""
        elements = [mnet_wildcard(CAPABILITY_ATTRS, group=g) for g in groups]
        xml = build_get_request(*elements)
        _, db = await self._request(xml)
        result: dict[int, dict[str, str]] = {}
        for mnet in db.findall("Mnet"):
            g = mnet.get("Group")
            if g is not None:
                attrs = dict(mnet.attrib)
                attrs.pop("Group", None)
                result[int(g)] = attrs
        return result

    async def _fetch_state(
        self, groups: list[int]
    ) -> dict[int, dict[str, str]]:
        """Bulk-query runtime state for all *groups*."""
        elements = [mnet_wildcard(STATE_ATTRS, group=g) for g in groups]
        xml = build_get_request(*elements)
        _, db = await self._request(xml)
        result: dict[int, dict[str, str]] = {}
        for mnet in db.findall("Mnet"):
            g = mnet.get("Group")
            if g is not None:
                attrs = dict(mnet.attrib)
                attrs.pop("Group", None)
                result[int(g)] = attrs
        return result
