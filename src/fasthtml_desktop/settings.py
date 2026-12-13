# [vendored from kuailexiaozixin/PPX (AGPL-3.0)]
# Adapted: package renamed ppx_py -> fasthtml_desktop, ppx.toml -> forge.toml; attribution preserved.
# Source: https://github.com/kuailexiaozixin/PPX
# 
"""Typed, instance-scoped FastHTML-Desktop project settings."""

from __future__ import annotations

import os
import platform
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Union

try:
    from packaging.version import InvalidVersion, Version
except ImportError:  # pragma: no cover - fallback when packaging is absent
    Version = None  # type: ignore
    InvalidVersion = ValueError  # type: ignore

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib  # type: ignore


class SettingsError(ValueError):
    """Raised when forge.toml is absent or invalid."""


# ---------------------------------------------------------------------------
# forge.toml 的已知键登记表（0.2.31 未知键校验的唯一事实来源）
# ---------------------------------------------------------------------------
# 之前 Settings.load 只挑已知键读、其余一律静默忽略——一个拼错的表名/键名
# （[stoarge] / stoargeFilenme）会让配置**静默失效**：存储写进默认文件名而不是
# 用户指定的那个，数据落到错误位置且毫无提示。Electron 生态的配置加载器对未知键
# 一律报错/警告，0.2.31 对齐这个口径。
#
# 键名清单由脚本从本文件所有 `.get("<key>", <default>)` 调用点逐一枚举得出，
# 与实现严格同步；新增配置项时必须同步更新此表（test_settings_unknown_keys.py
# 的 C11/C12 会锁住「表内键都在源码里真实读取」）。
_KNOWN_TABLES: dict[str, frozenset[str]] = {
    "project": frozenset({
        "name", "slug", "version", "identifier", "developer", "format",
        "description", "website", "windowsAppId",
    }),
    "window": frozenset({
        "widthRatio", "heightRatio", "minWidthRatio", "minHeightRatio",
        "backgroundColor", "resizable", "fullscreen", "alwaysOnTop",
        "confirmClose", "softwareRendering",
    }),
    "development": frozenset({"port"}),
    "storage": frozenset({"filename"}),
    "application": frozenset({"singleInstance"}),
    "applicationUpdate": frozenset({"enabled", "releaseUrl", "publicKey", "channel", "checkIntervalSeconds", "checkOnStartup"}),
    "compatibility": frozenset({"pythonApi", "javascriptApi", "dataSchema"}),
    "framework": frozenset({"python", "javascript", "channel", "releaseUrl"}),
    "python": frozenset({"modules"}),
    "paths": frozenset({"frontend", "resources", "assets"}),
    # 0.2.135: the narrow CSP opt-in. allowFastHtmlCdn lifts the self-only
    # policy ONLY for FastHTML's own jsdelivr defaults; default False.
    "csp": frozenset({"allowFastHtmlCdn"}),
    # 0.2.143: the declarative MCP role ([mcp] role = "..."). Validated at
    # load time against mcp/roles.py; unknown roles are refused with the list.
    "mcp": frozenset({"role"}),
    # 0.2.44：声明式能力表（对标 Tauri 的 capability 文件）。enabled 是
    # 能力组名列表——核心组（system/window/storage/applicationUpdate，见
    # application.CORE_API_GROUPS）或插件命名空间（0.2.43）。缺表 = 全开
    # （向后兼容）；enabled=[] = 全关（锁定姿态）。
    "capabilities": frozenset({"enabled"}),
    # 0.2.55: the Linux packager's output format. `linuxFormat` = "deb" (the
    # default, byte-for-byte the pre-0.2.55 behaviour) or "appimage" (Tauri's
    # portable format — no root, no dpkg toolchain).
    "packaging": frozenset({"linuxFormat", "specTemplate", "buildBackend", "devRunner", "instanceGuard", "appFactory"}),
}


