"""Windows desktop setup and launcher for the local coaching web app."""

from __future__ import annotations

import json
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path
from tkinter import Button, Entry, Label, StringVar, Tk, filedialog, messagebox, ttk

from keyring.errors import KeyringError

from coach.credentials import get_api_key, set_api_key

PORT = 8443
PROVIDERS = ("deepseek", "openai", "anthropic", "echo")


def settings_path() -> Path:
    root = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "HoldMyHorses"
    root.mkdir(parents=True, exist_ok=True)
    return root / "settings.json"


def load_preferences() -> dict[str, str]:
    path = settings_path()
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(not isinstance(key, str) for key in data):
        raise ValueError(f"Invalid desktop settings file: {path}")
    return {key: value for key, value in data.items() if isinstance(value, str)}


def save_preferences(values: dict[str, str]) -> None:
    path = settings_path()
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(values, indent=2), encoding="utf-8")
    temporary.replace(path)


def configure_environment(values: dict[str, str]) -> None:
    provider = values["provider"]
    os.environ["COACH_LLM_PROVIDER"] = provider
    os.environ["COACH_WORKSPACE"] = values.get("workspace", str(Path.home()))
    os.environ["COACH_NOTES"] = values.get("notes", "")
    app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "HoldMyHorses"
    os.environ["COACH_DATA_DIR"] = str(app_data / "data")
    if provider == "deepseek":
        os.environ["COACH_DEEPSEEK_MODEL"] = values.get("model", "deepseek-flash")
        os.environ["COACH_DEEPSEEK_BASE_URL"] = values.get("base_url", "https://api.deepseek.com")
        os.environ["COACH_DEEPSEEK_API_KEY_HEADER"] = values.get("key_header", "Authorization")
    elif provider == "openai":
        os.environ["COACH_OPENAI_MODEL"] = values.get("model", "gpt-6-luna")
        os.environ["COACH_OPENAI_BASE_URL"] = values.get("base_url", "https://api.openai.com/v1")
        os.environ["COACH_OPENAI_API_KEY_HEADER"] = values.get("key_header", "api-key")
    elif provider == "anthropic":
        os.environ["COACH_ANTHROPIC_MODEL"] = values.get("model", "claude-opus-5-5")


