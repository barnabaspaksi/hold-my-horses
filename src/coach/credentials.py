"""Secret storage for the desktop launcher."""

SERVICE_NAME = "HoldMyHorses"


def get_api_key(provider: str) -> str | None:
    """Read a provider key from the operating system credential store.

    Return None when no usable keyring backend is available (for example
    ``NoKeyringError`` on headless Linux). Windows Credential Manager is
    unchanged when a backend is present.
    """
    import keyring
    from keyring.errors import KeyringError

    try:
        return keyring.get_password(SERVICE_NAME, provider)
    except KeyringError:
        return None


def set_api_key(provider: str, api_key: str) -> None:
    """Write a provider key to the operating system credential store."""
    import keyring

    keyring.set_password(SERVICE_NAME, provider, api_key)