def _nearest_known(key: str, known: frozenset[str]) -> str:
    """Closest known key by edit distance (a 3-line Levenshtein; keys are short)."""
    if key in known:
        return key
    best, best_cost = "", 1 << 30
    for candidate in known:
        previous = list(range(len(key) + 1))
        for i, ch in enumerate(candidate, start=1):
            current = [i]
            for j, prev_ch in enumerate(key, start=1):
                current.append(min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (ch != prev_ch),
                ))
            previous = current
        if previous[-1] < best_cost:
            best, best_cost = candidate, previous[-1]
    return best if best_cost <= max(2, len(key) // 2) else ""


def _reject_unknown_keys(raw: Mapping[str, Any]) -> None:
    """Raise SettingsError naming every unknown table/key in forge.toml.

    0.2.31: a silent config typo is worse than a loud one, because it makes the
    app *look* configured while writing to the default location. The error
    names each offender and, when there is a close known key, suggests it.
    """
    problems: list[str] = []
    for table_name, value in raw.items():
        known_table = _KNOWN_TABLES.get(table_name)
        if known_table is None:
            hint = _nearest_known(table_name, frozenset(_KNOWN_TABLES))
            problems.append(
                f"未知配置表 [{table_name}]" + (f"（是否想写 [{hint}]？）" if hint else "")
            )
            continue
        if not isinstance(value, Mapping):
            # 已知表名但值不是表（例如写成 `project = 1`）交给 _table() 报形状错。
            continue
        for key in value:
            if key not in known_table:
                hint = _nearest_known(str(key), known_table)
                problems.append(
                    f"未知配置项 [{table_name}].{key}"
                    + (f"（是否想写 {hint}？）" if hint else "")
                )
    if problems:
        raise SettingsError(
            "forge.toml 含未知配置项（拼写错误？）：" + "；".join(problems)
        )


_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{n}" for n in range(1, 10)),
    *(f"LPT{n}" for n in range(1, 10)),
}


@dataclass(frozen=True)
class ProjectSettings:
    name: str
    slug: str
    version: str
    identifier: str
    developer: str
    description: str
    website: str
    windows_app_id: str
    project_format: int


@dataclass(frozen=True)
class WindowSettings:
    width_ratio: float = 2 / 3
    height_ratio: float = 4 / 5
    min_width_ratio: float = 0.5
    min_height_ratio: float = 0.5
    resizable: bool = True
    fullscreen: bool = False
    always_on_top: bool = False
    confirm_close: bool = False
    background_color: str = "#FFFFFF"
    software_rendering: bool = False


@dataclass(frozen=True)
class DevelopmentSettings:
    port: int = 5173


@dataclass(frozen=True)
class StorageSettings:
    filename: str = "storage.json"


@dataclass(frozen=True)
class ApplicationUpdateSettings:
    enabled: bool = True
    release_url: str = ""
    # 0.2.54: the Ed25519 PUBLIC key (base64, 32 bytes) that signs update
    # artifacts. Empty (the default) keeps the SHA-256-only behaviour, so no app
    # is forced to adopt signing to keep updating. Tauri's updater requires a
    # key; here it is opt-in, and the private half lives in release CI.
    public_key: str = ""
    # 0.2.82: the update CHANNEL (stable / beta / nightly..., Tauri updater
    # parity). Empty or "stable" uses release_url verbatim. A non-stable
    # channel requires release_url to contain a {channel} placeholder, which
    # is substituted at check time — querying the stable endpoint while
    # believing you are on beta is the worst silent failure, so a missing
    # placeholder is a hard error, never a fallback.
    channel: str = ""
    # 0.2.87: scheduled update checks, in SECONDS. 0 (the default) disables
    # scheduling entirely — checks happen only when the UI calls
    # applicationUpdate.check(). >0 runs ApplicationUpdater.check() on a
    # daemon thread at that cadence and emits applicationUpdate.available.
    check_interval_seconds: int = 0
    # 0.2.96: when True (and scheduling is enabled), the first scheduled
    # check runs immediately at thread start instead of after one interval.
    check_on_startup: bool = False


@dataclass(frozen=True)
class ApplicationSettings:
    single_instance: bool = True


@dataclass(frozen=True)
class CompatibilitySettings:
    python_api: str = "1.0"
    javascript_api: str = "1.0"
    data_schema: str = "1"


