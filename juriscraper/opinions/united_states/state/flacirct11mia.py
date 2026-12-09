"""Published appellate opinions of Florida's Eleventh Circuit in Miami-Dade."""

from collections import defaultdict
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from typing_extensions import override

from juriscraper.AbstractSite import logger
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


class Site(OpinionSiteLinear):
    checkpoint_published_originals = True
    publisher_metadata_authoritative = True
    assess_pdf_text_density = True
    publisher_timezone = ZoneInfo("America/New_York")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = "https://api.jud11.flcourts.org/api/appellate"
        self.status = "Published"
        self.expected_content_types.append("application/msword")

    @override
    def _process_html(self) -> None:
        if not isinstance(self.html, list) or not self.html:
            raise ValueError(
                "Miami-Dade appellate catalogue is missing or empty"
            )

        originals: dict[UUID, dict[str, str]] = {}
        identities: defaultdict[tuple[str, str, str], list[UUID]] = (
            defaultdict(list)
        )
        for row in self.html:
            if not isinstance(row, dict):
                raise ValueError("Invalid Miami-Dade appellate catalogue row")
            try:
                original = UUID(str(row["fileId"]))
                name = row["opinionCaseStyle"].strip()
                docket = row["opinionCaseNumber"].strip()
                stamp = datetime.fromisoformat(row["opinionFiledDate"])
                if not name or not docket or stamp.tzinfo is None:
                    raise ValueError("Incomplete dated filing identity")
            except (AttributeError, KeyError, TypeError, ValueError):
                logger.warning(
                    "Miami-Dade appellate catalogue row %s skipped as incomplete",
                    row.get("id"),
                )
                continue

            filed = (
                stamp.astimezone(self.publisher_timezone).date().isoformat()
            )
            case = {
                "name": name,
                "docket": docket,
                "date": filed,
                "url": f"{self.url}/view/{original}",
            }
            if original in originals:
                if originals[original] != case:
                    raise ValueError(
                        f"Conflicting Miami-Dade filing metadata for original {original}"
                    )
                continue
            originals[original] = case
            identity = (
                docket.casefold(),
                filed,
                " ".join(name.casefold().split()),
            )
            identities[identity].append(original)

        for matches in identities.values():
            if len(matches) != 1:
                logger.warning(
                    "Miami-Dade appellate catalogue skipped an ambiguous filing"
                    " with multiple originals: %s",
                    ", ".join(str(original) for original in matches),
                )
                continue
            self.cases.append(originals[matches[0]])

        if not self.cases:
            raise ValueError(
                "Miami-Dade catalogue had no identifiable filings"
            )
