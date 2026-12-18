"""Hold my horses: an in-house personal AI coach."""

__version__ = "0.1.0"


def main() -> None:
    from coach.cli import app

    app()
