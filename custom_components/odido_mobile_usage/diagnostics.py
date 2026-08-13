"""Diagnostics support for Odido Mobile Usage."""

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .coordinator import OdidoDataUpdateCoordinator


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    coordinator: OdidoDataUpdateCoordinator = entry.runtime_data
    data = coordinator.data.as_dict() if coordinator.data else None
    if data and data.get("phone_number"):
        data["phone_number"] = "**REDACTED**"
    return {
        "entry": {
            "title": "**REDACTED**",
            "version": entry.version,
            "usage_url": coordinator.client.usage_url,
        },
        "client": coordinator.client.debug_summary(),
        "data": data,
        "last_update_success": coordinator.last_update_success,
    }
