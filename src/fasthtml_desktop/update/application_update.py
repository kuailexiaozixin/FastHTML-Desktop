# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""Download application release assets without mutating framework sources.

Verbatim from PPX ppx_py/update/application_update.py; only the import path and
user-agent were renamed. The pure logic (version compare, asset selection,
filename safety, SHA-256 verification) is unchanged.
"""
from __future__ import annotations

import hashlib
import logging
import os
import platform
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

import httpx
from packaging.version import InvalidVersion, Version

from ..settings import Settings

LOGGER = logging.getLogger(__name__)


class _DownloadCancelled(Exception):
    pass


def _as_size(value: Any) -> int:
    """Coerce a size-ish value to a non-negative int, 0 when unknown/unparseable.

    0.2.15: GitHub's asset ``size`` is an int, but a proxy/relay may hand back
    a string ("1234"), null, or an empty value; ``Content-Length`` may be absent
    (chunked transfer), empty, or non-numeric. ``int()`` on any of those raises
    and used to abort an otherwise fine download with an opaque message.
    """
    if value is None or value == "":
        return 0
    try:
        result = int(value)
    except (TypeError, ValueError):
        return 0
    return result if result > 0 else 0


ProgressCallback = Callable[[dict[str, Any]], None]


class _EventSink:
    """Where an updater reports lifecycle events (progress / cancel) (0.2.110).

    The Application wires this to ``bridge.emit`` under the ``applicationUpdate.*``
    prefix; a bare updater (headless, or a pre-0.110 construction) keeps the
    default no-op, so adding events is purely additive for every existing
    caller — the download result dicts, cancel semantics, and the .part
    resume behaviour (0.2.103) are all unchanged.
    """

    @staticmethod
    def _noop(*_args: Any) -> None:
        return None

# 0.2.27：更新检查对「一次」瞬时网络失败友好——重试一次而非直接判失败。
_CHECK_RETRY_DELAY_S = 1.0

# 0.2.40：下载进度节流间隔。每个 64KB chunk 都 emit 一次会把 GUI 刷死
# （100MB 包 ≈ 1600 次 evaluate_js IPC 往返），Electron 的 autoUpdater 同样
# 按秒级节流。最后一次必发，保证 100% 一定送达。
_PROGRESS_INTERVAL_MS = 250


class ApplicationUpdater:
    def __init__(self, settings: Settings, progress: Optional[ProgressCallback] = None,
                 on_event: Optional[Callable[[str, dict[str, Any]], None]] = None) -> None:
        self.settings = settings
        self.progress = progress or (lambda _value: None)
        self._cancelled = threading.Event()
        self._download_lock = threading.Lock()
        # 0.2.110: lifecycle event sink (progress / download.cancelled).
        # None keeps the historical no-event behaviour for every existing
        # construction path; Application wires it to bridge.emit.
        self._on_event = on_event

    def _emit_event(self, event: str, payload: dict[str, Any]) -> None:
        """Report a lifecycle event. Never raises (0.2.30 emit discipline)."""
        if self._on_event is None:
            return
        try:
            self._on_event(event, payload)
        except Exception:
            LOGGER.debug("FastHTML-Desktop 更新事件发射失败（不影响下载）",
                         exc_info=True)

    def _emit_progress(self, payload: dict[str, Any]) -> None:
        """Progress callback wrapper that also reports it as an event (0.2.110)."""
        self.progress(payload)
        self._emit_event("download.progress", payload)

    def _emit_cancelled(self) -> None:
        """A user-initiated cancel is terminal for THIS download; report it
        (0.2.110). The .part partial is intentionally KEPT (0.2.103): the
        next attempt resumes it, so cancel = stop, not delete."""
        self._emit_event("download.cancelled", {"reason": "user"})

    def _emit_completed(self, payload: dict[str, Any]) -> None:
        """A download that passed integrity (and provenance) has landed (0.2.111).

        The third and last terminal of the event stream — with progress and
        cancelled, a JS listener now sees the whole lifecycle without polling.
        """
        self._emit_event("download.completed", payload)

    def _emit_installed(self, payload: dict[str, Any]) -> None:
        """The verified artifact is ready to install — the handoff point (0.2.130).

        Fires ONLY on the path that already passed SHA-256 (and Ed25519 when
        configured): completed meant "bytes landed", installed means "safe to
        hand to the OS installer / relaunch". The payload carries the full
        check manifest so a listener can show a real "update to X is ready —
        restart to install?" prompt without re-running check().
        """
        self._emit_event("download.installed", payload)

    def _stage_installed(self, path: Path, name: str,
                          manifest: Mapping[str, Any]) -> None:
        """Persist the install-ready fact for the next boot (0.2.131).

        Best-effort by design: the download itself already succeeded, so a
        staging failure is logged, never turned into a download failure —
        the running app still got its installed event; only the cross-boot
        convenience is lost.
        """
        try:
            from .relaunch import stage_relaunch

            stage_relaunch(self.settings.download_dir, {
                "downloadPath": str(path),
                "name": name,
                "manifest": dict(manifest),
            })
        except Exception:
            LOGGER.debug("FastHTML-Desktop relaunch 标记落盘失败（下载本身已成功）",
                         exc_info=True)

    def check(self) -> dict[str, Any]:
        if not self.settings.application_update.enabled:
            return {"code": 1, "msg": "应用更新已关闭"}
        if not self.settings.application_update.release_url:
            return {"code": -1, "msg": "未配置 applicationUpdate.releaseUrl"}
        # 0.2.27：transport 层抖动重试一次。0.2.26 及之前 check() 只打一次，
        # 一次瞬时网络失败就让整个更新检查失败，用户必须手动重试——Electron 的
        # autoUpdater 会对瞬时失败重试。schema/畸形响应（retryable=False）
        # 不重试：再试也一样。
        release = self._get_release()
        if not release["status"] and release.get("retryable"):
            time.sleep(_CHECK_RETRY_DELAY_S)
            release = self._get_release()
        if not release["status"]:
            # 0.2.16：`_get_release` 现在对「响应畸形」与「连接失败」给出各自的
            # 明确 msg；这里不再一律说「连接更新服务器失败」（旧文案把畸形响应
            # 误报成网络故障）。
            return {"code": -1, "msg": f"更新服务器检查失败: {release['msg']}"}
        # 0.2.16：版本号非法时区分「本地 forge.toml 的 version」与「服务端
        # version」，否则本地坏版本会被误报成服务端格式错误（用户去查服务器
        # 而问题其实在自己项目里）。两个版本各自先试解析再比较。
        local_version = str(self.settings.project.version or "")
        server_version = str(release["version"] or "")
        try:
            Version(local_version.lstrip("Vv"))
        except InvalidVersion:
            return {"code": -1, "msg": f"本地版本号格式不正确: {local_version!r}（forge.toml 的 project.version）"}
        try:
            Version(server_version.lstrip("Vv"))
        except InvalidVersion:
            return {"code": -1, "msg": f"服务端版本号格式不正确: {server_version!r}"}
        has_update = Version(server_version.lstrip("Vv")) > Version(local_version.lstrip("Vv"))
        if not has_update:
            return {"code": 1, "msg": f"{local_version} 已是最新版本"}
        return {
            "code": 0,
            "msg": f"有新版 {server_version}，当前版本为 {local_version}",
            # 0.2.82: the channel this check ran against (effective name).
            "channel": str(getattr(self.settings.application_update, "channel", "") or "").strip() or "stable",
            "htmlUrl": release.get("htmlUrl", ""),
            "assets": release.get("assets", []),
            "body": release.get("body", ""),
        }

    def download(self) -> dict[str, Any]:
        if not self._download_lock.acquire(blocking=False):
            return {"code": -2, "msg": "已有下载任务正在进行"}
        try:
            self._cancelled.clear()
            result = self._download_release()
        finally:
            self._download_lock.release()
        # 0.2.1：下载成功/取消后把 cancelled 复位，避免上一次 cancel 的残留标志
        # 让下一次 download 在下载中途被「已取消」误触发（_cancelled 是实例级
        # threading.Event，cancel() 会 set 它；若不清，紧随的 download 会在第一个
        # chunk 循环检查时就抛 _DownloadCancelled）。成功路径与取消路径都要复位。
        if result.get("code") in (0, -2):
            self._cancelled.clear()
        return result

    def _download_release(self) -> dict[str, Any]:
        checked = self.check()
        if checked["code"] != 0:
            return checked
        asset = self.select_asset(checked["assets"])
        if asset is None:
            return {"code": -2, "msg": f"没有适用于 {platform.system()} 的安装包"}
        name = str(asset.get("name") or "")
        if not self.safe_asset_name(name):
            return {"code": -2, "msg": "安装包文件名不安全，已拒绝下载"}
        digest = str(asset.get("digest") or "")
        if self.sha256_from_digest(digest) is None:
            return {"code": -2, "msg": "安装包缺少有效的 SHA-256，已拒绝下载"}
        path = self.settings.download_dir / name
        # 0.2.54: Ed25519 provenance. When `[applicationUpdate] publicKey` is
        # configured, the release MUST publish a sibling `<artifact>.sig` asset
        # and the downloaded bytes must verify against it — BEFORE any install.
        # This is Tauri's trust model: integrity (SHA-256) plus PROVENANCE
        # (the publisher's signature), so a compromised release channel cannot
        # push an artifact even though its SHA-256 would come from the same
        # place. Absent the key, behaviour is the pre-0.2.54 SHA-256 check.
        signature_asset = self._select_signature_asset(name, checked.get("assets", []))
        if signature_asset is None and self._signing_required():
            return {"code": -2, "msg": f"安装包缺少签名文件 {name}.sig，已拒绝下载（发布者必须签名）"}
        # 0.2.29：取消是终态，不是失败。旧循环把「取消更新」当成一次失败——
        # result["msg"] != "连接超时" 且 status=False ⇒ 直接返回
        # 「下载程序包失败: 取消更新」。用户主动取消却收到「下载失败」，
        # 而 cancel() 的语义（0.2.1 起）本就是「取消即停」。现在取消结果
        # 立即跳出循环并原样返回。
        for _ in range(3):
            if self._cancelled.is_set():
                # 0.2.110/0.2.111: cancel() already emitted when the user
                # pressed it; this path covers a flag set by other means
                # (e.g. a stale flag the public download() failed to clear).
                self._emit_cancelled()
                return {"code": -2, "msg": "取消更新"}
            result = self._download(
                asset["browser_download_url"], path, _as_size(asset.get("size")), digest
            )
            if result["msg"] == "取消更新":
                self._emit_cancelled()
                return {"code": -2, "msg": "取消更新"}
            if result["msg"] != "连接超时":
                if result["status"]:
                    if signature_asset is not None:
                        bad = self._verify_signature(path, signature_asset)
                        if bad:
                            self._remove(path)
                            return {"code": -2, "msg": bad}
                    # 0.2.111: the download (and its provenance, when
                    # required) has LANDED — report the terminal success.
                    self._emit_completed({"downloadPath": str(path),
                                          "name": name})
                    # 0.2.130: the verified artifact is install-ready — the
                    # handoff a JS prompt ("restart to install?") waits for.
                    self._emit_installed({"downloadPath": str(path),
                                          "name": name,
                                          "manifest": checked})
                    # 0.2.131: persist the same fact for the NEXT boot, so a
                    # restart finds the staged update without re-checking.
                    self._stage_installed(path, name, checked)
                    return {"code": 0, "msg": "下载程序包成功", "downloadPath": str(path)}
                return {"code": -2, "msg": "下载程序包失败: " + result["msg"]}
        return {"code": -2, "msg": "下载程序包失败: 连接超时"}

    # --- 0.2.54: Ed25519 provenance (Tauri updater parity) --------------------

    def _signing_required(self) -> bool:
        """Whether this app requires signed artifacts (a public key is set)."""
        return bool(str(getattr(self.settings.application_update, "public_key", "") or "").strip())

    def _select_signature_asset(self, name: str, assets: Any) -> Optional[dict[str, Any]]:
        """The `<artifact>.sig` asset on the release, or None when absent.

        Only an EXACT sibling match counts: ``app.exe`` → ``app.exe.sig``. A
        differently-named signature is refused rather than guessed at.
        """
        if not isinstance(assets, list):
            return None
        wanted = f"{name}.sig"
        for asset in assets:
            if isinstance(asset, dict) and str(asset.get("name") or "") == wanted:
                return asset
        return None

    def _verify_signature(self, artifact: Path, signature_asset: dict[str, Any]) -> Optional[str]:
        """Verify *artifact* against the release's ``.sig`` asset.

        Returns ``None`` on success, or an actionable refusal message. The
        signature file itself is downloaded over the SAME channel, so this is
        provenance (the publisher's key), not a substitute for the SHA-256
        integrity check that already ran in ``_download``.
        """
        from . import signing

        sig_url = str(signature_asset.get("browser_download_url") or "")
        if not sig_url:
            return "签名资源缺少 browser_download_url"
        try:
            signature_hex = self._download_signature(sig_url)
        except Exception as exc:
            return f"签名文件下载失败: {exc}"
        public_key = str(getattr(self.settings.application_update, "public_key", "") or "").strip()
        if not signing.verify(public_key, artifact.read_bytes(), signature_hex):
            return "安装包签名校验失败（发布者私钥未签署该制品）"
        return None

    def _download_signature(self, url: str) -> str:
        """Fetch one `.sig` asset's text. Isolated so tests can stub it."""
        response = httpx.get(url, timeout=httpx.Timeout(15.0, connect=5.0),
                             follow_redirects=True)
        response.raise_for_status()
        return response.text.strip()

    def cancel(self) -> bool:
        # 0.2.110: a cancel is an event the UI can observe (download.cancelled).
        # The .part partial is deliberately kept for the next attempt's resume
        # (0.2.103): cancel stops the download, it does not delete progress.
        self._cancelled.set()
        self._emit_cancelled()
        return True

    def _get_release(self) -> dict[str, Any]:
        # 0.2.82: channel-aware URL resolution. A URL WITHOUT {channel} and an
        # empty/"stable" channel is used verbatim — bit-for-bit the
        # pre-0.2.82 behaviour every existing app relies on. A {channel}
        # placeholder substitutes for any channel (stable included). A
        # non-stable channel WITHOUT a placeholder is a hard, non-retryable
        # error: silently querying the stable endpoint while believing you
        # are on beta is the worst failure mode.
        channel = str(getattr(self.settings.application_update, "channel", "") or "").strip()
        effective = channel or "stable"
        raw_url = str(self.settings.application_update.release_url)
        # 0.2.82 (refined): a {channel} placeholder is substituted for ANY
        # channel (templating consistency); without a placeholder, only
        # stable may proceed — a non-stable channel with no placeholder is a
        # hard error (never silently query the stable endpoint).
        if "{channel}" in raw_url:
            release_url = raw_url.replace("{channel}", effective)
        elif effective != "stable":
            return {"status": False,
                    "msg": (f"非 stable 渠道 {effective!r} 要求 releaseUrl 含 {{channel}} 占位符，"
                            f"当前 releaseUrl 未包含（已拒绝按 stable 查询）"),
                    "retryable": False}
        else:
            release_url = raw_url
        try:
            # 0.2.1：release_url 只接受 http/https 绝对地址。
            # httpx.get 相对 URL 会抛 UnsupportedProtocol；但拼了 base_url 后可能
            # 解析成 file:// 等非常规 scheme，造成本地文件读取 ⇒ 先白名单校验。
            from urllib.parse import urlsplit as _urlsplit
            _parts = _urlsplit(release_url)
            if _parts.scheme not in ("http", "https"):
                return {"status": False, "msg": "releaseUrl 必须是 http/https 绝对地址",
                        "retryable": False}
            response = httpx.get(
                release_url,
                follow_redirects=True,
                headers={"Accept": "application/vnd.github+json", "User-Agent": self.settings.project.slug},
                timeout=httpx.Timeout(5.0, connect=3.0),
            )
            response.raise_for_status()
            payload = response.json()
            # 0.2.16：`_get_release` 曾经用 `payload["name"]` 兜底——tag_name
            # 与 name 同时缺失（某些 draft/prerelease 响应）时抛 KeyError，被外层
            # except 捕成「连接更新服务器失败: 'name'」——把「响应畸形」误报成
            # 「网络失败」。现在用 .get() 链，缺版本字段时返回明确诊断。
            version = payload.get("tag_name") or payload.get("name") or ""
            if not version:
                return {"status": False, "msg": "更新服务器响应缺少版本字段（tag_name/name）",
                        "retryable": False}
            return {
                "status": True,
                "version": version,
                "htmlUrl": payload.get("html_url") or "",
                "assets": payload.get("assets") or [],
                "body": payload.get("body") or "",
            }
        except Exception as exc:
            # 0.2.27：transport 层失败标记 retryable=True，让 check() 重试一次。
            # scheme 白名单拒绝与响应畸形都是「再试也一样」的确定性失败，
            # 已在上面各带 retryable=False。
            return {"status": False, "msg": str(exc), "retryable": True}

    @staticmethod
    def compare_versions(current: str, available: str) -> bool:
        return Version(available.lstrip("Vv")) > Version(current.lstrip("Vv"))

    @staticmethod
    def select_asset(assets: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
        platform_info = {
            "Windows": (".exe", ("windows", "win")),
            "Darwin": (".dmg", ("macos", "darwin", "mac")),
            "Linux": (".deb", ("linux",)),
        }
        extension, system_names = platform_info.get(platform.system(), ("", ()))
        candidates = [
            asset for asset in assets
            if str(asset.get("name", "")).lower().endswith(extension)
            and any(name in str(asset.get("name", "")).lower() for name in system_names)
        ]
        groups = {
            "arm64": ("arm64", "aarch64"),
            "x64": ("x64", "x86_64", "amd64"),
            "x86": ("x86", "i386", "i686", "ia32"),
            "arm": ("arm", "armv7l", "armhf"),
        }
        machine = platform.machine().lower()
        current = next((key for key, aliases in groups.items() if machine in aliases), None)
        matching, generic = [], []
        for asset in candidates:
            name = (asset["name"] + " " + str(asset.get("label") or "")).lower()
            recognized = {
                key for key, aliases in groups.items()
                if any(re.search(r"(?:^|[\s_.()-])" + re.escape(alias) + r"(?:[\s_.()-]|$)", name)
                       for alias in aliases)
            }
            if "x64" in recognized:
                recognized.discard("x86")
            universal = bool(re.search(r"(?:^|[\s_.()-])universal(?:2)?(?:[\s_.()-]|$)", name))
            if len(recognized) > 1 and not universal:
                continue
            if current in recognized:
                matching.append(asset)
            elif not recognized or universal:
                generic.append(asset)
        return next(iter(matching or generic), None)

    @staticmethod
    def safe_asset_name(name: str) -> bool:
        return bool(
            name
            and name not in (".", "..")
            and "/" not in name
            and "\\" not in name
            and not any(ord(char) < 32 or char in ':<>"|?*' for char in name)
            and not name.endswith((" ", "."))
            and Path(name).name == name
        )

    @staticmethod
    def sha256_from_digest(digest: str) -> Optional[str]:
        parts = digest.split(":", 1)
        if len(parts) != 2 or parts[0].lower() != "sha256":
            return None
        value = parts[1].lower()
        if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
            return None
        return value

    def _download(self, url: str, path: Path, size: int, digest: str = "") -> dict[str, Any]:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".part")
        expected_hash = self.sha256_from_digest(digest)
        if expected_hash is None:
            return {"status": False, "msg": "缺少有效的 SHA-256"}
        # 0.2.103: resumable downloads. A leftover .part from an interrupted
        # attempt is resumed with a Range request; the final SHA-256 check is
        # unchanged, so a resume can only ever produce a verified file or a
        # clean failure. A COMPLETE .part (crash after the last byte, before
        # the rename) verifies locally with no request at all.
        total_expected = _as_size(size)
        resume_from = temporary.stat().st_size if temporary.exists() else 0
        if resume_from > 0 and total_expected and resume_from >= total_expected:
            if self._hash_file(temporary) == expected_hash:
                os.replace(temporary, path)
                return {"status": True, "msg": "下载成功", "downloadPath": str(path)}
            self._remove(temporary)
            resume_from = 0
        sha256 = hashlib.sha256()
        downloaded = 0
        try:
            with temporary.open("ab" if resume_from else "wb") as stream:
                with httpx.Client(follow_redirects=True) as client:
                    request_headers = (
                        {"Range": f"bytes={resume_from}-"} if resume_from else {})
                    with client.stream("GET", url, timeout=httpx.Timeout(15.0, connect=5.0),
                                       headers=request_headers) as response:
                        response.raise_for_status()
                        # 0.2.103: honour the Range only on a real 206. A server
                        # that ignores Range (200) restarts from zero — truncate
                        # the append handle and drop any seeded state.
                        resumed = bool(resume_from) and getattr(response, "status_code", 200) == 206
                        if resume_from and not resumed:
                            stream.seek(0)
                            stream.truncate(0)
                            resume_from = 0
                        elif resumed:
                            downloaded = self._seed_hash(temporary, sha256)
                        # 0.2.15：Content-Length 可能缺失、为空或为非数字（分块传输、
                        # 代理改写）。旧代码 int(...) 直接抛 ValueError，被外层通用
                        # except 捕成一句 "invalid literal for int()" 的废报错并中断下载。
                        # 不可解析的 Content-Length 一律当「大小未知」(0)。同理 caller
                        # 传来的 size 也可能非数字，一并收敛。
                        total_size = total_expected
                        if total_size == 0:
                            _clen = _as_size(response.headers.get("Content-Length"))
                            # 0.2.103: a 206 Content-Length is the REMAINING bytes.
                            total_size = downloaded + _clen if resumed else _clen
                        # 0.2.40：进度节流。旧代码每个 64KB chunk 都调一次
                        # self.progress -> Bridge.emit -> window.evaluate_js：
                        # 一个 100MB 安装包就是 ~1600 次 GUI IPC 往返，把渲染进程
                        # 刷死、CPU 拉高，而用户只关心百分比。Electron 的
                        # autoUpdater 每秒只发几次。这里按「至少间隔
                        # _PROGRESS_INTERVAL_MS 毫秒」放行，最后一次必发。
                        last_emit = 0.0
                        last_sent_pct = -1
                        for chunk in response.iter_bytes(chunk_size=64 * 1024):
                            if self._cancelled.is_set():
                                raise _DownloadCancelled()
                            if chunk:
                                stream.write(chunk)
                                sha256.update(chunk)
                                downloaded += len(chunk)
                                pct = min(100, int(downloaded / total_size * 100)) if total_size else 0
                                now = time.monotonic()
                                if now - last_emit >= _PROGRESS_INTERVAL_MS / 1000.0:
                                    last_emit = now
                                    last_sent_pct = pct
                                    # 0.2.95: numeric bytes ride along with the
                                    # display strings (downloaded/total, 0 when
                                    # the length is unknown) for JS-side math.
                                    # 0.2.110: _emit_progress also reports the
                                    # event (download.progress); the standalone
                                    # callback is unchanged for every existing
                                    # construction path.
                                    self._emit_progress({
                                        "sizeShow": f"{self.bytes_to_size(downloaded)} / {self.bytes_to_size(total_size)}",
                                        "percentage": pct,
                                        "downloaded": downloaded,
                                        "total": total_size,
                                    })
                        # 0.2.40：节流不能吞掉 100%。全部 chunk 在一个节流窗口内
                        # 到达时（小文件、本机镜像、内存 fixture），上面只发出过
                        # 第一份，终态 100% 永远到不了面板。这里补发一次。
                        if last_sent_pct != 100:
                            self._emit_progress({
                                "sizeShow": f"{self.bytes_to_size(downloaded)} / {self.bytes_to_size(total_size)}",
                                "percentage": 100,
                                "downloaded": downloaded,
                                "total": total_size,
                            })
                stream.flush()
                os.fsync(stream.fileno())
            if self._cancelled.is_set():
                raise _DownloadCancelled()
            if expected_hash and sha256.hexdigest().lower() != expected_hash:
                self._remove(temporary)
                return {"status": False, "msg": "安装包完整性校验失败"}
            os.replace(temporary, path)
            return {"status": True, "msg": "下载成功", "downloadPath": str(path)}
        except _DownloadCancelled:
            # 0.2.103: KEEP the partial — the next attempt resumes from it.
            # (Only a hash mismatch deletes: it can never verify.)
            return {"status": False, "msg": "取消更新"}
        except httpx.TimeoutException:
            return {"status": False, "msg": "连接超时"}
        except httpx.NetworkError:
            return {"status": False, "msg": "联网失败"}
        except Exception as exc:
            return {"status": False, "msg": str(exc)}

    @staticmethod
    def _remove(path: Path) -> None:
        try:
            path.unlink()
        except OSError:
            pass

    @staticmethod
    def _seed_hash(path: Path, hasher: Any) -> int:
        """Feed an existing partial file into *hasher*; return bytes read (0.2.103)."""
        total = 0
        with path.open("rb") as stream:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                hasher.update(block)
                total += len(block)
        return total

    @classmethod
    def _hash_file(cls, path: Path) -> str:
        """SHA-256 hex digest of a file, streamed (0.2.103)."""
        hasher = hashlib.sha256()
        cls._seed_hash(path, hasher)
        return hasher.hexdigest().lower()

    @staticmethod
    def bytes_to_size(byte_count: int) -> str:
        value = float(byte_count)
        for index, unit in enumerate(("B", "KB", "MB", "GB", "TB", "PB", "EB")):
            if value < 1024 or unit == "EB":
                decimals = 0 if index < 2 else 1 if index == 2 else 2
                return f"{round(value, decimals)} {unit}"
            value /= 1024
        return f"{byte_count} B"
