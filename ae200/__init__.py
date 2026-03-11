"""Async Python client for the Mitsubishi AE-200 centralised HVAC controller.

Usage::

    import asyncio
    from ae200 import AE200, IndoorMode, FanSpeed

    async def main():
        async with AE200("172.20.100.4") as ae:
            await ae.connect(password="mypassword")

            for zone in ae.indoor_zones.values():
                await zone.update(mode=IndoorMode.HEAT, heating_c=22.0)

    asyncio.run(main())
"""

from .client import AE200
from .enums import AirDirection, DriveMode, FanSpeed, IndoorMode, LossnayMode, ZoneType
from .zone import DdcZone, IndoorZone, LossnayZone, Zone

__all__ = [
    "AE200",
    "AirDirection",
    "DdcZone",
    "DriveMode",
    "FanSpeed",
    "IndoorMode",
    "IndoorZone",
    "LossnayMode",
    "LossnayZone",
    "Zone",
    "ZoneType",
]
