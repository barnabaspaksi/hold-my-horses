"""Check that the local config and plug-ins can start the coach."""

from dataclasses import dataclass
from pathlib import Path

from coach.coach import _llm_provider_name, parse_context_sources
from coach.config import Settings
from coach.packs import list_packs, load_asset_pack, load_pack
from coach.plugins import REGISTRY, PluginError
from coach.scheduler import scheduler_for


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def run_checks(settings: Settings, *, env_example: Path | None = None) -> list[Check]:
    example = env_example or Path(".env.example")
    if env_example is None and not example.is_file():
        example = settings.packs_dir.parent / ".env.example"
    checks = [
        _env_example(example),
        _packs(settings),
        _assets(settings),
        _llm(settings),
        _voice(settings),
        _data_dir(settings),
        _context(settings),
        _scheduler(settings),
    ]
    return checks


def _env_example(path: Path) -> Check:
    if path.is_file():
        return Check("env example", True, f"{path} is present")
    return Check("env example", False, f"{path} is missing")


def _packs(settings: Settings) -> Check:
    if not settings.packs_dir.is_dir():
        return Check("job packs", False, f"packs folder missing: {settings.packs_dir}")
    packs = list_packs(settings.packs_dir)
    if not packs:
        return Check("job packs", False, f"no pack.yaml files in {settings.packs_dir}")
    chosen = settings.pack if settings.pack in packs else packs[0]
    try:
        persona = load_pack(settings.packs_dir, chosen)
    except (OSError, ValueError) as exc:
        return Check("job packs", False, str(exc))
    return Check("job packs", True, f"{len(packs)} packs, default {persona.name}")


def _assets(settings: Settings) -> Check:
    try:
        pack = load_asset_pack(settings.assets_dir, settings.asset_pack)
    except (OSError, ValueError, FileNotFoundError) as exc:
        return Check("asset pack", False, str(exc))
    avatar = pack.path("avatar")
    if avatar is None or not avatar.is_file():
        return Check("asset pack", False, f"{settings.asset_pack} has no avatar file")
    return Check("asset pack", True, settings.asset_pack)


def _llm(settings: Settings) -> Check:
    requested = settings.llm_provider
    if requested not in REGISTRY.names("llm"):
        return Check("llm", False, f"unknown provider {requested!r}")
    effective = _llm_provider_name(requested)
    try:
        provider = REGISTRY.create("llm", effective)
    except (PluginError, RuntimeError, ImportError) as exc:
        return Check("llm", False, str(exc))
    if effective != requested:
        return Check(
            "llm",
            True,
            f"{requested} has no API key, so the coach will use {provider.name}",
        )
    return Check("llm", True, provider.name)


def _voice(settings: Settings) -> Check:
    try:
        stt = REGISTRY.create("stt", settings.stt_provider)
        tts = REGISTRY.create("tts", settings.tts_provider)
    except (PluginError, RuntimeError, ImportError) as exc:
        return Check("voice", False, str(exc))
    return Check("voice", True, f"stt {stt.name}, tts {tts.name}")


def _data_dir(settings: Settings) -> Check:
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        probe = settings.data_dir / ".doctor-write"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return Check("data folder", False, str(exc))
    return Check("data folder", True, str(settings.data_dir))


def _context(settings: Settings) -> Check:
    if not settings.context_sources.strip():
        return Check("context", True, "workspace projects and notes, or the demo notes")
    try:
        sources = parse_context_sources(settings.context_sources)
    except (PluginError, OSError, ValueError) as exc:
        return Check("context", False, str(exc))
    return Check("context", True, f"{len(sources)} sources")


def _scheduler(settings: Settings) -> Check:
    try:
        scheduler = scheduler_for(settings.review_scheduler)
    except KeyError as exc:
        return Check("review scheduler", False, str(exc))
    return Check("review scheduler", True, scheduler.name)
