"""Business API — only @api_method functions are exposed to JS and MCP."""

from fasthtml_desktop import api_method


class Api:
    @api_method("user.greet")
    def greet(self, name: str = "world") -> dict:
        """Greet a user — visible to both the browser and MCP agents."""
        return {"message": f"Hello, {name}! From {{APP_NAME}}."}
