"""Update coordinator for Odido Mobile Usage."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import OdidoClient, OdidoError, OdidoInvalidAuth, UsageData
from .const import DOMAIN, UPDATE_INTERVAL


class OdidoDataUpdateCoordinator(DataUpdateCoordinator[UsageData]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: OdidoClient) -> None:
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            config_entry=entry,
        )
        self.client = client

    async def _async_update_data(self) -> UsageData:
        try:
            return await self.client.async_get_usage()
        except OdidoInvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except OdidoError as err:
            raise UpdateFailed(str(err)) from err
