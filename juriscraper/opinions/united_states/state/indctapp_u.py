"""The recent Indiana Court of Appeals memorandum-decision catalog."""

from datetime import date, timedelta
from urllib.parse import urlencode

from typing_extensions import override

from juriscraper.opinions.united_states.state import indctapp


class Site(indctapp.Site):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unpublished"
        self.publisher_metadata_authoritative = True
        self.should_have_results = False
        today = date.today()
        self.url += "&" + urlencode(
            {
                "showMemorandum": "true",
                "fromDate": (today - timedelta(days=13)).strftime("%m/%d/%Y"),
                "toDate": today.strftime("%m/%d/%Y"),
            }
        )

    @override
    def _process_html(self) -> None:
        if not isinstance(self.html, list) or len(self.html) >= 250:
            raise ValueError("Indiana memorandum catalog is invalid or capped")
        for row in self.html:
            if not isinstance(row, dict) or not isinstance(row.get("isMemorandum"), bool):
                raise ValueError("Indiana memorandum catalog omitted a publication designation")
        self.html = [row for row in self.html if row["isMemorandum"]]
        super()._process_html()
