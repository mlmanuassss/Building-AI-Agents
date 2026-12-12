from mcp.server.mcpserver import MCPServer
# the very same working code underneath, but with careless names
from shop_server import check_stock, get_supplier_quote, place_order

vague = MCPServer("Shop")

@vague.tool(name="get", description="Gets things.")
def get(a: str) -> str:
    return check_stock(a)

@vague.tool(name="fetch", description="Fetches things.")
def fetch(a: str) -> str:
    return get_supplier_quote(a)

@vague.tool(name="do", description="Does things.")
def do(a: str, b: int) -> str:
    return place_order(a, b)

if __name__ == "__main__":
    vague.run()
