import xml.etree.ElementTree as ET

import pytest

from anvil.core.logging import mask_secrets
from anvil.core.urlnorm import (
    URLValidationError,
    normalize_ado_org_url,
    normalize_jira_base_url,
    normalize_target_url,
    parse_ado_reference,
    parse_jira_reference,
)
from anvil.integrations.textfmt import adf_document, adf_to_text, ado_steps_xml, html_to_text


def test_full_board_url_is_reduced_to_the_jira_site():
    url = "https://your-team.atlassian.net/jira/software/projects/KAN/boards"
    assert normalize_jira_base_url(url) == "https://your-team.atlassian.net"


def test_jira_needs_https():
    with pytest.raises(URLValidationError):
        normalize_jira_base_url("http://example.atlassian.net")


def test_ado_org_url_keeps_only_the_organization():
    assert (
        normalize_ado_org_url("https://dev.azure.com/your-org/your-project/_boards") == "https://dev.azure.com/your-org"
    )
    with pytest.raises(URLValidationError):
        normalize_ado_org_url("https://dev.azure.com/")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("KAN-12", {"kind": "issue", "key": "KAN-12"}),
        ("https://x.atlassian.net/browse/KAN-7", {"kind": "issue", "key": "KAN-7"}),
        ("https://x.atlassian.net/jira/software/projects/KAN/boards/3", {"kind": "board", "id": 3}),
        (
            "https://x.atlassian.net/jira/software/projects/KAN/boards/3?selectedIssue=KAN-9",
            {"kind": "issue", "key": "KAN-9"},
        ),
        ("project = KAN", {"kind": "jql", "jql": "project = KAN"}),
        ("https://x.atlassian.net/issues/?filter=10001", {"kind": "filter", "id": 10001}),
        (
            "https://x.atlassian.net/jira/software/c/projects/KAN/issues?jql=project%20%3D%20KAN&filter=10001",
            {"kind": "jql", "jql": "project = KAN"},
        ),
        ("https://x.atlassian.net/browse/KAN-5", {"kind": "issue", "key": "KAN-5"}),
    ],
)
def test_jira_reference_parsing(text, expected):
    assert parse_jira_reference(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1969", {"kind": "work_item", "id": 1969}),
        ("https://dev.azure.com/o/p/_workitems/edit/12", {"kind": "work_item", "id": 12}),
        (
            "https://dev.azure.com/o/p/_queries/query/0f5c7e8a-1b2c-4d3e-8f90-123456789abc/",
            {"kind": "query", "id": "0f5c7e8a-1b2c-4d3e-8f90-123456789abc"},
        ),
        ("SELECT [System.Id] FROM WorkItems", {"kind": "wiql", "wiql": "SELECT [System.Id] FROM WorkItems"}),
    ],
)
def test_ado_reference_parsing(text, expected):
    assert parse_ado_reference(text) == expected


def test_adf_round_trip_to_text():
    doc = adf_document([("Steps", ["Open /login", "Click Sign in"]), ("Expected", "Products page")])
    text = adf_to_text(doc)
    assert "Steps" in text and "- Open /login" in text and "Products page" in text


def test_ado_steps_xml_is_valid_and_escaped():
    xml = ado_steps_xml([("Type <b>x</b> & submit", "Error shown"), ("Close", "")])
    root = ET.fromstring(xml)
    steps = root.findall("step")
    assert root.get("last") == "3" and len(steps) == 2
    assert steps[0].get("type") == "ValidateStep" and steps[1].get("type") == "ActionStep"
    assert steps[0].find("parameterizedString").text == "Type &lt;b&gt;x&lt;/b&gt; &amp; submit"


def test_html_to_text():
    assert html_to_text("<div><p>Hello</p><ul><li>One</li><li>Two</li></ul></div>") == "Hello\n- One\n- Two"


def test_secrets_are_masked_in_logs():
    line = "Authorization: Basic dXNlcjp0b2tlbg== api_key=sk-abcdefghijk password: hunter22"
    masked = mask_secrets(line)
    assert "dXNlcjp0b2tlbg" not in masked and "sk-abcdefghijk" not in masked and "hunter22" not in masked


@pytest.mark.parametrize(
    "url", ['http://shop.test/"""', "http://shop.test/a b", "http://shop.test/<x>", "http://shop.test/a\\b"]
)
def test_target_url_with_characters_no_url_contains_is_refused(url):
    with pytest.raises(URLValidationError):
        normalize_target_url(url)


def test_ordinary_target_urls_are_still_accepted():
    assert normalize_target_url("127.0.0.1:8765") == "http://127.0.0.1:8765"
    assert normalize_target_url("https://staging.example.com/app/") == "https://staging.example.com/app"


def test_a_jira_filter_link_without_a_number_is_explained():
    with pytest.raises(URLValidationError, match="filter number"):
        parse_jira_reference("https://x.atlassian.net/issues/?filter=allissues")
