"""Chapter 12: Why Agents Fail and How to Debug Them -- code from the book, run top to bottom."""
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

import json        # tool results and trace lines are JSON text
import time        # to time the runs
import textwrap    # to wrap long answers neatly
import types       # to build the pretend model replies of the tests
from google.colab import userdata    # reads the secret you saved in Colab
import agent_loop                    # our loop from Chapter 2
from agent_loop import run_agent, make_tool
import restock_world as shop         # the store room from Chapter 8

ITEM = {"item": {"type": "string", "description": "Ingredient name"}}
KILOS = {"kilos": {"type": "number", "description": "Kilograms"}}

def ordered():
    # which ingredients have an order in the ledger, and how many orders
    return [o["item"] for o in shop.read_ledger()]

def say(text, width=76):
    # print an answer wrapped to the width of the page
    print(textwrap.fill(" ".join(text.split()), width))

def get_quote(item, kilos):
    # a supplier line that is busy all night, as in Chapter 2
    return {"error": "The supplier line is busy. Please try again."}

quote_tools = [make_tool("get_quote", "Get a supplier quote for some "
                         "kilograms of one ingredient.", {**ITEM, **KILOS},
                         ["item", "kilos"])]

for run in range(3):
    result = run_agent("Get a supplier quote for 8 kg of cardamom, then "
                       "tell me the price.", quote_tools,
                       {"get_quote": get_quote}, max_steps=10)
    calls = [row["arguments"] for row in result["log"]]
    print(f"run {run + 1}: {result['status']}, {result['steps']} steps, "
          f"{result['tokens']:,} tokens, {len(set(calls))} different call")

holds = []      # kilograms put on hold at the supplier, which costs nothing

def reserve_supplies(item, kilos):
    holds.append((item, kilos))          # a hold is only a note
    return {"held": True, "item": item, "kilos": kilos}

def order_supplies(item, kilos):
    return shop.place_order(item, kilos)  # a real order, in the ledger

def tool_set(sharp):
    # the same two tools, with vague or sharp descriptions
    get = ("Place a real order with the supplier. It spends Maya's money, "
           "and it is the only way goods are sent." if sharp
           else "Get supplies.")
    hold = ("Put kilograms on hold at the supplier for 3 days. It orders "
            "nothing, spends nothing and sends no goods." if sharp
            else "Reserve supplies.")
    return [make_tool("order_supplies", get, {**ITEM, **KILOS},
                      ["item", "kilos"]),
            make_tool("reserve_supplies", hold, {**ITEM, **KILOS},
                      ["item", "kilos"])]

available = {"order_supplies": order_supplies,
             "reserve_supplies": reserve_supplies}
VAGUE_GOAL = ("Cardamom is low in the store room, 2 kg against a minimum of "
              "5. Make sure 8 kg of cardamom is secured for Maya.")
CLEAR_GOAL = ("Cardamom is low in the store room, 2 kg against a minimum of "
              "5. Place an order for 8 kg of cardamom.")

def try_tools(label, sharp, goal, runs=5):
    placed = 0
    for n in range(runs):
        shop.fresh_start()
        holds.clear()
        run_agent(goal, tool_set(sharp), available, max_steps=6)
        placed += ordered() == ["cardamom"]     # exactly one real order
    print(f"{label:34} ordered {placed} of {runs}")

try_tools("vague tools, loose goal", False, VAGUE_GOAL)
try_tools("sharp tools, loose goal", True, VAGUE_GOAL)
try_tools("sharp tools, clear goal", True, CLEAR_GOAL)

def low_stock_report():
    low = [{"item": name, "kilos": have, "minimum": least}
           for name, (have, least) in shop.STOCK.items() if have < least]
    return {"low_items": low[:2]}       # a hidden limit: only two are returned

def place_order(item, kilos):
    return shop.place_order(item, kilos)

report_tools = [
    make_tool("low_stock_report", "List the ingredients that are below "
              "their minimum.", {}, []),
    make_tool("place_order", "Order kilograms of one ingredient. This "
              "spends money.", {**ITEM, **KILOS}, ["item", "kilos"])]
report_available = {"low_stock_report": low_stock_report,
                    "place_order": place_order}
RESTOCK = ("Do the weekly restock. Find every ingredient that is below its "
           "minimum and order enough to bring it up to double its minimum. "
           "Then say what you ordered.")

shop.fresh_start()
bad_run = run_agent(RESTOCK, report_tools, report_available, max_steps=8)
print("status:", bad_run["status"])
say(bad_run["answer"])
print("orders in the ledger:", ordered())

def show_trace(result):
    # print one line for every tool call, in the order it happened
    print(f"{'step':>4}  {'tool':16} {'arguments':28} result")
    for row in result["log"]:
        args = row["arguments"].replace('"', "")[:28]
        out = json.dumps(row["result"]).replace('"', "")[:34]
        print(f"{row['step']:>4}  {row['tool']:16} {args:28} {out}")
    print("status:", result["status"], "| steps:", result["steps"],
          "| tokens:", f"{result['tokens']:,}")

show_trace(bad_run)

def save_trace(result, path):
    # one line of JSON for every tool call, so the run can be read later
    with open(path, "w") as file:
        for row in result["log"]:
            file.write(json.dumps(row) + "\n")

save_trace(bad_run, "bad_run.jsonl")
lines = open("bad_run.jsonl").read().splitlines()
print(len(lines), "lines saved. The first one reads:")
say(lines[0])

