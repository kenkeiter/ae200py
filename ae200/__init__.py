"""Async Python client for the Mitsubishi AE-200 centralised HVAC controller.

Usage::

    import asyncio
    from ae200 import AE200, OperatingMode, FanSpeed

    async def main():
        async with AE200("172.20.100.4") as ae:
            await ae.connect(password="mypassword")

            for zone in ae.zones.values():
                print(zone)

            await ae.update(ae.zones[15], mode=OperatingMode.HEAT, heating_c=22.0)

    asyncio.run(main())
"""

from .client import AE200
from .enums import AirDirection, DriveMode, FanSpeed, OperatingMode, ZoneType
from .zone import Zone

__all__ = [
    "AE200",
    "AirDirection",
    "DriveMode",
    "FanSpeed",
    "OperatingMode",
    "Zone",
    "ZoneType",
]
