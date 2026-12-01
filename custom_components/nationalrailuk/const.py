"""Constants for the National Rail UK integration."""

DOMAIN = "nationalrailuk"
DOMAIN_DATA = f"{DOMAIN}_data"

# Platforms
SENSOR = "sensor"
PLATFORMS = [SENSOR]

WSDL = "https://lite.realtime.nationalrail.co.uk/OpenLDBWS/wsdl.aspx?ver=2021-11-01"

BASE_URL = (
    "https://api1.raildata.org.uk/1010-live-departure-board-dep1_2/LDBWS/api/20220120/"
)
DEPARTURE_BOARD_SERVICE = BASE_URL + "GetDepartureBoard/"
DEPARTURE_BOARD_WITH_DETAILS_SERVICE = BASE_URL + "GetDepBoardWithDetails/"

CONF_TOKEN = "api_token"
CONF_STATION = "station"
CONF_DESTINATIONS = "destinations"

# Refresh frequency for the sensor
REFRESH = 1

# Polling interval (in minutes)
POLLING_INTERVALE = 10

# Increase polling frequency if withing X minutes of next departure or if train is late
HIGH_FREQUENCY_REFRESH = 7


ATTR_ENTITY_ID = "entity_id"
