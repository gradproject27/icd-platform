"""The guard in tests/conftest.py: a huge value must not become a huge test name (a 2 MB name
stopped the CI log on 29 December 2026)."""

from types import SimpleNamespace

import pytest

from tests.conftest import MAX_TEST_NAME, pytest_collection_modifyitems


def test_a_test_with_a_huge_name_stops_the_run_and_is_not_printed_whole():
    item = SimpleNamespace(nodeid="tests/x.py::test_big[" + "x" * 2_097_153 + "]")
    with pytest.raises(pytest.UsageError, match="pytest.param") as refused:
        pytest_collection_modifyitems([item])
    assert len(str(refused.value)) < 400


def test_every_name_of_this_run_is_short(request):
    assert max(len(item.nodeid) for item in request.session.items) <= MAX_TEST_NAME
