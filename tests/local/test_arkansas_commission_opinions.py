from datetime import date

import pytest
from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.importer import build_module_list
from juriscraper.opinions.united_states.state import arkworkcompcom, arkworkcompcom_fc


def listing_row(docket="H506540 &amp; H507029", day="December 03, 2026", host="www.labor.arkansas.gov"):
    return (
        f'<li><a href="https://{host}/wp-content/uploads/official.pdf">'
        f"VICK VS. MARTIN BROWER CO., LLC<br>AWCC# {docket}<br>{day}</a></li>"
    )


def parsed_site(module, rows):
    site = module.Site()
    site.html = html.fromstring(f'<ul class="month-list">{rows}</ul>')
    site._process_html()
    return site


def native_item(site):
    row = site.cases[0]
    return {
        "download_urls": row["url"],
        "docket_numbers": row["docket"],
        "case_dates": row["date"],
        "case_names": row["name"],
        "precedential_statuses": row["status"],
    }


def cover(day="3 December 2026", claim="H506540 & H507029", party="JASPER L. VICK",
          role="ADMINISTRATIVE LAW JUDGE", notice=""):
    return f"""{notice}
    BEFORE THE ARKANSAS WORKERS’ COMPENSATION COMMISSION
    WCC NOS. {claim}
    {party}, EMPLOYEE CLAIMANT
    MARTIN BROWER CO., LLC, EMPLOYER RESPONDENT
    OPINION FILED {day}
    Hearing before the {role}
    """


def test_arkansas_source_filing_month_omission_needs_exact_dated_filename():
    row = listing_row(docket="H506540").replace("official.pdf", "VICK_H506540_20261203.pdf")
    site = parsed_site(arkworkcompcom, row)
    item = native_item(site)
    text = cover(day="DEEMBER 3, 2026", claim="H506540")
    assert site.identify_publisher_document(item, text) == ("H506540", date(2026, 12, 3))
    for altered in (text.replace("3, 2026", "4, 2026"), text.replace("DEEMBER", "NOVMBER"),
                    text.replace("H506540", "H506541")):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, altered)
    other = native_item(parsed_site(arkworkcompcom, listing_row(docket="H506540")))
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(other, text)


def test_arkansas_issuer_apostrophe_spacing_is_not_an_identity_conflict():
    site = parsed_site(arkworkcompcom, listing_row(docket="H506540"))
    item = native_item(site)
    text = cover(claim="H506540").replace("WORKERS’ COMPENSATION", "WORKERS’COMPENSATION")
    assert site.identify_publisher_document(item, text) == ("H506540", date(2026, 12, 3))
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(item, text + "\fVICK - H506541\nWrong claim page")


def test_arkansas_joint_claims_and_canonical_original():
    site = parsed_site(arkworkcompcom, listing_row())
    item = native_item(site)
    assert site.request_delay == 10
    assert item["download_urls"] == "https://labor.arkansas.gov/wp-content/uploads/official.pdf"
    assert site.publisher_original_aliases(item["download_urls"]) == (
        "https://www.labor.arkansas.gov/wp-content/uploads/official.pdf",
    )
    assert site.identify_publisher_document(item, cover()) == ("H506540 & H507029", date(2026, 12, 3))
    assert item["precedential_statuses"] == "Unknown"
    assert site.publisher_checkpoint_matches(item["download_urls"], item["docket_numbers"], item["case_dates"])


