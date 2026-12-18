"""Voice handled by the browser's Web Speech API. Zero install, near-zero delay.

The page does recognition and speech; the server only sees text. Server-side
providers (faster-whisper, Piper, cloud voices) implement the same Protocols
with client_side = False.
"""


class BrowserSTT:
    name = "browser"
    client_side = True

    def transcribe(self, audio: bytes, mime_type: str) -> str:
        raise NotImplementedError("browser STT runs in the page; the server receives text")


class BrowserTTS:
    name = "browser"
    client_side = True

    def synthesize(self, text: str) -> bytes | None:
        return None
