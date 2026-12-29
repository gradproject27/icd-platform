"""P0-04: every worker runs the expiry loop, and one at a time does the work."""

import os

import pytest

from app.db import get_engine
from app.response.expiry import only_one


def test_one_worker_at_a_time():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    with only_one(get_engine()) as first, only_one(get_engine()) as second:
        assert (first, second) == (True, False)
    with only_one(get_engine()) as again:
        assert again is True
