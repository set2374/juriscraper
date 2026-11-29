"""The Delaware Family Court's published decisions."""

from juriscraper.opinions.united_states.state.delpublicregister import Site as PublicRegister


class Site(PublicRegister):
    agency = "Family Court"
