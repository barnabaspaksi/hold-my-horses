import keyring
import pytest
from keyring.errors import KeyringError, NoKeyringError

from coach.credentials import get_api_key


@pytest.mark.parametrize("error", [NoKeyringError("No recommended backend"), KeyringError("backend failed")])
def test_get_api_key_returns_none_when_keyring_unavailable(monkeypatch, error):
    def raise_error(_service, _user):
        raise error

    monkeypatch.setattr(keyring, "get_password", raise_error)

    assert get_api_key("deepseek") is None
