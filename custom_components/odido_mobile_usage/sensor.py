"""Sensors for Odido Mobile Usage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import UsageData
from .const import DOMAIN
from .coordinator import OdidoDataUpdateCoordinator


@dataclass(frozen=True, kw_only=True)
class OdidoSensorDescription(SensorEntityDescription):
    value_fn: Callable[[UsageData], Any]


SENSORS = (
    OdidoSensorDescription(key="used", translation_key="used", native_unit_of_measurement=UnitOfInformation.GIGABYTES, value_fn=lambda data: data.used_gb),
    OdidoSensorDescription(key="remaining", translation_key="remaining", native_unit_of_measurement=UnitOfInformation.GIGABYTES, value_fn=lambda data: data.remaining_gb),
    OdidoSensorDescription(key="limit", translation_key="limit", native_unit_of_measurement=UnitOfInformation.GIGABYTES, value_fn=lambda data: data.limit_gb),
    OdidoSensorDescription(key="percentage", translation_key="percentage", native_unit_of_measurement=PERCENTAGE, value_fn=lambda data: data.percentage),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator: OdidoDataUpdateCoordinator = entry.runtime_data
    async_add_entities(OdidoUsageSensor(coordinator, entry, description) for description in SENSORS)


class OdidoUsageSensor(CoordinatorEntity[OdidoDataUpdateCoordinator], SensorEntity):
    entity_description: OdidoSensorDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: OdidoDataUpdateCoordinator, entry: ConfigEntry, description: OdidoSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Odido mobile subscription",
            "manufacturer": "Odido",
            "model": "5G mobile",
        }

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {key: value for key, value in {
            "phone_number": data.phone_number,
            "period_end": data.period_end,
        }.items() if value is not None}
