"""Pretend hands for test_brain.py: the same way of talking, but nothing is touched."""
import base64, io, time
from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as Picture

mcp = FastMCP("hands")
shot = io.BytesIO()
Picture.new("RGB", (64, 36), "blue").save(shot, "JPEG")


@mcp.tool()
def click_on(names: list[str]):
    """Click by name."""
    if names == ["Missing"]:
        raise ValueError("Nothing in this window is called 'Missing'.")
    return [f"Clicked {names[0]}", Image(data=shot.getvalue(), format="jpeg")]


@mcp.tool()
def do_steps(steps: list[dict]) -> str:
    """Several steps."""
    return f"{len(steps)} steps done"


@mcp.tool()
def show_where(label: str, x: float | None = None) -> str:
    """Point at something."""
    return "shown"


@mcp.tool()
def wait(seconds: float = 5) -> str:
    """Wait."""
    time.sleep(seconds)
    return "waited"


mcp.run()
