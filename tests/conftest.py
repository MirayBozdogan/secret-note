import pytest
from moto import mock_aws

import handler
import local


@pytest.fixture(autouse=True)
def table(monkeypatch):
    for name, value in local.FAKE_AWS.items():
        monkeypatch.setenv(name, value)
    with mock_aws():
        local.create_table()
        handler.table.cache_clear()
        yield handler.table()
    handler.table.cache_clear()