@dataclass(frozen=True)
class FrameworkSettings:
    python: str = "0.1.0"
    javascript: str = "0.1.0"
    channel: str = "stable"
    release_url: str = ""


@dataclass(frozen=True)
class PythonSettings:
    modules: tuple[str, ...] = ("api.api",)


@dataclass(frozen=True)
class PathSettings:
    frontend: str = "gui"
    resources: str = "api/resources"
    assets: str = "forge/assets"


@dataclass(frozen=True)
class CapabilitySettings:
    """0.2.44: the declarative capability gate (Tauri capability-file parity).

    ``enabled`` is the list of capability-group names that are granted:
    - ``None`` (the table or the key is absent) means **all** — the default,
      byte-for-byte unchanged from pre-0.2.44;
    - ``()`` (``enabled = []``) is the locked-down posture: no core API, only
      the app's own @api_method methods.
    """
    enabled: tuple[str, ...] | None = None


@dataclass(frozen=True)
class PackagingSettings:
    """0.2.55: packager options (Tauri's ``bundle.targets`` parity, first slice).

    ``linux_format`` selects the Linux output:
    - ``"deb"`` (the default) — the pre-0.2.55 behaviour, unchanged for every app;
    - ``"appimage"`` — the portable format Tauri also emits; needs no root and no
      dpkg toolchain, so Arch/Fedora users and Debian-less CI can still package;
    - ``"rpm"`` (0.2.56) — Fedora/RHEL's native package format.
    Anything else is unknown and rejected at load time (0.2.31's discipline: a
    typo must not silently fall back to a format the user did not ask for).

    ``spec_template`` (0.2.67) names the PyInstaller spec-template plugin
    (``pkg/spec_template_plugin.py``): ``"default"`` reproduces the historical
    f-string verbatim; a third-party template may be registered by name.
    Empty means the default. Unknown names are refused at BUILD time with the
    available list (the registry can grow, so load time does not reject them).

    ``build_backend`` (0.2.72) names the executable-build backend plugin
    (``pkg/build_backend_plugin.py``): ``"pyinstaller"`` (the default) or a
    third-party backend (Nuitka/cx_Freeze…). Same rules as ``spec_template``.

    ``dev_runner`` (0.2.73) names the dev-startup runner plugin
    (``commands/dev_runner_plugin.py``): ``"default"`` (the historical
    ``create_application(...).run(dev=True)``) or a third-party runner.
    Same rules as ``build_backend``.

    ``instance_guard`` (0.2.74) names the single-instance guard plugin
    (``instance_guard_plugin.py``): ``"default"`` (the OS file lock) or a
    third-party guard. Same rules as ``build_backend``.

    ``app_factory`` (0.2.75) names the application-factory plugin
    (``app_factory_plugin.py``): ``"default"`` (the historical
    ``create_application`` body) or a third-party factory. Same rules.
    """
    linux_format: str = "deb"
    spec_template: str = ""
    build_backend: str = ""
    dev_runner: str = ""
    instance_guard: str = ""
    app_factory: str = ""


@dataclass(frozen=True)
class McpSettings:
    """0.2.143: the declarative MCP role (fastmcp skill parity).

    ``role`` names the agent role the MCP server exposes tools under
    (``mcp/roles.py``: implementor / auditor / reviewer / deployer). ``None``
    (the table or key is absent) keeps the historical runtime-only path —
    ``Application.mcp_server(role=...)`` decides at call time. A declared role is
    validated AT LOAD TIME: an unknown role raises listing the available roles
    (0.2.31's discipline applied to a new table).
    """
    role: str | None = None


@dataclass(frozen=True)
class CspSettings:
    """0.2.135: the narrow CSP opt-in, declared in ``[csp]``.

    ``allow_fasthtml_cdn`` (``allowFastHtmlCdn``, default ``False``) lifts the
    self-only policy just enough for FastHTML's OWN default CDN assets
    (htmx / fasthtml-js / surreal / css-scope-inline, all on
    ``cdn.jsdelivr.net``). Any other third-party origin still needs an
    explicit ``extra_directives`` policy — this switch never broadens to a
    wildcard.
    """
    allow_fasthtml_cdn: bool = False


