"""Recent Ninth Circuit memorandum dispositions from the public paginator."""

from juriscraper.opinions.united_states.federal_appellate import ca9_catalogue_p


class Site(ca9_catalogue_p.Site):
    stream = "memoranda"
    catalogue = "https://e2nz69peu7.execute-api.us-west-2.amazonaws.com/dev/memoranda"
    publication_status = "Unpublished"
