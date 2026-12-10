"""Public Full Commission decisions of the Arkansas Workers' Compensation Commission."""

from juriscraper.opinions.united_states.state.arkworkcompcom import CATALOGUE, Site as ALJSite


class Site(ALJSite):
    catalogue = f"{CATALOGUE}/full-commission-opinions/"
    expected_cover_role = "FULL COMMISSION"