@dataclass(frozen=True)
class Settings:
    config_path: Path
    project_root: Path
    runtime_root: Path
    project: ProjectSettings
    window: WindowSettings
    development: DevelopmentSettings
    storage: StorageSettings
    application: ApplicationSettings
    application_update: ApplicationUpdateSettings
    compatibility: CompatibilitySettings
    framework: FrameworkSettings
    python: PythonSettings
    paths: PathSettings
    capabilities: CapabilitySettings
    packaging: PackagingSettings
    csp: CspSettings
    mcp: McpSettings

    @classmethod
    def load(cls, path: Union[str, os.PathLike[str]] = "forge.toml") -> "Settings":
        config_path = Path(path)
        if not config_path.is_absolute():
            base = Path(getattr(sys, "_MEIPASS", Path.cwd()))
            config_path = base / config_path
        config_path = config_path.resolve()
        if not config_path.is_file():
            raise SettingsError(f"找不到 FastHTML-Desktop 配置文件: {config_path}")
        try:
            with config_path.open("rb") as stream:
                raw = tomllib.load(stream)
        except Exception as exc:
            raise SettingsError(f"无法读取 {config_path.name}: {exc}") from exc

        # 0.2.44：声明式能力表。缺表 = 全开（默认，向后兼容）；
        # 有表但无 enabled 键 = 全开；enabled=[] = 全关（锁定姿态）。
        # 每个条目必须是非空字符串（组名）——拼写错误靠 0.2.31 的未知键校验
        # 在表名/键名层面挡住，组名本身是否真实存在是 Application 构造期的事。
        capabilities_enabled: tuple[str, ...] | None = None
        if "capabilities" in raw:
            capabilities_table = raw["capabilities"]
            if not isinstance(capabilities_table, Mapping):
                raise SettingsError("[capabilities] 必须是 TOML 表")
            if "enabled" in capabilities_table:
                enabled_value = capabilities_table["enabled"]
                if isinstance(enabled_value, str):
                    enabled_value = [enabled_value]
                if not isinstance(enabled_value, list) or any(
                        not isinstance(v, str) or not v.strip()
                        for v in enabled_value):
                    raise SettingsError(
                        "[capabilities] enabled 必须是字符串数组（能力组名），"
                        f"得到 {enabled_value!r}"
                    )
                capabilities_enabled = tuple(v.strip() for v in enabled_value)

        # 0.2.55: `[packaging] linuxFormat` — "deb" (default) or "appimage".
        # Read BEFORE the unknown-key check so a typo'd TABLE name is still
        # reported by _reject_unknown_keys (same ordering discipline as the
        # capabilities table above).
        linux_format = "deb"
        if "packaging" in raw:
            packaging_table = raw["packaging"]
            if not isinstance(packaging_table, Mapping):
                raise SettingsError("[packaging] 必须是 TOML 表")
            if "linuxFormat" in packaging_table:
                value = packaging_table["linuxFormat"]
                if not isinstance(value, str):
                    raise SettingsError(
                        f"[packaging] linuxFormat 必须是字符串，得到 {value!r}"
                    )
                cleaned = value.strip().lower()
                if cleaned not in ("deb", "appimage", "rpm"):
                    raise SettingsError(
                        f"[packaging] linuxFormat 只能是 deb、appimage 或 rpm，得到 {value!r}"
                    )
                linux_format = cleaned

        # 0.2.67: `[packaging] specTemplate` — the spec-template plugin name.
        # Type-checked here; existence is checked at build time (templates can
        # be registered by third-party code, so load time must not reject a
        # name that will exist by build time).
        spec_template = ""
        if "packaging" in raw and isinstance(raw.get("packaging"), Mapping):
            if "specTemplate" in raw["packaging"]:
                _st = raw["packaging"]["specTemplate"]
                if not isinstance(_st, str):
                    raise SettingsError(
                        f"[packaging] specTemplate 必须是字符串，得到 {_st!r}"
                    )
                spec_template = _st.strip()

        # 0.2.72: `[packaging] buildBackend` — the build-backend plugin name.
        # Same rule as specTemplate: type-checked here, existence at build time.
        build_backend = ""
        if "packaging" in raw and isinstance(raw.get("packaging"), Mapping):
            if "buildBackend" in raw["packaging"]:
                _bb = raw["packaging"]["buildBackend"]
                if not isinstance(_bb, str):
                    raise SettingsError(
                        f"[packaging] buildBackend 必须是字符串，得到 {_bb!r}"
                    )
                build_backend = _bb.strip()

        # 0.2.73: `[packaging] devRunner` — same rule as buildBackend.
        dev_runner = ""
        if "packaging" in raw and isinstance(raw.get("packaging"), Mapping):
            if "devRunner" in raw["packaging"]:
                _dr = raw["packaging"]["devRunner"]
                if not isinstance(_dr, str):
                    raise SettingsError(
                        f"[packaging] devRunner 必须是字符串，得到 {_dr!r}"
                    )
                dev_runner = _dr.strip()

        # 0.2.74: `[packaging] instanceGuard` — same rule as buildBackend.
        instance_guard = ""
        if "packaging" in raw and isinstance(raw.get("packaging"), Mapping):
            if "instanceGuard" in raw["packaging"]:
                _ig = raw["packaging"]["instanceGuard"]
                if not isinstance(_ig, str):
                    raise SettingsError(
                        f"[packaging] instanceGuard 必须是字符串，得到 {_ig!r}"
                    )
                instance_guard = _ig.strip()

        # 0.2.75: `[packaging] appFactory` — same rule as buildBackend.
        app_factory = ""
        if "packaging" in raw and isinstance(raw.get("packaging"), Mapping):
            if "appFactory" in raw["packaging"]:
                _af = raw["packaging"]["appFactory"]
                if not isinstance(_af, str):
                    raise SettingsError(
                        f"[packaging] appFactory 必须是字符串，得到 {_af!r}"
                    )
                app_factory = _af.strip()

        # 0.2.135: `[csp] allowFastHtmlCdn` — the narrow FastHTML CDN opt-in.
        # Off by default; when on, the CSP adds ONLY the jsdelivr origin
        # FastHTML's own defaults use (never a wildcard).
        allow_fasthtml_cdn = False
        if "csp" in raw:
            csp_table = raw["csp"]
            if not isinstance(csp_table, Mapping):
                raise SettingsError("[csp] 必须是 TOML 表")
            if "allowFastHtmlCdn" in csp_table:
                allow_fasthtml_cdn = _boolean(
                    csp_table["allowFastHtmlCdn"], "csp.allowFastHtmlCdn")

        # 0.2.143: `[mcp] role` — the declarative MCP role (fastmcp parity).
        # Validated against mcp/roles.py AT LOAD TIME: an unknown role is refused
        # with the available roles listed, never a silent fallback to a
        # bootstrap the user did not ask for.
        mcp_role: str | None = None
        if "mcp" in raw:
            mcp_table = raw["mcp"]
            if not isinstance(mcp_table, Mapping):
                raise SettingsError("[mcp] 必须是 TOML 表")
            if "role" in mcp_table:
                _mr = mcp_table["role"]
                if not isinstance(_mr, str) or not _mr.strip():
                    raise SettingsError(
                        f"[mcp] role 必须是非空字符串，得到 {_mr!r}")
                mcp_role = _mr.strip()
                from .mcp.roles import ROLES
                if mcp_role not in ROLES:
                    raise SettingsError(
                        f"[mcp] 未知的角色: {mcp_role!r}"
                        f"（可用角色：{', '.join(sorted(ROLES))}）")

        # 0.2.31：先做未知键校验——拼错的表名/键名以前会被静默忽略，
        # 让应用「看起来配置过」却写去默认位置（例如 [stoarge] 被忽略后存储
        # 落回默认 storage.json，用户的数据去了错的地方且毫无提示）。
        # 必须在任何 _table() 之前，才能报出「表名本身拼错」这种最致命的情况。
        _reject_unknown_keys(raw)

        project = _table(raw, "project")
        required = ("name", "slug", "version", "identifier", "developer", "format")
        missing = [k for k in required if k not in project]
        if missing:
            raise SettingsError("[project] 缺少配置: " + ", ".join(missing))
        project_format = _integer(project["format"], "project.format")

        window = _table(raw, "window")
        development = _table(raw, "development")
        storage = _table(raw, "storage")
        application = _table(raw, "application")
        updates = _table(raw, "applicationUpdate")
        # 0.2.82: `[applicationUpdate] channel` — slug-validated here (it goes
        # into a URL); placeholder substitution happens at check time. The
        # type check is explicit: str(42) would otherwise launder an int
        # into a valid-looking slug.
        _raw_channel = updates.get("channel", "")
        if not isinstance(_raw_channel, str):
            raise SettingsError(
                f"[applicationUpdate] channel 必须是字符串，得到 {_raw_channel!r}"
            )
        update_channel = _raw_channel.strip()
        if update_channel and not _CHANNEL_RE.match(update_channel):
            raise SettingsError(
                f"[applicationUpdate] channel 只能含字母、数字、下划线和连字符，得到 {update_channel!r}"
            )
        # 0.2.87: scheduled-check interval (seconds; 0 = disabled).
        check_interval_seconds = _integer(
            updates.get("checkIntervalSeconds", 0), "applicationUpdate.checkIntervalSeconds")
        if check_interval_seconds < 0:
            raise SettingsError(
                f"[applicationUpdate] checkIntervalSeconds 必须是非负整数，得到 {check_interval_seconds}")
        # 0.2.96: `[applicationUpdate] checkOnStartup` — bool via _boolean.
        check_on_startup = _boolean(
            updates.get("checkOnStartup", False), "applicationUpdate.checkOnStartup")
        compatibility = _table(raw, "compatibility")
        framework = _table(raw, "framework")
        python = _table(raw, "python")
        paths = _table(raw, "paths")
        runtime_root = Path(getattr(sys, "_MEIPASS", config_path.parent)).resolve()

        name = _required_text(project, "name", "[project]")
        slug = _required_text(project, "slug", "[project]")
        version = _valid_version(project["version"], "project.version")
        identifier = _required_text(project, "identifier", "[project]")
        developer = _single_line(_required_text(project, "developer", "[project]"), "project.developer")
        if (name in (".", "..") or name.endswith((" ", ".")) or
                any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name) or
                name.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES):
            raise SettingsError("project.name 不是有效的跨平台文件名")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", slug):
            raise SettingsError("project.slug 只能包含小写字母、数字和中划线")
        ident_part = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
        if not re.fullmatch(rf"{ident_part}(?:\.{ident_part})+", identifier):
            raise SettingsError("project.identifier 必须是至少两段的反向域名，例如 com.example")
        windows_app_id = str(project.get("windowsAppId", "")).strip()

        width_ratio = _ratio(window.get("widthRatio", 2 / 3), "window.widthRatio")
        height_ratio = _ratio(window.get("heightRatio", 4 / 5), "window.heightRatio")
        min_width_ratio = _ratio(window.get("minWidthRatio", 0.5), "window.minWidthRatio")
        min_height_ratio = _ratio(window.get("minHeightRatio", 0.5), "window.minHeightRatio")
        if min_width_ratio > width_ratio or min_height_ratio > height_ratio:
            raise SettingsError("window.minWidthRatio/minHeightRatio 不能大于初始窗口比例")
        background_color = str(window.get("backgroundColor", "#FFFFFF")).strip()
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", background_color):
            raise SettingsError("window.backgroundColor 必须是 #RRGGBB 十六进制颜色")

        port = _integer(development.get("port", 5173), "development.port")
        if not 1 <= port <= 65535:
            raise SettingsError("development.port 必须在 1 到 65535 之间")
        storage_filename = str(storage.get("filename", "storage.json")).strip()
        if (not storage_filename or storage_filename in (".", "..") or ".." in storage_filename
                or "/" in storage_filename or "\\" in storage_filename
                or Path(storage_filename).name != storage_filename):
            raise SettingsError("storage.filename 必须是文件名，不能包含目录或 ..")

        modules_value = python.get("modules", ["api.api"])
        if not isinstance(modules_value, list) or not modules_value or not all(
                isinstance(v, str) and v.strip() for v in modules_value):
            raise SettingsError("python.modules 必须是非空模块名数组")
        frontend_path = _safe_relative_path(paths.get("frontend", "gui"), "paths.frontend")
        resources_path = _safe_relative_path(paths.get("resources", "api/resources"), "paths.resources")
        assets_path = _safe_relative_path(paths.get("assets", "forge/assets"), "paths.assets")
        channel = str(framework.get("channel", "stable")).strip().lower()
        if channel not in {"stable", "beta", "nightly"}:
            raise SettingsError("framework.channel 只能是 stable、beta 或 nightly")

        return cls(
            config_path=config_path, project_root=config_path.parent, runtime_root=runtime_root,
            project=ProjectSettings(
                name=name, slug=slug, version=version, identifier=identifier, developer=developer,
                description=_single_line(str(project.get("description", "")), "project.description"),
                website=_single_line(str(project.get("website", "")), "project.website"),
                windows_app_id=windows_app_id, project_format=project_format),
            window=WindowSettings(
                width_ratio=width_ratio, height_ratio=height_ratio,
                min_width_ratio=min_width_ratio, min_height_ratio=min_height_ratio,
                resizable=_boolean(window.get("resizable", True), "window.resizable"),
                fullscreen=_boolean(window.get("fullscreen", False), "window.fullscreen"),
                always_on_top=_boolean(window.get("alwaysOnTop", False), "window.alwaysOnTop"),
                confirm_close=_boolean(window.get("confirmClose", False), "window.confirmClose"),
                background_color=background_color.upper(),
                software_rendering=_boolean(window.get("softwareRendering", False), "window.softwareRendering")),
            development=DevelopmentSettings(port=port),
            storage=StorageSettings(filename=storage_filename),
            application=ApplicationSettings(
                single_instance=_boolean(application.get("singleInstance", True), "application.singleInstance")),
            application_update=ApplicationUpdateSettings(
                enabled=_boolean(updates.get("enabled", True), "applicationUpdate.enabled"),
                release_url=str(updates.get("releaseUrl", "")),
                # 0.2.54: Ed25519 public key for signed update artifacts.
                # Whitespace/tabs are stripped (config files get pasted with
                # wrapping newlines); anything else is rejected by the downloader.
                public_key=str(updates.get("publicKey", "")).strip(),
                # 0.2.82: update channel (validated above at load time).
                channel=update_channel,
                # 0.2.87: scheduled-check interval (0 = disabled).
                check_interval_seconds=check_interval_seconds,
                # 0.2.96: first check runs immediately at scheduler start.
                check_on_startup=check_on_startup),
            compatibility=CompatibilitySettings(
                python_api=_required_text(compatibility, "pythonApi", "[compatibility]"),
                javascript_api=_required_text(compatibility, "javascriptApi", "[compatibility]"),
                data_schema=_required_text(compatibility, "dataSchema", "[compatibility]")),
            framework=FrameworkSettings(
                python=_valid_version(framework.get("python", "0.1.0"), "framework.python"),
                javascript=_valid_version(framework.get("javascript", "0.1.0"), "framework.javascript"),
                channel=channel, release_url=str(framework.get("releaseUrl", ""))),
            python=PythonSettings(modules=tuple(v.strip() for v in modules_value)),
            paths=PathSettings(frontend=frontend_path, resources=resources_path, assets=assets_path),
            # 0.2.44：声明式能力表（缺表 = 全开；enabled=[] = 全关）。
            capabilities=CapabilitySettings(enabled=capabilities_enabled),
            # 0.2.55: the Linux packager's output format.
            packaging=PackagingSettings(linux_format=linux_format, spec_template=spec_template, build_backend=build_backend, dev_runner=dev_runner, instance_guard=instance_guard, app_factory=app_factory),
            csp=CspSettings(allow_fasthtml_cdn=allow_fasthtml_cdn),
            mcp=McpSettings(role=mcp_role),
        )

    @property
    def app_id(self) -> str:
        return f"{self.project.identifier}.{self.project.slug}"

    @property
    def app_data_dir(self) -> Path:
        # 0.2.42: Windows used to read APPDATA only. Under pytest a test that
        # sets XDG_DATA_HOME to a tmp dir expected that to isolate the store,
        # but on Windows APPDATA still won — so the store leaked into
        # %APPDATA%\<app_id>, and a prior test's saved window state polluted
        # the next test's "no saved state" premise (test_window_state_*).
        # Honour XDG_DATA_HOME first on ALL platforms: that's the variable a
        # test (or a relocatable install) would set. Since 0.2.105
        # download_dir derives FROM app_data_dir, so the two agree by
        # construction (before, download_dir ignored XDG entirely).
        xdg = os.environ.get("XDG_DATA_HOME")
        if xdg:
            return Path(xdg) / self.app_id
        system = platform.system()
        if system == "Darwin":
            root = Path.home() / "Library" / "Application Support"
        elif system == "Windows":
            root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        else:
            root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        return root / self.app_id

    @property
    def download_dir(self) -> Path:
        # 0.2.105: derived from app_data_dir (XDG-first, platform-rooted), NOT
        # Path.home()/"Downloads". The old derivation wrote update artifacts
        # into the operator's personal Downloads folder and could not be
        # isolated via XDG_DATA_HOME — end-to-end tests leaked there in
        # 0.2.103. Derived-from-app_data_dir means update downloads live
        # with the app's other data and tests isolate for free.
        return self.app_data_dir / "downloads"

    @property
    def frontend_dir(self) -> Path:
        bundled = self.runtime_root / "web"
        return bundled if hasattr(sys, "_MEIPASS") else self.frontend_source_dir / "dist"

    @property
    def frontend_source_dir(self) -> Path:
        return self.project_root / self.paths.frontend

    @property
    def resource_source_dir(self) -> Path:
        return self.project_root / self.paths.resources

    @property
    def asset_dir(self) -> Path:
        return self.project_root / self.paths.assets

    @property
    def resource_dir(self) -> Path:
        return self.runtime_root / "resources" if hasattr(sys, "_MEIPASS") else self.resource_source_dir


