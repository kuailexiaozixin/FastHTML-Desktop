"""Business API — only @api_method functions are exposed to JS and MCP.

Module-level functions are required: create_application() imports this module
and Bridge.register_api() scans top-level callables for the @api_method marker.
Class-wrapped methods would not be discovered (PPX upstream contract).
"""

from fasthtml_desktop import api_method


@api_method("user.greet")
def greet(name: str = "world") -> dict:
    """Greet a user — visible to both the browser and MCP agents."""
    return {"message": f"Hello, {name}! From {{APP_NAME}}."}
