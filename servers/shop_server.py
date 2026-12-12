import json
import sqlite3
import sys
import urllib.error
import urllib.request

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

DB_FILE = "shop.db"                            # the shop's database, one file
SUPPLIER_URL = "http://127.0.0.1:8090/quote/"  # the supplier's web service

def open_db():
    # open the database, creating its tables and first rows if they are missing
    db = sqlite3.connect(DB_FILE)
    db.execute("CREATE TABLE IF NOT EXISTS stock "
               "(item TEXT PRIMARY KEY, units INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY "
               "AUTOINCREMENT, item TEXT, amount INTEGER, coins_each INTEGER)")
    db.execute("INSERT OR IGNORE INTO stock VALUES ('tea', 6), ('milk', 2), "
               "('cinnamon', 2), ('cardamom', 1), ('ginger', 12)")
    db.commit()
    return db

def ask_supplier(item):
    # call the supplier's web API and turn its failures into clear messages
    try:
        with urllib.request.urlopen(SUPPLIER_URL + item, timeout=5) as reply:
            return json.load(reply)
    except urllib.error.HTTPError:
        raise ToolError(f"The supplier does not sell '{item}'.")
    except urllib.error.URLError:
        raise ToolError("The supplier's service cannot be reached right "
                        "now. Try again later.")

# the server itself: a name, and a sentence saying what it is for
shop = MCPServer("Maya's Chai Corner", instructions=(
    "Stock, orders and supplier quotes for a small tea stall. "
    "Amounts are whole units and prices are in coins."))

@shop.tool()
def check_stock(item: str) -> str:
    """Check how many units of one ingredient are on the shelf right now.
    Use it before ordering. item is the ingredient name, such as 'cinnamon'."""
    db = open_db()
    row = db.execute("SELECT units FROM stock WHERE item = ?",
                     (item,)).fetchone()
    if row is None:
        known = [r[0] for r in db.execute("SELECT item FROM stock")]
        raise ToolError(f"There is no ingredient called '{item}'. "
                        f"Known ingredients: {', '.join(known)}.")
    return f"{item}: {row[0]} units on the shelf."

@shop.tool()
def list_low_stock(below: int = 5) -> str:
    """List every ingredient with fewer than 'below' units on the shelf,
    fewest first. Use it to find out what needs reordering."""
    rows = open_db().execute(
        "SELECT item, units FROM stock WHERE units < ? ORDER BY units",
        (below,)).fetchall()
    if not rows:
        return f"Nothing is below {below} units."
    return "; ".join(f"{item}: {units} units" for item, units in rows)

@shop.tool()
def get_supplier_quote(item: str) -> str:
    """Ask the supplier's web service for the current price in coins per unit
    and the delivery time in days of one ingredient."""
    quote = ask_supplier(item)
    return (f"{item}: {quote['coins_each']} coins per unit, "
            f"delivered in {quote['delivery_days']} days.")

@shop.tool()
def place_order(item: str, amount: int) -> str:
    """Order more units of one ingredient from the supplier and add them to
    the shelf. amount is a whole number from 1 to 50. Returns the new shelf
    level and the total cost in coins."""
    if not 1 <= amount <= 50:
        raise ToolError("amount must be a whole number from 1 to 50. "
                        "The supplier ships at most 50 units per order.")
    price = ask_supplier(item)["coins_each"]        # the current price
    db = open_db()
    db.execute("INSERT OR IGNORE INTO stock VALUES (?, 0)", (item,))
    db.execute("UPDATE stock SET units = units + ? WHERE item = ?",
               (amount, item))
    db.execute("INSERT INTO orders (item, amount, coins_each) "
               "VALUES (?, ?, ?)", (item, amount, price))
    db.commit()
    units = db.execute("SELECT units FROM stock WHERE item = ?",
                       (item,)).fetchone()[0]
    return (f"Ordered {amount} {item} at {price} coins each, "
            f"{amount * price} coins in total. The shelf now holds "
            f"{units} units.")

@shop.resource("shop://orders/recent")
def recent_orders() -> str:
    """The five most recent orders, newest first."""
    rows = open_db().execute("SELECT item, amount, coins_each FROM orders "
                             "ORDER BY id DESC LIMIT 5").fetchall()
    if not rows:
        return "No orders yet."
    return "\n".join(f"{a} {i} at {p} coins each" for i, a, p in rows)

@shop.prompt()
def restock_message(item: str) -> str:
    """A ready made message asking the supplier for more of one ingredient."""
    return f"Write a short, polite message asking our supplier for more {item}."

if __name__ == "__main__":
    # run over stdio by default, or as a web server when asked to
    if "http" in sys.argv:
        shop.run(transport="streamable-http", host="127.0.0.1", port=8800)
    else:
        shop.run()