@pytest.mark.parametrize("module,role", [
    (arkworkcompcom, "ADMINISTRATIVE LAW JUDGE"),
    (arkworkcompcom_fc, "FULL COMMISSION"),
])
@pytest.mark.parametrize("label,claim", [
    ("AWCC NO.:", "H506540"),
    ("AWCC NOS.", "H506540 & H507029"),
])
def test_arkansas_awcc_number_requires_exact_identity(module, role, label, claim):
    site = parsed_site(module, listing_row(docket=claim.replace("&", "&amp;")))
    original = cover(claim=claim, role=role).replace("WCC NOS.", label)
    assert site.identify_publisher_document(native_item(site), original) == (
        claim, date(2026, 12, 3)
    )
    for conflict in (
        original.replace(label, "X" + label),
        original.replace(label, "AWCC EXHIBIT NO."),
        original.replace("H506540", "H506541"),
        original.replace("December 2026", "December 2025"),
        original.replace("VICK", "JONES"),
        original.replace(role, "UNRELATED ISSUER"),
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(native_item(site), conflict)


def test_arkansas_claim_numero_sign_checks_identity_and_date():
    site = parsed_site(arkworkcompcom, listing_row(docket="H506540"))
    item = native_item(site)
    original = cover(claim="H506540").replace("WCC NOS.", "CLAIM №")
    assert site.identify_publisher_document(item, original) == (
        "H506540", date(2026, 12, 3)
    )
    for conflict in (
        original.replace("CLAIM №", "EXHIBIT №"),
        original.replace("H506540", "H506541"),
        original.replace("December 2026", "December 2025"),
        original.replace("VICK", "JONES"),
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, conflict)


def test_arkansas_day_first_filing_header_accepts_joined_day_and_month():
    site = parsed_site(arkworkcompcom, listing_row(day="November 18, 2026"))
    assert site.identify_publisher_document(
        native_item(site), cover(day="18NOVEMBER 2026")
    ) == ("H506540 & H507029", date(2026, 11, 18))


@pytest.mark.parametrize("changes", [
    {"day": "December 03, 2027"}, {"day": "December 11, 2026"},
    {"day": "3DECEMBER 2027"}, {"day": "13DECEMBER 2026"},
    {"claim": "H506540"}, {"party": "DIFFERENT CLAIMANT"}, {"role": "FULL COMMISSION"},
])
def test_arkansas_conflicting_originals_are_held(changes):
    site = parsed_site(arkworkcompcom, listing_row())
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(native_item(site), cover(**changes))


def test_arkansas_holds_broken_publisher_links_and_preserves_publication_status():
    bad_row = listing_row(host="example.com").replace("official.pdf", "alternate.pdf")
    site = parsed_site(arkworkcompcom_fc, bad_row + listing_row())
    assert site.publisher_original_hold_count == 1
    item = native_item(site)
    assert site.identify_publisher_document(item, cover(role="FULL COMMISSION", notice="NOT DESIGNATED FOR PUBLICATION"))
    assert item["precedential_statuses"] == "Unpublished"


def test_arkansas_conflicting_url_does_not_block_the_complete_register():
    valid = listing_row().replace("official.pdf", "other-original.pdf")
    conflict = listing_row(docket="H700100")
    site = parsed_site(arkworkcompcom_fc, listing_row() + conflict + listing_row() + valid)
    assert site.publisher_original_hold_count == 1
    assert set(site.listed) == {"https://labor.arkansas.gov/wp-content/uploads/other-original.pdf"}


def test_arkansas_three_claims_match_independent_of_order_and_punctuation():
    site = parsed_site(arkworkcompcom, listing_row(docket="H601000, H501000, &amp; H502000"))
    item = native_item(site)
    assert site.identify_publisher_document(
        item, cover(claim="H501000 and H502000 and H601000")
    ) == ("H501000 & H502000 & H601000", date(2026, 12, 3))
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(
            item, cover(claim="H501000, H502000, & H502000")
        )


def test_native_national_sweep_discovers_both_arkansas_commission_sources():
    modules = build_module_list("juriscraper.opinions.united_states")
    assert modules.count(arkworkcompcom.__name__) == 1
    assert modules.count(arkworkcompcom_fc.__name__) == 1


@pytest.mark.parametrize("label", ["AWCC №", "AWCC FILE №"])
def test_commission_number_symbol(label):
    site = parsed_site(arkworkcompcom, listing_row(docket="H506540"))
    body = cover(claim="H506540").replace("WCC NOS.", label).replace("OPINION FILED", "OPINION & ORDER FILED")
    assert site.identify_publisher_document(native_item(site), body)[0] == "H506540"
    for other in ["EXHIBIT №", "XAWCC №", "AWCC EXHIBIT №"]:
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(native_item(site), body.replace(label, other))


def test_signed_chief_title_requires_matching_hearing_officer_and_role():
    site = parsed_site(arkworkcompcom, listing_row())
    hearing = cover(role="Chief Administrative Law A. Judge-Smith on December 1").replace(
        "before the Chief", "before Chief"
    )
    signed = hearing + "record " * 600 + (
        "IT IS SO ORDERED.\n_______\nHonorable A. Judge-Smith\nChief Administrative Law Judge\n16\f"
    )
    assert site.identify_publisher_document(native_item(site), signed)[1] == date(2026, 12, 3)
    for conflict in (
        hearing, signed.replace("Honorable A.", "Honorable B."),
        signed.replace("IT IS SO ORDERED.", "Quoted opinion"),
        signed.replace("3 December", "4 December"), signed.replace("H506540", "H506541"),
        signed + "Further proceedings", signed.replace("Law A.", "Law B."),
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(native_item(site), conflict)
    full = parsed_site(arkworkcompcom_fc, listing_row())
    with pytest.raises(InvalidDocumentError):
        full.identify_publisher_document(native_item(full), signed)


def test_caption_wrap_preserves_both_parties_and_claim_field():
    wrapped = listing_row().replace("VS. MARTIN BROWER", "VS.MARTIN<br>BROWER")
    site = parsed_site(arkworkcompcom_fc, wrapped)
    assert site.cases[0]["name"] == "VICK v. MARTIN BROWER CO., LLC"
    assert site.cases[0]["docket"] == "H506540 & H507029"
    for conflict in ("AWCC# H123456", "ALPHA VS. BETA", "May 3, 2024", "<span>editorial</span>"):
        with pytest.raises(InvalidDocumentError):
            parsed_site(arkworkcompcom, wrapped.replace("BROWER CO., LLC", conflict))


@pytest.mark.parametrize("module,role", [
    (arkworkcompcom, "ADMINISTRATIVE LAW JUDGE"),
    (arkworkcompcom_fc, "FULL COMMISSION"),
])
def test_review_hold_excludes_only_the_reviewed_upload(monkeypatch, module, role):
    held = "/wp-content/uploads/held original.pdf"
    monkeypatch.setattr(arkworkcompcom, "REVIEW_HOLDS", frozenset({held}))
    first = listing_row().replace("official.pdf", "held%20original.pdf")
    alias = first.replace("www.labor", "labor")
    sibling = listing_row()
    site = parsed_site(module, first + alias + sibling)
    assert len(site.listed) == 2
    assert site.publisher_original_hold_count == 1
    assert len(site.cases) == 1
    item = native_item(site)
    assert item["download_urls"].endswith("/official.pdf")
    docket, day = site.identify_publisher_document(item, cover(role=role))
    assert site.publisher_checkpoint_matches(item["download_urls"], docket, day)
    for host in ("labor.arkansas.gov", "www.labor.arkansas.gov"):
        for path in (held, held.replace(" ", "%20"), held.replace("held ", "%68eld%20")):
            url = f"https://{host}{path}"
            assert not site.publisher_checkpoint_matches(url, docket, day)
            with pytest.raises(InvalidDocumentError, match="requires review"):
                site.identify_publisher_document(dict(item, download_urls=url), cover(role=role))
    item.pop("download_urls")
    with pytest.raises(InvalidDocumentError, match="requires review"):
        site.identify_publisher_document(item, cover(role=role))


def test_all_held_register_reports_an_error(monkeypatch):
    path = "/wp-content/uploads/official.pdf"
    monkeypatch.setattr(arkworkcompcom, "REVIEW_HOLDS", frozenset({path}))
    with pytest.raises(InvalidDocumentError, match="no verified listing rows"):
        parsed_site(arkworkcompcom, listing_row())


def test_reviewed_ledger_does_not_block_later_orders():
    assert arkworkcompcom.original_on_hold(
        "https://labor.arkansas.gov/wp-content/uploads/PARTAIN_KAYLA_H507508_20260915.pdf"
    )
    assert not arkworkcompcom.original_on_hold(
        "https://labor.arkansas.gov/wp-content/uploads/PARTAIN_KAYLA_H507508_20260922.pdf"
    )


@pytest.mark.parametrize("module,role,label,heading", [
    (arkworkcompcom, "ADMINISTRATIVE LAW JUDGE", "CLAIM NOS.:", "NUNC PRO TUNC ORDER ENTERED"),
    (arkworkcompcom, "ADMINISTRATIVE LAW JUDGE", "CLAIM №s", "OPINION & ORDER FILED"),
    (arkworkcompcom_fc, "FULL COMMISSION", "FILE NO.", "ORDER FILED"),
])
def test_commission_caption_precedes_referenced_order(module, role, label, heading):
    site = parsed_site(module, listing_row())
    original = cover(role=role).replace("WCC NOS.", label).replace("OPINION FILED", heading)
    original += "This amends my Opinion filed December 1, 2026 on Claim № H506540."
    item = native_item(site)
    assert site.identify_publisher_document(item, original) == ("H506540 & H507029", date(2026, 12, 3))
    for conflict in (
        original.replace("3 December", "2 December"),
        original.replace("H507029", "H507030"),
        original.replace(label, "EXHIBIT NO.") + " WCC NOS. H506540 & H507029",
        original.replace(role, "UNKNOWN") + "\f" + role,
        original.replace("3 December", "33 December"),
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, conflict)


@pytest.mark.parametrize("header", [
    "Vick – H5065400", "VICK- H506541", "VICK, AWCC No. H506541",
    "Vick — H506540 & H507030", "VICK – H506540, H507030",
])
def test_commission_repeated_claim_headers(header):
    site = parsed_site(arkworkcompcom, listing_row())
    item = native_item(site)
    valid = cover() + "\f VICK – H507029\nSee Smith – H123456.\fClaim H123456 was cited.\n"
    assert site.identify_publisher_document(item, valid) == ("H506540 & H507029", date(2026, 12, 3))
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(item, valid + "\f\n  " + header + "\nOrder text")


@pytest.mark.parametrize("name", [
    "GILMORE_TC_H406302_20250811.pdf", "CALLOWAY_JUSTIN_H204853_20240723.pdf",
])
def test_conflicting_page_ledger(name):
    url = f"https://www.labor.arkansas.gov/wp-content/uploads/{name}"
    assert arkworkcompcom.original_on_hold(url)
    assert not arkworkcompcom.original_on_hold(url.replace(".pdf", "_later.pdf"))


def test_joint_claim_blocks_each_require_the_same_claimant():
    site = parsed_site(arkworkcompcom, listing_row("H506540 &amp; H507029 &amp; H507030"))
    item = native_item(site)
    original = cover(claim="H506540 JASPER VICK, EMPLOYEE CLAIMANT\nCLAIM NOS. H507029/H507030")
    assert site.identify_publisher_document(item, original)[0] == item["docket_numbers"]
    for altered in (
        original.replace("JASPER VICK", "ALICE SMITH"),
        original.replace("JASPER L. VICK", "ALICE SMITH"),
        original.replace("H507030", "H507029"),
        original.replace("/H507030", ""),
        original + "\fVICK - H506540/H507029/H507031    2",
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, altered)


def test_abbreviated_awcc_requires_same_signed_judge():
    site = parsed_site(arkworkcompcom, listing_row("H506540"))
    original = cover(claim="H506540").replace(
        "BEFORE THE ARKANSAS WORKERS’ COMPENSATION COMMISSION", "AWCC"
    ).replace("WCC NOS.", "CLAIM NO.:").replace(
        "before the ADMINISTRATIVE LAW JUDGE", "before Administrative Law Judge Jane Doe, on December 2"
    )
    signed = original + "\fVick H506540\nIT IS SO ORDERED. ____ Jane Doe Administrative Law Judge 2"
    assert site.identify_publisher_document(native_item(site), signed)[0] == "H506540"
    for altered in (
        original, signed.replace("AWCC", "OTHER"), signed.replace("Jane Doe,", "Jane Smith,"),
        signed.replace("Vick H506540", "Vick H506541"),
        signed.replace("IT IS SO ORDERED.", "Other"),
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(native_item(site), altered)


def test_dismissal_caption_cannot_borrow_a_date_from_the_body():
    site = parsed_site(arkworkcompcom, listing_row())
    original = cover().replace("OPINION FILED", "OPINION TO DISMISS WITHOUT PREJUDICE FILED")
    assert site.identify_publisher_document(native_item(site), original)[1] == date(2026, 12, 3)
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(
            native_item(site), original.replace("3 December", "unknown December") + " Opinion filed 3 December 2026"
        )
