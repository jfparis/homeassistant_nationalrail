"""Client for the National Rail API"""

import logging
from datetime import datetime, timedelta

import aiohttp

from .const import DEPARTURE_BOARD_WITH_DETAILS_SERVICE

_LOGGER = logging.getLogger(__name__)


class NationalRailClientException(Exception):
    """Base exception class."""


class NationalRailClientInvalidToken(NationalRailClientException):
    """Token is Invalid"""


class NationalRailClientInvalidInput(NationalRailClientException):
    """Inputs are Invalid"""


def rebuild_date(base, time):
    """Rebuild a date time object from the simplified representation returned by the api"""
    time = time.split(":")
    hour = int(time[0])
    minute = int(time[1])

    base_datetime = datetime.fromisoformat(base)
    servicedatetime = base_datetime.replace(hour=hour, minute=minute)

    # Heuristic to guess whether the train is actually tomorrow
    if (
        servicedatetime - datetime.now(tz=base_datetime.tzinfo)
    ).total_seconds() < -4 * 60 * 60:
        new_base = base_datetime + timedelta(days=1)
        servicedatetime = new_base.replace(hour=hour, minute=minute)
    return servicedatetime


class NationalRailClient:
    """Client for the National Rail API"""

    def __init__(self, api_token, station, destinations) -> None:
        self.station = station
        self.destinations = destinations
        self.headers = {"x-apikey": api_token}

    async def _call_api(self, url):

        response = None
        _LOGGER.debug(f"Calling {url}")

        async with (
            aiohttp.ClientSession() as session,
            session.get(url, headers=self.headers) as request,
        ):
            if request.status == 200:
                response = await request.json()
            elif request.status == 401:
                raise NationalRailClientInvalidToken
            elif request.status == 400:
                raise NationalRailClientInvalidInput
            else:
                raise NationalRailClientException(
                    "API call returned code " + str(request.status)
                )
        return response

    async def get_raw_departures(self):
        """Get the raw data from the api."""

        res = {}

        if len(self.destinations) == 0:
            url = DEPARTURE_BOARD_WITH_DETAILS_SERVICE + self.station

            res = await self._call_api(url)

        else:
            for each in self.destinations:
                url = DEPARTURE_BOARD_WITH_DETAILS_SERVICE + self.station
                url = url + f"?numRows={10}&filterCrs={each}&filterType=to"

                batch = await self._call_api(url)

                if (
                    not res
                    or "trainServices" not in res
                    or res["trainServices"] is None
                ):
                    res = batch
                elif "trainServices" in batch and batch["trainServices"] is not None:
                    res["trainServices"] = res["trainServices"] + batch["trainServices"]

        return res

    def process_data(self, json_message):
        """Unpack the data return by the api in a usable format for hass"""

        status = {}
        status["trains"] = []
        status["station"] = json_message["locationName"]

        time_base = json_message["generatedAt"]
        if "trainServices" not in json_message or json_message["trainServices"] is None:
            return status

        services_list = json_message["trainServices"]
        serviceIDs = [x["serviceID"] for x in services_list]

        for i, service in enumerate(services_list):
            # Skip trains that we have seen already
            if serviceIDs.index(service["serviceID"]) != i:
                continue

            train = {}
            perturbation = False

            time = rebuild_date(time_base, service["std"])

            if service["etd"] == "On time":
                expected = time
            elif service["etd"] == "Delayed" or service["etd"] == "Cancelled":
                expected = service["etd"]
                perturbation = True
            else:
                expected = rebuild_date(time_base, service["etd"])
                delay = (expected - time).total_seconds() / 60
                if delay > 9:
                    perturbation = True

            terminus = service["destination"][0]["locationName"]

            destinations_list = service["subsequentCallingPoints"][0]["callingPoint"]

            # arrival_time = None
            # arrival_dest = None

            destination = []
            if len(self.destinations) == 0:
                destination = [destinations_list[-1]]
            else:
                for each in destinations_list:
                    if each["crs"] in self.destinations:
                        destination.append(each)

            # if national rail returned us a train not heading
            # to our destination
            if not destination:
                continue

            arrival_dest = []
            for dest in destination:
                expected_arrival = rebuild_date(time_base, dest["st"])
                if dest["et"] == "On time":
                    arrival_time = expected_arrival
                elif (
                    dest["et"] == "Delayed"
                    or dest["et"] == "Cancelled"
                    or dest["et"] is None
                ):
                    arrival_time = dest["et"]
                    perturbation = True
                else:
                    arrival_time = rebuild_date(time_base, dest["et"])
                    delay = (arrival_time - expected_arrival).total_seconds() / 60
                    if delay > 9 and not perturbation:
                        perturbation = True
                arrival_dest.append(
                    {
                        "name": dest["locationName"],
                        "time_at_destination": arrival_time,
                        "scheduled_time_at_destination": expected_arrival,
                    }
                )

            train["scheduled"] = time
            train["expected"] = expected
            train["terminus"] = terminus
            train["destinations"] = arrival_dest
            train["platform"] = service.get("platform", None)
            train["length"] = service["length"]
            train["perturbation"] = perturbation

            status["trains"].append(train)

        status["trains"] = sorted(
            status["trains"],
            key=lambda d: (
                d["expected"] if isinstance(d["expected"], datetime) else d["scheduled"]
            ),
        )

        return status

    async def async_get_data(self):
        """Data resfresh function called by the coordinator"""
        try:
            _LOGGER.info("Requesting depearture data for %s", self.station)
            raw_data = await self.get_raw_departures()
        except aiohttp.ClientError as err:
            _LOGGER.exception("Exception whilst fetching data: ")
            if err.message == "Unknown fault occured":
                # likely invalid token
                raise NationalRailClientInvalidToken("Invalid API token") from err
            if err.message == "Unexpected server error":
                # likely invalid input
                raise NationalRailClientInvalidInput("Invalid station input") from err

            raise NationalRailClientException("Unknown Error") from err

        _LOGGER.debug("Raw data:\n%s", raw_data)

        try:
            _LOGGER.info("Procession station schedule for %s", self.station)
            data = self.process_data(raw_data)
        except Exception as err:
            _LOGGER.exception("Exception whilst processing data: ")
            raise NationalRailClientException("unexpected data from api") from err
        return data
