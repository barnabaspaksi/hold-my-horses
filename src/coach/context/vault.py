"""Obsidian-style vault: markdown notes, searched like a local folder."""

from coach.context.folder import FolderSource


class VaultSource(FolderSource):
    name = "vault"

    def _files(self):
        for path in super()._files():
            if path.suffix.lower() == ".md" and ".obsidian" not in path.parts:
                yield path
