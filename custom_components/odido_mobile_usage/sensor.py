"""Sensors for Odido Mobile Usage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CURRENCY_EURO, PERCENTAGE, UnitOfInformation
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
    OdidoSensorDescription(key="plan", translation_key="plan", value_fn=lambda data: data.plan_name),
    OdidoSensorDescription(
        key="contract_end",
        translation_key="contract_end",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda data: date.fromisoformat(data.contract_end_date) if data.contract_end_date else None,
    ),
    OdidoSensorDescription(
        key="last_invoice",
        translation_key="last_invoice",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EURO,
        value_fn=lambda data: data.last_invoice_amount,
    ),
    OdidoSensorDescription(
        key="average_invoice",
        translation_key="average_invoice",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EURO,
        value_fn=lambda data: data.average_invoice_amount,
    ),
    OdidoSensorDescription(
        key="extra_costs",
        translation_key="extra_costs",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EURO,
        value_fn=lambda data: data.extra_costs,
    ),
    OdidoSensorDescription(
        key="last_invoice_nl_data",
        translation_key="last_invoice_nl_data",
        native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        value_fn=lambda data: data.last_invoice_nl_data_mb,
    ),
    OdidoSensorDescription(
        key="last_invoice_abroad_data",
        translation_key="last_invoice_abroad_data",
        native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        value_fn=lambda data: data.last_invoice_abroad_data_mb,
    ),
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
            "subscription_type": data.subscription_type,
            "contract_duration_months": data.contract_duration_months,
            "products": list(data.products) if data.products else None,
        }.items() if value is not None}
