from mcp.server.fastmcp import FastMCP
from factory.central_core import catalog
server=FastMCP("architect-studio")
@server.tool()
def capabilities() -> list[dict]:
    """Read the existing factory capability inventory."""
    return catalog()
if __name__=="__main__":
    server.run(transport="stdio")