def run() -> None:
    root = Tk()
    root.title("Hold my horses setup")
    root.resizable(False, False)
    try:
        values = load_preferences()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        messagebox.showerror("Settings error", str(exc), parent=root)
        values = {}

    provider = StringVar(value=values.get("provider", "deepseek"))
    model = StringVar(value=values.get("model", "deepseek-flash"))
    base_url = StringVar(value=values.get("base_url", "https://api.deepseek.com"))
    saved_key_header = values.get("key_header")
    if provider.get() == "openai" and saved_key_header in {None, "Authorization"}:
        saved_key_header = "api-key"
    key_header = StringVar(value=saved_key_header or "Authorization")
    workspace = StringVar(value=values.get("workspace", str(Path.home())))
    notes = StringVar(value=values.get("notes", ""))
    api_key = StringVar()
    root.columnconfigure(1, weight=1)

    Label(root, text="Model provider").grid(row=0, column=0, sticky="w", padx=10, pady=6)
    provider_box = ttk.Combobox(root, textvariable=provider, values=PROVIDERS, state="readonly", width=36)
    provider_box.grid(row=0, column=1, sticky="ew", padx=10, pady=6)
    Label(root, text="Model").grid(row=1, column=0, sticky="w", padx=10, pady=6)
    Entry(root, textvariable=model, width=40).grid(row=1, column=1, sticky="ew", padx=10, pady=6)
    Label(root, text="API base URL").grid(row=2, column=0, sticky="w", padx=10, pady=6)
    Entry(root, textvariable=base_url, width=40).grid(row=2, column=1, sticky="ew", padx=10, pady=6)
    Label(root, text="API key header (e.g. api-key)").grid(
        row=3, column=0, sticky="w", padx=10, pady=6
    )
    Entry(root, textvariable=key_header, width=40).grid(row=3, column=1, sticky="ew", padx=10, pady=6)
    Label(root, text="API key (saved in Windows Credential Manager)").grid(
        row=4, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 2)
    )
    Entry(root, textvariable=api_key, show="*", width=50).grid(
        row=5, column=0, columnspan=2, sticky="ew", padx=10, pady=4
    )

    def folder_row(row: int, title: str, variable: StringVar, *, multiple: bool = False) -> None:
        Label(root, text=title).grid(row=row, column=0, sticky="w", padx=10, pady=6)
        Entry(root, textvariable=variable, width=40).grid(row=row, column=1, sticky="ew", padx=10, pady=6)

        def browse() -> None:
            selected = filedialog.askdirectory(parent=root, title=title)
            if selected:
                variable.set(f"{variable.get()},{selected}" if multiple and variable.get() else selected)

        Button(root, text="Browse…", command=browse).grid(row=row, column=2, padx=(0, 10), pady=6)

    folder_row(6, "Workspace folder", workspace)
    folder_row(7, "Notes folder (optional)", notes, multiple=True)
    status = Label(root, text="API key is stored locally in Windows Credential Manager.", anchor="w")
    status.grid(row=8, column=0, columnspan=3, sticky="ew", padx=10, pady=6)

    def update_provider(*_args) -> None:
        defaults = {
            "deepseek": ("deepseek-flash", "https://api.deepseek.com", "Authorization"),
            "openai": ("gpt-6-luna", "https://api.openai.com/v1", "api-key"),
            "anthropic": ("claude-opus-5-5", "", "Authorization"),
            "echo": ("", "", "Authorization"),
        }
        current_model, current_url, current_header = defaults[provider.get()]
        model.set(current_model)
        base_url.set(current_url)
        key_header.set(current_header)

    provider_box.bind("<<ComboboxSelected>>", update_provider)

    def launch() -> None:
        selected_provider = provider.get()
        key = api_key.get()
        chosen = {
            "provider": selected_provider,
            "model": model.get().strip(),
            "base_url": base_url.get().strip(),
            "key_header": key_header.get().strip()
            or ("api-key" if selected_provider == "openai" else "Authorization"),
            "workspace": workspace.get().strip(),
            "notes": notes.get().strip(),
        }
        if selected_provider in {"deepseek", "openai"} and not chosen["base_url"]:
            messagebox.showerror("API base URL required", "Enter an API base URL.", parent=root)
            return
        try:
            if selected_provider != "echo" and not (key or get_api_key(selected_provider)):
                messagebox.showerror(
                    "API key required", "Enter an API key for the selected provider.", parent=root
                )
                return
            if key and selected_provider != "echo":
                set_api_key(selected_provider, key)
            save_preferences(chosen)
            configure_environment(chosen)
            start_server(root, status)
            api_key.set("")
        except (OSError, RuntimeError, ValueError, KeyringError) as exc:
            messagebox.showerror("Could not start Hold my horses", str(exc), parent=root)

    Button(root, text="Launch coach", command=launch).grid(row=9, column=0, columnspan=3, pady=10)
    root.mainloop()


def start_server(root: Tk, status: Label) -> None:
    import uvicorn

    from coach.config import get_settings
    from coach.tls import certificate
    from coach.web.app import create_app

    settings = get_settings()
    cert, key = certificate(settings)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            host="127.0.0.1",
            port=PORT,
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
            log_config=None,
            access_log=False,
        )
    )
    thread = threading.Thread(target=server.run, name="coach-web", daemon=True)
    thread.start()
    status.configure(text="Starting local web app…")

    def wait_until_ready(deadline: float) -> None:
        if not thread.is_alive():
            status.configure(text="The web server stopped unexpectedly.")
            return
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=0.2):
                status.configure(
                    text="Running at https://127.0.0.1:8443 — accept the local certificate warning once."
                )
                webbrowser.open("https://127.0.0.1:8443")
                return
        except OSError:
            if time.monotonic() >= deadline:
                status.configure(text="The web server did not start. Check the setup and try again.")
                return
            root.after(250, lambda: wait_until_ready(deadline))

    root.after(100, lambda: wait_until_ready(time.monotonic() + 30))


if __name__ == "__main__":
    run()
