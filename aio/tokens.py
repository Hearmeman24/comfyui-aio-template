"""Tokens live in this process's memory only, never on disk or in a URL we store."""
import re

KINDS = ("hf", "civitai", "openrouter")
_SHAPE = re.compile(r"[\x21-\x7e]{8,512}")


class Tokens:
    def __init__(self):
        self._values: dict[str, str] = {}

    def set(self, kind: str, value: str) -> None:
        if kind not in KINDS:
            raise ValueError("Unknown token type.")
        value = (value or "").strip()
        if not _SHAPE.fullmatch(value):
            raise ValueError("That does not look like a token. Paste it again without spaces.")
        self._values[kind] = value

    def clear(self, kind: str) -> None:
        self._values.pop(kind, None)

    def get(self, kind: str) -> str | None:
        return self._values.get(kind)

    def public(self) -> dict:
        return {k: {"set": k in self._values, "last4": self._values[k][-4:] if k in self._values else None}
                for k in KINDS}
