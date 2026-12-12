"""Chapter 1: What Makes an Agent -- code from the book, run top to bottom."""
# Outside Colab the book's `from google.colab import userdata` is replaced by a stand in
# that reads your key from the environment variable ANTHROPIC_API_KEY.
import os, sys, types
sys.path.insert(0, os.getcwd())             # files the script writes, such as an MCP server
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shared"))
try:
    from google.colab import userdata          # works inside Colab
except ImportError:
    _g, _c, _u = types.ModuleType("google"), types.ModuleType("google.colab"), types.ModuleType("google.colab.userdata")
    _u.get = lambda name: os.environ[name]     # read the key from the environment
    _c.userdata, _g.colab = _u, _c
    sys.modules.update({"google": _g, "google.colab": _c, "google.colab.userdata": _u})

from google.colab import userdata   # reads the secret you saved in Colab
from openai import OpenAI           # the same client Book 9 used throughout

# a client that talks to Claude, using your own key
client = OpenAI(
    api_key=userdata.get("ANTHROPIC_API_KEY"),   # your key, read from Secrets
    base_url="https://api.anthropic.com/v1/",    # Anthropic's service
)
MODEL = "claude-haiku-5-5"          # the small, low cost model this book uses

# the shop's storeroom, a stand in for a real stock system
storeroom = {"cinnamon": 2}   # only 2 units left, well below a safe level

def check_stock(item):
    # look up how many units of an ingredient are on the shelf right now
    return {"item": item, "units": storeroom.get(item, 0)}

def order_supply(item, amount):
    # add the ordered amount to the shelf and report the new total
    storeroom[item] = storeroom.get(item, 0) + amount
    return {"item": item, "ordered": amount, "units_now": storeroom[item]}

check_stock_tool = {
    "type": "function",
    "function": {
        "name": "check_stock",
        "description": (
            "Check how many units of an ingredient "
            "are on the shelf right now."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "item": {
                    "type": "string",
                    "description": "The ingredient, such as cinnamon",
                },
            },
            "required": ["item"],
        },
    },
}

order_supply_tool = {
    "type": "function",
    "function": {
        "name": "order_supply",
        "description": "Order more units of an ingredient.",
        "parameters": {
            "type": "object",
            "properties": {
                "item": {
                    "type": "string",
                    "description": "The ingredient to order",
                },
                "amount": {
                    "type": "integer",
                    "description": "How many units to order",
                },
            },
            "required": ["item", "amount"],
        },
    },
}

tools = [check_stock_tool, order_supply_tool]

import json       # the model's tool arguments arrive as a JSON encoded string
import textwrap   # Book 9's trick for wrapping a long answer neatly

available = {"check_stock": check_stock, "order_supply": order_supply}

def describe(result):
    # turn a tool's result into one short line for the log below
    if "units_now" in result:
        return f"{result['item']} now at {result['units_now']} units"
    return f"{result['item']} at {result['units']} units"

goal = ("You run the stockroom for Maya's Chai Corner. Make sure we do not "
        "run out of cinnamon: check the current stock, and if it is below "
        "5 units, order 20 more. Check again afterwards to confirm the "
        "shelf is stocked, then tell me what you did in one short sentence.")
messages = [{"role": "user", "content": goal}]

step = 0
while True:
    step += 1
    # think: the model sees the whole conversation so far and replies
    response = client.chat.completions.create(model=MODEL, messages=messages, tools=tools)
    reply = response.choices[0].message
    messages.append(reply)   # keep the model's own reply in the conversation

    if not reply.tool_calls:
        # no tool call left to make: the model is giving its final answer
        print(f"Step {step}: final answer ->")
        print(textwrap.fill(reply.content, width=64))
        break

    # act: run every tool call the model asked for in this turn
    for call in reply.tool_calls:
        name = call.function.name
        args = json.loads(call.function.arguments)
        result = available[name](**args)
        print(f"Step {step}: {name} -> {describe(result)}")
        # observe: hand the result back as its own message, tied to this call
        messages.append({"role": "tool", "tool_call_id": call.id,
                          "content": json.dumps(result)})

    if step > 8:
        # a plain safety net for today; Chapter 2 builds one properly
        print("Stopping: too many steps.")
        break
