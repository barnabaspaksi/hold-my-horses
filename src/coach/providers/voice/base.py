from typing import Protocol, runtime_checkable


@runtime_checkable
class STTProvider(Protocol):
    name: str
    #: True when speech is recognised in the browser and only text reaches the server.
    client_side: bool

    def transcribe(self, audio: bytes, mime_type: str) -> str: ...


@runtime_checkable
class TTSProvider(Protocol):
    name: str
    client_side: bool

    def synthesize(self, text: str) -> bytes | None:
        """Return audio bytes, or None when the browser speaks the text itself."""
        ...
