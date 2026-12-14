"""Platform for sensor integration."""

import asyncio
from datetime import datetime, timedelta
import logging
import time

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .client import NationalRailClient, NationalRailClientException
from .const import (
    CONF_DESTINATIONS,
    CONF_STATION,
    CONF_TOKEN,
    DOMAIN,
    HIGH_FREQUENCY_REFRESH,
    POLLING_INTERVALE,
    REFRESH,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities):
    """Config entry example."""

    token = entry.data.get(CONF_TOKEN)
    station = entry.data.get(CONF_STATION)
    destinations = entry.data.get(CONF_DESTINATIONS)

    _LOGGER.info(f"Setting up sensor for {station} to {destinations}")

    coordinator = NationalRailScheduleCoordinator(hass, token, station, destinations)

    await coordinator.async_config_entry_first_refresh()

    async_add_entities([NationalRailSchedule(coordinator)])


class NationalRailScheduleCoordinator(DataUpdateCoordinator):
    description: str = None
    friendly_name: str = None
    sensor_name: str = None

    def __init__(self, hass: HomeAssistant, token, station, destinations) -> None:
        """Initialize my coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            # Name of the data. For logging purposes.
            name=DOMAIN,
            # Polling interval. Will only be polled if there are subscribers.
            update_interval=timedelta(minutes=REFRESH),
        )
        destinations = destinations.split(",") if destinations is not None else []
        self.station = station
        self.destinations = destinations
        self.my_api = NationalRailClient(token, station, destinations)

        self.last_data_refresh = None

    async def _async_update_data(self):
        """Fetch data from API endpoint.

        This is the place to pre-process the data to lookup tables
        so entities can quickly look up their data.
        """
        # chek whether we should refresh the data of not
        if (
            self.last_data_refresh is None
            or (time.time() - self.last_data_refresh) > POLLING_INTERVALE * 60
            or (
                self.data["next_train_scheduled"] is not None
                and datetime.now(self.data["next_train_scheduled"].tzinfo)
                >= (
                    self.data["next_train_scheduled"]
                    - timedelta(minutes=HIGH_FREQUENCY_REFRESH)
                )
                and not self.data["next_train_expected"] == "Cancelled"
            )
        ):
            # try:
            # Note: asyncio.TimeoutError and aiohttp.ClientError are already
            # handled by the data update coordinator.
            async with asyncio.timeout(30):
                try:
                    data = await self.my_api.async_get_data()
                    self.last_data_refresh = time.time()
                except NationalRailClientException as err:
                    raise UpdateFailed(
                        f"Error fetching train schedule from API: {err}"
                    ) from err
            # except aiohttp.ClientError as err:
            #    raise UpdateFailed(f"Error communicating with API: {err}") from err

            if self.sensor_name is None:
                self.sensor_name = f"train_schedule_{self.station}{'_' + '_'.join(self.destinations) if len(self.destinations) > 0 else ''}"

            if self.description is None:
                self.description = (
                    f"Departing trains schedule at {data['station']} station"
                )

            if self.friendly_name is None:
                self.friendly_name = f"Train schedule at {data['station']} station"
                if len(self.destinations) == 1:
                    self.friendly_name += f" for {self.destinations[0]}"
                elif len(self.destinations) > 1:
                    self.friendly_name += f" for {'&'.join(self.destinations)}"

            data["name"] = self.sensor_name
            data["description"] = self.description
            data["friendly_name"] = self.friendly_name

            data["next_train_scheduled"] = None
            data["next_train_expected"] = None
            data["destinations"] = None
            data["terminus"] = None
            data["platform"] = None
            data["length"] = None
            data["perturbations"] = False

            for each in data["trains"]:
                if data["next_train_scheduled"] is None and not (
                    (
                        isinstance(each["expected"], str)
                        and each["expected"] == "Cancelled"
                    )
                    or (
                        len(each["destinations"]) > 0
                        and isinstance(
                            each["destinations"][0]["time_at_destination"], str
                        )
                        and each["destinations"][0]["time_at_destination"]
                        == "Cancelled"
                    )
                ):
                    data["next_train_scheduled"] = each["scheduled"]
                    data["next_train_expected"] = each["expected"]
                    data["destinations"] = each["destinations"]
                    data["terminus"] = each["terminus"]
                    data["platform"] = each["platform"]
                    data["length"] = each["length"]

                data["perturbations"] = data["perturbations"] or each["perturbation"]

        else:
            data = self.data

        return data


class NationalRailSchedule(CoordinatorEntity):
    """An entity using CoordinatorEntity.

    The CoordinatorEntity class provides:
      should_poll
      async_update
      async_added_to_hass
      available

    """

    _attr_attribution = "Data from National Rail Darwin Feeds"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator) -> None:
        """Pass coordinator to CoordinatorEntity."""
        super().__init__(coordinator)
        self.entity_id = f"sensor.{coordinator.data['name'].lower()}"

    @property
    def extra_state_attributes(self):
        """Return the state attributes."""
        return self.coordinator.data

    @property
    def unique_id(self) -> str | None:
        """Return a unique ID."""
        return self.coordinator.data["name"]

    @property
    def state(self):
        """Return the state of the sensor."""
        return self.coordinator.data["next_train_expected"]
