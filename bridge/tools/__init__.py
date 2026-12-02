"""Rejestracja narzędzi MCP mostu OmniComputer."""

from . import app_tools, computer_tools, file_tools, system_tools

TOOL_NAMES = [
    "get_computer_status",
    "get_screen",
    "open_application",
    "type_text",
    "mouse_click",
    "keyboard_press",
    "list_allowed_files",
    "read_file",
    "create_file",
    "get_task_result",
    "emergency_stop",
]


def register_all(mcp, ctx) -> None:
    """Rejestruje wszystkie narzędzia na instancji FastMCP."""
    for module in (system_tools, computer_tools, app_tools, file_tools):
        module.register(mcp, ctx)


__all__ = ["TOOL_NAMES", "register_all"]
