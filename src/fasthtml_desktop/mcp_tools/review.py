# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: package renamed wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Review MCP tools for posting inline comments on code changes, delegating to the wesktop server API for persistent review storage."""

from fasthtml_desktop.mcp_tools import _http


def post_review_comment(
    server_url: str,
    auth_token: str,
    file: str,
    line: int,
    body: str,
) -> str:
    """Post a review comment on a specific file and line.

    0.2.9 入参加固：旧实现把 file/line/body 原样塞进 payload，非 str 的
    file/body、非 int 的 line、或 line < 1 都会进 JSON 再被服务端拒（或静默
    接受负行号产生乱序）。现在在发请求前做本地校验，给出可诊断报错：
    - file 必须是 str 且非空
    - line 必须是 int（bool 虽是 int 子类，但行号不是布尔，显式拒）且 >= 1
    - body 必须是 str（允许空串——空评论是合法的「仅标记」场景）
    """
    if not isinstance(file, str) or not file.strip():
        return "Error: file must be a non-empty string"
    if not isinstance(line, int) or isinstance(line, bool):
        return "Error: line must be an integer"
    if line < 1:
        return "Error: line must be >= 1, got " + str(line)
    if not isinstance(body, str):
        return "Error: body must be a string"
    payload = {"file": file, "line": line, "body": body}
    return _http.request(
        server_url,
        auth_token,
        "POST",
        "/api/review/comment",
        payload,
        timeout=15,
        parse_json=False,
    )
