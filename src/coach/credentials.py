"""Secret storage for the desktop launcher."""

SERVICE_NAME = "HoldMyHorses"


def get_api_key(provider: str) -> str | None:
    """Read a provider key from the operating system credential store."""
    import keyring

    return keyring.get_password(SERVICE_NAME, provider)


def set_api_key(provider: str, api_key: str) -> None:
    """Write a provider key to the operating system credential store."""
    import keyring

    keyring.set_password(SERVICE_NAME, provider, api_key)

