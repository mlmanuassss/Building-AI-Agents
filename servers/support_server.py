import re
import sqlite3
import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

DB_FILE = "support.db"     # the shop's customer database, one file
TODAY = 75                 # today as a day number, so results never drift
REFUND_DAYS = 14           # refunds are allowed this long after delivery
AUTO_LIMIT = 20            # coins the agent may refund without a person

FAQ = [
    ("How long does delivery take?",
     "Orders ship within 2 days and arrive 3 to 5 days after that."),
    ("What is your return policy?",
     "Faulty or wrong items can be refunded within 14 days of delivery."),
    ("Do you ship to other countries?",
     "Yes, we ship worldwide. Customs fees are paid by the buyer."),
    ("How should I store tea?",
     "Keep it in its tin, in a cool dry place, away from sunlight."),
    ("Can I change an order after paying?",
     "Yes, until it ships. Write to us with the order number."),
    ("Is the granola free of nuts?",
     "No. Our granola contains almonds, so it is not nut free."),
]

def seed():
    # (re)create the tables, with the same few customers every time
    db = sqlite3.connect(DB_FILE)
    db.executescript("""
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS refunds;
        DROP TABLE IF EXISTS tickets;
        CREATE TABLE orders (id INTEGER PRIMARY KEY, email TEXT, item TEXT,
            total INTEGER, status TEXT, delivered INTEGER, refunded INTEGER);
        CREATE TABLE refunds (id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER, amount INTEGER, reason TEXT, status TEXT);
        CREATE TABLE tickets (id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT, summary TEXT);""")
    db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (1001, "ana@example.com", "ginger tea tin", 18, "delivered", 70, 0),
        (1002, "ana@example.com", "tea sampler box", 64, "delivered", 72, 0),
        (1003, "ben@example.com", "granola bag", 22, "shipped", None, 0),
        (1004, "ben@example.com", "cardamom tea tin", 30, "delivered", 40, 0),
        (1005, "chloe@example.com", "muffin box", 45, "delivered", 74, 0),
        (1006, "dev@example.com", "ginger tea tin", 18, "delivered", 73, 1)])
    db.commit()
    db.close()

# the server itself: a name, and a sentence saying what it is for
support = MCPServer("Maya's Shop Support", instructions=(
    "Orders, refunds and written answers for the customers of a small tea "
    "shop. Prices are in coins."))

def words(text):
    # the words of a text that are four letters or longer, in lower case
    return set(re.findall(r"[a-z]{4,}", text.lower()))

@support.tool()
def search_faq(question: str) -> str:
    """Find the shop's written answers to a general question, such as
    delivery, returns, storage or ingredients. Use it before answering."""
    asked = words(question)
    scored = [(len(asked & words(q + " " + a)), q, a) for q, a in FAQ]
    best = sorted(scored, reverse=True)[:2]      # the two best matches
    found = [f"Q: {q}\nA: {a}" for score, q, a in best if score > 0]
    return "\n".join(found) or "No written answer matches. Ask a person."

def find_order(db, order_id, email):
    # an order is found only if the number and the email belong together
    row = db.execute("SELECT item, total, status, delivered, refunded "
                     "FROM orders WHERE id = ? AND email = ?",
                     (order_id, email.strip().lower())).fetchone()
    if row is None:
        raise ToolError(f"There is no order {order_id} for the email "
                        f"{email}. Check both with the customer.")
    return row

@support.tool()
def list_orders(email: str) -> str:
    """List the orders of one customer, by their email address."""
    db = sqlite3.connect(DB_FILE)
    rows = db.execute("SELECT id, item, total, status FROM orders "
                      "WHERE email = ?", (email.strip().lower(),)).fetchall()
    return "\n".join(f"{i}: {item}, {t} coins, {s}"
                     for i, item, t, s in rows) or "No orders for that email."

@support.tool()
def get_order(order_id: int, email: str) -> str:
    """Look up one order. The order number and the customer's email must
    belong together, or nothing is shown."""
    item, total, status, delivered, refunded = find_order(
        sqlite3.connect(DB_FILE), order_id, email)
    text = f"Order {order_id}: {item}, {total} coins, {status}."
    if delivered is not None:
        text += f" Delivered {TODAY - delivered} days ago."
    return text + (" It has already been refunded." if refunded else "")

@support.tool()
def request_refund(order_id: int, email: str, amount: int,
                   reason: str) -> str:
    """Ask for a refund on a delivered order. Up to 20 coins are paid at
    once. Larger refunds wait for a person to approve them. Only orders
    delivered in the last 14 days can be refunded."""
    db = sqlite3.connect(DB_FILE)
    item, total, status, delivered, refunded = find_order(db, order_id, email)
    if status != "delivered":
        raise ToolError(f"Order {order_id} is {status}, not delivered, so it "
                        "cannot be refunded.")
    if TODAY - delivered > REFUND_DAYS:
        raise ToolError(f"Order {order_id} was delivered {TODAY - delivered} "
                        f"days ago. Refunds are only possible within "
                        f"{REFUND_DAYS} days.")
    if refunded:
        raise ToolError(f"Order {order_id} has already been refunded.")
    if not 0 < amount <= total:
        raise ToolError(f"The refund must be between 1 and {total} coins.")
    if amount <= AUTO_LIMIT:
        db.execute("INSERT INTO refunds (order_id, amount, reason, status) "
                   "VALUES (?, ?, ?, 'paid')", (order_id, amount, reason))
        db.execute("UPDATE orders SET refunded = 1 WHERE id = ?", (order_id,))
        db.commit()
        return f"Refund of {amount} coins paid for order {order_id}."
    db.execute("INSERT INTO refunds (order_id, amount, reason, status) "
               "VALUES (?, ?, ?, 'waiting')", (order_id, amount, reason))
    db.commit()
    return (f"Refund of {amount} coins for order {order_id} is waiting for a "
            "person to approve it. Nothing has been paid yet.")

@support.tool()
def hand_to_person(email: str, summary: str) -> str:
    """Pass a case to a human colleague when it is outside the written
    rules, when the customer is upset, or when they ask for a person."""
    db = sqlite3.connect(DB_FILE)
    db.execute("INSERT INTO tickets (email, summary) VALUES (?, ?)",
               (email, summary))
    db.commit()
    return "A person has been asked to write to the customer."

if __name__ == "__main__":
    seed()                  # start every run with the same customers
    support.run()           # talk over stdio, as in Chapter 5
