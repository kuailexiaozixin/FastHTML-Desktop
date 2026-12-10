# Scaffold a new FastHTML-Desktop app by copying the bundled template (no codegen).
"""New-project command."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

_TEMPLATE = Path(__file__).resolve().parents[3] / "templates" / "basic"


def run(name: str, directory: str | None = None) -> Path:
    # 0.2.3：名称校验收紧——
    #   1) 首字符必须是字母；
    #   2) 只允许 字母/数字/单个空格/-，且不含前导/尾随空白、不以 - 结尾、
    #      不含连续空格（0.2.2 的 create_entry 白名单同口径，但作用于脚手架入口）；
    #   3) 长度上限 64（远低于任何 OS 目录名上限，且不破坏 slug 派生）。
    text = str(name)
    if not text or text != text.strip() or text.endswith("-") or "  " in text:
        raise ValueError("name 不能含前导/尾随空白、不能以 - 结尾、不能含连续空格")
    if len(text) > 64:
        raise ValueError("name 长度不能超过 64 字符")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]*", text):
        raise ValueError("name must start with a letter")
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    target = (Path(directory) if directory else Path.cwd()) / slug
    if target.exists():
        raise FileExistsError(str(target))
    if not _TEMPLATE.exists():
        raise FileNotFoundError(f"bundled template missing: {_TEMPLATE}")
    shutil.copytree(_TEMPLATE, target)
    repl = {"{{APP_NAME}}": name, "{{APP_SLUG}}": slug}
    for path in target.rglob("*"):
        if path.is_file():
            # 0.2.23：读写都用 newline="" —— 不做换行翻译。
            # 旧代码用 read_text()/write_text() 的默认 newline=None，在 Windows 上
            # 写回时会把每个文件的 LF 全变成 CRLF（os.linesep）：同一份模板在
            # Windows 与 Linux/macOS 脚手出的项目行尾不同，仓库里没有 .gitattributes
            # 的团队会看到整片无意义 diff，跨平台脚手架不可复现。
            # newline="" 让字节精确往返，改变的只有占位符本身。
            try:
                text = path.read_text(encoding="utf-8", newline="")
            except (UnicodeDecodeError, OSError):
                continue
            for old, new in repl.items():
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8", newline="")
    return target
