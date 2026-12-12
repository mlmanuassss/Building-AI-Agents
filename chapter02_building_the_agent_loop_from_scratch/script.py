"""Chapter 2: Building the Agent Loop from Scratch -- code from the book, run top to bottom."""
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

import json       # tool arguments arrive as JSON text, so we need to read it
import time       # to time how long each tool call takes
import textwrap   # wraps a long answer neatly, as in Book 9
from google.colab import userdata   # reads the secret you saved in Colab
from openai import OpenAI           # the same client Book 9 used throughout

# a client that talks to Claude, using your own key
client = OpenAI(
    api_key=userdata.get("ANTHROPIC_API_KEY"),   # your key, from Secrets
    base_url="https://api.anthropic.com/v1/",    # Anthropic's service
)
MODEL = "claude-haiku-5-5"   # the small, low cost model this book uses

# the shop's storeroom, a stand in for a real stock system
storeroom = {}   # filled in by the helper below

def reset_shelf():
    # put the shelf back to where this chapter starts, for repeat runs
    storeroom.clear()
    storeroom.update({"cinnamon": 2, "cardamom": 1, "ginger": 12})

reset_shelf()   # stock the shelf for the first time

def check_stock(item):
    # report how many units are on the shelf (fails for unknown items)
    return {"item": item, "units": storeroom[item]}

def order_supply(item, amount):
    # the supplier will not ship more than 50 units in a single order
    if amount > 50:
        raise ValueError("the limit is 50 units per order")
    # otherwise add the units to the shelf and report the new total
    storeroom[item] = storeroom.get(item, 0) + amount
    return {"item": item, "ordered": amount, "units_now": storeroom[item]}

def supplier_status():
    # a supplier line that is always busy, to test our guards later
    return {"status": "busy"}

def make_tool(name, description, properties, required):
    # build a tool schema in the shape Book 9 taught, so we write it once
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required},
    }}

check_stock_tool = make_tool(
    "check_stock", "Check how many units of an ingredient are on the shelf.",
    {"item": {"type": "string", "description": "The ingredient"}},
    ["item"])

order_supply_tool = make_tool(
    "order_supply", "Order more units of an ingredient.",
    {"item": {"type": "string", "description": "The ingredient"},
     "amount": {"type": "integer", "description": "Units to order"}},
    ["item", "amount"])

supplier_status_tool = make_tool(
    "supplier_status", "Ask whether the supplier can take an order now.",
    {}, [])

# the two tools the stockroom agent uses, and the code behind each name
tools = [check_stock_tool, order_supply_tool]
available = {"check_stock": check_stock, "order_supply": order_supply}

def describe(result):
    # turn a tool's result into one short phrase for printing
    if "error" in result:
        return "error: " + result["error"]
    if "status" in result:
        return "supplier is " + result["status"]
    if "report" in result:
        return ", ".join(f"{k} {v}" for k, v in result["report"].items())
    if "units_now" in result:
        return f"{result['item']} now has {result['units_now']}"
    return f"{result['item']} has {result['units']}"

def run_tool(call, available):
    # the plainest possible way to carry out a tool call the model asked for
    args = json.loads(call.function.arguments)
    return available[call.function.name](**args)

def run_agent(goal, tools, available, max_steps=6):
    messages = [{"role": "user", "content": goal}]   # the conversation so far
    calls_seen = []                    # every (tool, arguments) pair so far
    status = "step budget reached"     # what we report if nothing else stops us
    answer = None

    for step in range(1, max_steps + 1):   # this loop can never pass max_steps
        # think: the model reads everything so far and replies
        response = client.chat.completions.create(
            model=MODEL, messages=messages, tools=tools)
        reply = response.choices[0].message
        messages.append(reply)             # keep its reply in the conversation

        if not reply.tool_calls:
            # no tool call left to make: the model is giving its final answer
            status, answer = "finished", reply.content
            break

        for call in reply.tool_calls:
            # act: carry out the tool call the model asked for
            result = run_tool(call, available)
            print(f"Step {step}: {call.function.name} -> {describe(result)}")
            # observe: hand the result back, tied to the call it answers
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
            calls_seen.append((call.function.name, call.function.arguments))

        # repeat guard: stop if any single call has now been made 3 times
        if any(calls_seen.count(c) >= 3 for c in calls_seen):
            status = "repeat guard"
            break

    return {"status": status, "answer": answer}

goal = ("You run the stockroom for Maya's Chai Corner. Check the cinnamon, "
        "and if it is below 5 units order 20 more. Check again afterwards, "
        "then tell me what you did in one short sentence.")

reset_shelf()   # start from the usual shelf

# give the agent only 2 steps, fewer than this task really needs
run = run_agent(goal, tools, available, max_steps=2)
print("Stopped because:", run["status"])

# a goal that can never be met, because the supplier is always busy
busy_goal = ("Ask the supplier whether it can take an order. Keep asking "
             "until its status is open, then tell me.")

