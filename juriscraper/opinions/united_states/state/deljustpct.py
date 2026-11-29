"""The Delaware Justice of the Peace Court's published decisions."""

from juriscraper.opinions.united_states.state.delpublicregister import Site as PublicRegister


class Site(PublicRegister):
    agency = "Justice of the Peace Court"
