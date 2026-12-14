"""Config flow for National Rail UK integration."""

import logging
from typing import Any

import probatio

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import (
    NationalRailClient,
    NationalRailClientInvalidInput,
    NationalRailClientInvalidToken,
)
from .const import CONF_DESTINATIONS, CONF_STATION, CONF_TOKEN, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(probatio.Secret(CONF_TOKEN), default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        probatio.Required(CONF_STATION): str,
        probatio.Optional(CONF_DESTINATIONS): str,
    }
)


async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any]:
    """Validate the user input allows us to connect.

    Data has the keys from STEP_USER_DATA_SCHEMA with values provided by the user.
    """
    # TODO validate the data can be used to set up a connection.

    # validate the token by calling a known line

    try:
        my_api = NationalRailClient(data[CONF_TOKEN], "WAT", ["CHK"])
        res = await my_api.async_get_data()
    except NationalRailClientInvalidToken as err:
        _LOGGER.debug(err)
        raise InvalidToken from err

    # validate station input

    title = None
    try:
        if data[CONF_DESTINATIONS] == None:
            my_api = NationalRailClient(data[CONF_TOKEN], data[CONF_STATION], [])
            title = f"Train Schedule {data['station']}"

        else:
            my_api = NationalRailClient(
                data[CONF_TOKEN], data[CONF_STATION], data[CONF_DESTINATIONS].split(",")
            )
            title = f"Train Schedule {data['station']} -> {data['destinations']}"
        res = await my_api.async_get_data()
    except NationalRailClientInvalidInput as err:
        _LOGGER.debug(err)
        raise InvalidInput from err

    # Return info that you want to store in the config entry.
    return {"title": title}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for National Rail UK."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input[CONF_STATION] = user_input[CONF_STATION].strip().upper()
            if CONF_DESTINATIONS not in user_input:
                user_input[CONF_DESTINATIONS] = None
            else:
                user_input[CONF_DESTINATIONS] = (
                    user_input[CONF_DESTINATIONS].strip().replace(" ", "").upper()
                )
                if user_input[CONF_DESTINATIONS] == "":
                    user_input[CONF_DESTINATIONS] = None

            try:
                info = await validate_input(self.hass, user_input)
            except InvalidToken:
                errors["base"] = "invalid_token"
            except InvalidInput:
                errors["base"] = "invalid_station_input"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(title=info["title"], data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )


class InvalidToken(HomeAssistantError):
    """Error to indicate the Token is invalid."""


class InvalidInput(HomeAssistantError):
    """Error to indicate there is invalid user input."""
