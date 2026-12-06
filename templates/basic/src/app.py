"""{{APP_NAME}} entry — serves a FastHTML UI in a native OS window."""

from fasthtml_desktop import create_ui, run_project
from fasthtml.common import Button, Div, H1, Input, P
from fasthtml_desktop import api_method

app, rt = create_ui("{{APP_NAME}}")


@rt("/")
def index():
    return Div(
        H1("{{APP_NAME}}"),
        P("Powered by FastHTML-Desktop — PyWebView + FastHTML + FastAPI + FastMCP"),
        Input(id="name", placeholder="Your name"),
        Button("Greet", onclick=(
            "forge.call('user.greet',{name:document.getElementById('name').value})"
            ".then(r=>document.getElementById('out').textContent=r.message)"
            ".catch(e=>document.getElementById('out').textContent=e.code+': '+e.message)"
        )),
        P(id="out"),
    )


class Api:
    @api_method("user.greet")
    def greet(self, name: str = "world") -> dict:
        return {"message": f"Hello, {name}!"}


if __name__ == "__main__":
    run_project(asgi_app=app)
