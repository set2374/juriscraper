"""Missouri Court of Appeals opinions saved by hand, read from the same local intake manifest.

See ``mo_saved``. The engine files all three districts under ``moctapp``; each docket's prefix
(ED, WD, SD) keeps the district.
"""

from juriscraper.opinions.united_states.state import mo_saved


class Site(mo_saved.Site):
    manifest_court = "moctapp"
