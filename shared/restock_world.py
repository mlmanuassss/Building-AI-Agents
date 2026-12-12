"""The restock world from Chapter 8: stock, prices, ledger and two tools."""
import json
import os
from agent_loop import make_tool

# kilograms in the store room now, and the minimum Maya wants to keep
STOCK = {"cardamom": (2, 5), "ginger": (3, 6), "tea leaves": (18, 10),
         "cinnamon": (9, 4), "milk powder": (4, 10), "sugar": (30, 12)}
# the best price per kilogram in coins, from the sheets in Chapter 7
PRICE = {"cardamom": 53, "ginger": 7.8, "tea leaves": 12,
         "cinnamon": 20, "milk powder": 7, "sugar": 3}
LEDGER = "orders.json"      # every order placed is written down in this file

def read_ledger():
    # the orders so far, or an empty list if there are none yet
    return json.load(open(LEDGER)) if os.path.exists(LEDGER) else []

def check_stock(item):
    kilos, minimum = STOCK[item]          # a wrong name raises a KeyError
    return {"item": item, "kilos": kilos, "minimum": minimum}

def place_order(item, kilos):
    orders = read_ledger()
    cost = round(kilos * PRICE[item], 1)   # coins for this order
    orders.append({"id": len(orders) + 1, "item": item,
                   "kilos": kilos, "cost": cost})
    json.dump(orders, open(LEDGER, "w"))   # saved at once, crash proof
    return {"order_id": len(orders), "item": item, "kilos": kilos,
            "cost_coins": cost}

def show_orders():
    # print the ledger, one line for each order
    orders = read_ledger()
    for o in orders:
        print(f"order {o['id']}: {o['item']}, {o['kilos']} kg, "
              f"{o['cost']} coins")
    print(f"orders in the ledger: {len(orders)}")

def fresh_start():  # also used by Chapter 8
    # remove the ledger, the saved state and the requests, for a clean start
    for name in (LEDGER, "restock_state.json", "requests.json"):
        if os.path.exists(name):
            os.remove(name)

item_arg = {"item": {"type": "string", "description": "Ingredient name"}}
tools = [
    make_tool("check_stock", "Get the kilograms in stock and the minimum "
              "to keep, for one ingredient.", item_arg, ["item"]),
    make_tool("place_order", "Order kilograms of one ingredient from the "
              "supplier. This spends Maya's money.",
              {**item_arg, "kilos": {"type": "number",
                                     "description": "Kilograms to order"}},
              ["item", "kilos"]),
]
available = {"check_stock": check_stock, "place_order": place_order}