def _table(raw, name):
    value = raw.get(name, {})
    if not isinstance(value, Mapping):
        raise SettingsError(f"[{name}] 必须是 TOML 表")
    return value


def _required_text(table, key, section):
    value = str(table.get(key, "")).strip()
    if not value:
        raise SettingsError(f"{section} 的 {key} 不能为空")
    return value


def _single_line(value, field):
    if "\n" in value or "\r" in value or "\0" in value:
        raise SettingsError(f"{field} 必须是单行文本")
    return value


def _valid_version(value, field):
    text = str(value).strip()
    if Version is not None:
        try:
            Version(text)
        except InvalidVersion as exc:
            raise SettingsError(f"{field} 不是有效版本号: {text}") from exc
    return text


def _ratio(value, field):
    if isinstance(value, bool):
        raise SettingsError(f"{field} 必须是数字")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SettingsError(f"{field} 必须是数字") from exc
    if not 0 < result <= 1:
        raise SettingsError(f"{field} 必须大于 0 且不大于 1")
    return result


def _integer(value, field):
    if isinstance(value, bool):
        raise SettingsError(f"{field} 必须是整数")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise SettingsError(f"{field} 必须是整数") from exc
    return result


def _boolean(value, field):
    if not isinstance(value, bool):
        raise SettingsError(f"{field} 必须是 true 或 false")
    return value


# 0.2.82: an update channel name goes INTO a URL, so it must be a plain slug.
_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _safe_relative_path(value, field):
    text = str(value).strip().replace("\\", "/")
    path = Path(text)
    if not text or path.is_absolute() or ".." in path.parts:
        raise SettingsError(f"{field} 必须是项目内的相对路径")
    return path.as_posix()
