import pytest
from shared import NAMES, app, get


@pytest.mark.parametrize("name", ["settlement", "bank"])
def test_an_address_outside_the_allowlist_is_refused(name):
    assert app(name, "/healthz")[0] == 403


def test_storage_refuses_an_address_outside_the_allowlist():
    status, _, body = get(f"https://{NAMES['storage']}.blob.core.windows.net/payments?restype=container&comp=list")
    assert status == 403 and "<Blob>" not in body