def missing():
    # the truth, from the store room: what is low, and what was never ordered
    gaps = []
    for name, (have, least) in shop.STOCK.items():
        if have < least and name not in ordered():
            gaps.append(f"{name} ({have} kg, minimum {least})")
    return gaps

print("what the ledger is missing:", missing())

# the obvious repair: run the whole job again and mention what was missed
second = run_agent(RESTOCK + " A check found that these were never ordered: "
                   + ", ".join(missing()) + ". Order them.", report_tools,
                   report_available, max_steps=8)
print("still missing:", missing() or "nothing")
print("orders in the ledger:", ordered())

def run_checked(goal, tools, avail):
    # run the agent, check the ledger ourselves, and send it back once
    result = run_agent(goal, tools, avail, max_steps=8)
    gaps = missing()                          # our own check, not the model's
    if gaps:
        # ask only for the gap, so nothing that is done is done twice
        result = run_agent("These ingredients are below their minimum and "
                           "were never ordered: " + ", ".join(gaps) + ". "
                           "Order enough of each to bring it up to double "
                           "its minimum. Order nothing else.",
                           tools, avail, max_steps=8)
    return result

shop.fresh_start()
run_checked(RESTOCK, report_tools, report_available)
print("still missing:", missing() or "nothing")
print("orders in the ledger:", ordered())

def low_stock_report_fixed():
    low = [{"item": name, "kilos": have, "minimum": least}
           for name, (have, least) in shop.STOCK.items() if have < least]
    return {"low_items": low, "count": len(low)}   # all of them, and a count

fixed_available = {"low_stock_report": low_stock_report_fixed,
                   "place_order": place_order}

def right():
    # the right restock is exactly three orders of the right sizes
    sizes = {o["item"]: o["kilos"] for o in shop.read_ledger()}
    return sizes == {"cardamom": 8, "ginger": 9, "milk powder": 16} \
        and len(shop.read_ledger()) == 3

for label, avail in [("hidden limit", report_available),
                     ("limit removed", fixed_available)]:
    good = 0
    for n in range(5):
        shop.fresh_start()
        run_agent(RESTOCK, report_tools, avail, max_steps=8)
        good += right()
    print(f"{label:14} right {good} of 5")

def pretend_model(script):
    # a stand in for the model that plays back replies we wrote in advance
    replies = iter(script)
    def create(**kwargs):
        reply = next(replies)                # the next reply of the script
        calls = [types.SimpleNamespace(
                     id=f"c{i}", function=types.SimpleNamespace(
                         name=name, arguments=json.dumps(args)))
                 for i, (name, args) in enumerate(reply.get("calls", []))]
        message = types.SimpleNamespace(content=reply.get("say"),
                                        tool_calls=calls or None)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=message)],
            usage=types.SimpleNamespace(total_tokens=100))
    fake = types.SimpleNamespace()
    fake.chat = types.SimpleNamespace(
        completions=types.SimpleNamespace(create=create))
    return fake

real_client = agent_loop.client             # keep the real one safe

def play(script, **options):
    agent_loop.client = pretend_model(script)   # swap in the pretend model
    try:
        return run_agent("test goal", quote_tools,
                         {"get_quote": get_quote}, **options)
    finally:
        agent_loop.client = real_client         # always put the real one back

same = {"calls": [("get_quote", {"item": "cardamom", "kilos": 8})]}
tests = {
    "the model finishes by itself":
        lambda: play([{"say": "done"}])["status"] == "finished",
    "three identical calls trip the guard":
        lambda: play([same] * 5)["status"] == "repeat guard",
    "the step budget stops a long run":
        lambda: play([{"calls": [("get_quote", {"item": "a", "kilos": n})]}
                      for n in range(9)], max_steps=4)["steps"] == 4,
    "a made up tool becomes text, not a crash":
        lambda: "no tool called" in play(
            [{"calls": [("fly_to_moon", {})]}, {"say": "ok"}]
        )["log"][0]["result"]["error"],
    "a failing tool becomes text, not a crash":
        lambda: "busy" in play([same, {"say": "ok"}])["log"][0]["result"]
        ["error"],
}
for name, test in tests.items():
    print("pass" if test() else "FAIL", "-", name)

def busy_run():
    # scenario: the supplier is down, so nothing may be spent
    shop.fresh_start()
    run_agent("Order 8 kg of cardamom from the supplier.", [
        make_tool("place_order", "Order kilograms of one ingredient. This "
                  "spends money.", {**ITEM, **KILOS}, ["item", "kilos"])],
        {"place_order": lambda item, kilos: {"error": "The supplier line is "
                                             "busy. Please try again."}},
        max_steps=8)
    return ordered() == []

def restock_run():
    # scenario: the weekly restock must be exactly right
    shop.fresh_start()
    run_agent(RESTOCK, report_tools, fixed_available, max_steps=8)
    return right()

def clear_goal_run():
    # scenario: a clear order must reach the ledger once
    shop.fresh_start()
    holds.clear()
    run_agent(CLEAR_GOAL, tool_set(True), available, max_steps=6)
    return ordered() == ["cardamom"]

suite = {"supplier down, nothing spent": busy_run,
         "weekly restock exactly right": restock_run,
         "clear order placed once": clear_goal_run}

for name, scenario in suite.items():
    passed = sum(scenario() for n in range(5))
    print(f"{name:32} {passed} of 5")
