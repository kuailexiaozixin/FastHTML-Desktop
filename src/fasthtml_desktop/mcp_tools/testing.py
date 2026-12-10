# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: package renamed wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Testing MCP tools that delegate test suite execution, result collection, and coverage reporting to the wesktop server API endpoint."""

from typing import Any

from fasthtml_desktop.mcp_tools import _http


def run_tests(server_url: str, auth_token: str, suite: str = "", pattern: str = "") -> str:
    """Run tests via a server API.

    Sends a POST to {server_url}/api/tests/run with optional suite and pattern filters.

    0.2.11 入参加固：旧实现 `if suite: payload["suite"] = suite` 让三种输入
    行为不一致——非 str 的 suite/pattern 会被原样塞进 JSON payload（服务端收到
    `{"suite": 42}` 而非 `{"suite": "42"}`，或更糟的非 JSON 可序列化值直接让
    json.dumps 抛 TypeError 而非可诊断报错）。现在发请求前本地校验：
    - suite / pattern 必须是 str（允许空串——空串=「不过滤」，与旧 `if suite`
      语义一致但更明确）
    - 其它类型返回可诊断的 `Error: ...`，绝不发坏请求
    """
    if not isinstance(suite, str):
        return "Error: suite must be a string"
    if not isinstance(pattern, str):
        return "Error: pattern must be a string"
    payload: dict[str, Any] = {}
    if suite:
        payload["suite"] = suite
    if pattern:
        payload["pattern"] = pattern

    return _http.request(
        server_url,
        auth_token,
        "POST",
        "/api/tests/run",
        payload,
        timeout=120,
        parse_json=False,
    )