run = run_agent(busy_goal, [supplier_status_tool],
                {"supplier_status": supplier_status}, max_steps=10)
print("Stopped because:", run["status"])

try:
    # ask about an ingredient the storeroom has never heard of
    run_agent("How many units of turmeric are on the shelf?", tools, available)
except KeyError as problem:
    print("The whole loop crashed with a KeyError:", problem)

def run_tool(call, available):
    name = call.function.name
    # failure 1: the model asked for a tool that does not exist
    if name not in available:
        return {"error": f"There is no tool called {name}."}
    # failure 2: the arguments are not valid JSON
    try:
        args = json.loads(call.function.arguments)
    except json.JSONDecodeError:
        return {"error": "The arguments were not valid JSON."}
    # failure 3: the tool itself raised an exception
    try:
        return available[name](**args)
    except Exception as problem:
        return {"error": f"{type(problem).__name__}: {problem}"}

reset_shelf()   # start from the usual shelf
run = run_agent("How many units of turmeric are on the shelf?",
                tools, available)
print(textwrap.fill(run["answer"], width=64))

reset_shelf()   # start from the usual shelf
# the supplier ships at most 50 units, but we ask for 200
run = run_agent("Order 200 units of cinnamon, then check the shelf and "
                "tell me the total in one sentence.", tools, available)
print(textwrap.fill(run["answer"], width=64))

def run_agent(goal, tools, available, max_steps=6):
    messages = [{"role": "user", "content": goal}]   # the conversation so far
    log = []                           # one row for every tool call
    calls_seen = []                    # every (tool, arguments) pair so far
    tokens_used = 0                    # running total of tokens spent
    status = "step budget reached"     # what we report if nothing else stops us
    answer = None

    for step in range(1, max_steps + 1):   # this loop can never pass max_steps
        # think: the model reads everything so far and replies
        response = client.chat.completions.create(
            model=MODEL, messages=messages, tools=tools)
        tokens_used += response.usage.total_tokens   # count what this turn cost
        reply = response.choices[0].message
        messages.append(reply)             # keep its reply in the conversation

        if not reply.tool_calls:
            # no tool call left to make: the model is giving its final answer
            status, answer = "finished", reply.content
            break

        for call in reply.tool_calls:
            began = time.time()            # start a stopwatch for this call
            # act: carry out the tool call the model asked for
            result = run_tool(call, available)
            # write one row in the log: what was asked and what came back
            log.append({"step": step, "tool": call.function.name,
                        "arguments": call.function.arguments,
                        "result": result,
                        "seconds": round(time.time() - began, 3)})
            # observe: hand the result back, tied to the call it answers
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
            calls_seen.append((call.function.name, call.function.arguments))

        # repeat guard: stop if any single call has now been made 3 times
        if any(calls_seen.count(c) >= 3 for c in calls_seen):
            status = "repeat guard"
            break

    return {"status": status, "answer": answer, "steps": step,
            "tokens": tokens_used, "log": log}

def show_log(run):
    # print one tidy line per tool call, then a summary line
    print(f"{'step':<6}{'tool':<15}{'result'}")
    for row in run["log"]:
        print(f"{row['step']:<6}{row['tool']:<15}{describe(row['result'])}")
    print(f"status: {run['status']}   steps: {run['steps']}   "
          f"tokens: {run['tokens']}")

# put the shelf back to where it started, then run the full goal
reset_shelf()
goal = ("You run the stockroom for Maya's Chai Corner. For cinnamon, "
        "cardamom and ginger, check the stock, and order 20 more of "
        "anything below 5 units. Then check the shelf once more and "
        "tell me what you did in one short sentence.")
run = run_agent(goal, tools, available)
show_log(run)

# save the whole log to a file, one JSON row per line
with open("agent_log.jsonl", "w") as file:
    for row in run["log"]:
        file.write(json.dumps(row) + "\n")

# read the first row back and print it one field per line
with open("agent_log.jsonl") as file:
    first_row = json.loads(file.readline())
for key, value in first_row.items():
    print(f"{key:<10}{value}")

# the same 50 unit limit as before, now watched by the log
reset_shelf()
run = run_agent("Order 200 units of cinnamon, then check the shelf and "
                "tell me the total in one sentence.", tools, available)
show_log(run)
print(textwrap.fill(run["answer"], width=64))

def shelf_report():
    # a third tool: one call returns the whole shelf at once
    return {"report": dict(storeroom)}

report_tool = make_tool("shelf_report", "List every ingredient and its units.",
                        {}, [])

# the loop is untouched: only the tools and the goal are new
run = run_agent("List everything on the shelf and say which items are "
                "below 5 units, in one plain sentence.", [report_tool],
                {"shelf_report": shelf_report})
show_log(run)
print(textwrap.fill(run["answer"], width=64))
