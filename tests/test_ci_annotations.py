"""The GitHub Actions failure annotations written by ``tests/conftest.py``."""

from tests.conftest import gha_escape


def test_message_escaping_keeps_one_line():
    assert gha_escape("50% done\r\nnext line") == "50%25 done%0D%0Anext line"


def test_property_escaping_also_covers_separators():
    assert gha_escape("tests/a.py::test_x, retry", is_property=True) == "tests/a.py%3A%3Atest_x%2C retry"


def test_message_escaping_leaves_separators_alone():
    assert gha_escape("a:b,c") == "a:b,c"
