"""Chapter 9: When One Agent Isn't Enough -- code from the book, run top to bottom."""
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

import json        # tool results travel as JSON text
import textwrap    # to wrap long lines when we print them
import time        # to time each approach
import agent_loop  # the Chapter 2 loop, whose client we will measure
from agent_loop import make_tool, run_agent       # Chapter 2 pieces
from supplier_sheets import SHEETS, SUPPLIERS     # the eight sheets, Chapter 7
from big_catalogues import CATALOGUES             # long versions of the same
import restock_world as shop                      # the store room, Chapter 8

NAMES = [s[0] for s in SUPPLIERS]      # the eight supplier names

def list_suppliers():
    return {"suppliers": NAMES}

def read_sheet(supplier):
    # one supplier's short sheet, found by name
    return {"sheet": SHEETS[NAMES.index(supplier)]}

def read_catalogue(supplier):
    # one supplier's long catalogue, found by name
    return {"catalogue": CATALOGUES[NAMES.index(supplier)]}

who = {"supplier": {"type": "string", "description": "The supplier's name"}}
list_tool = make_tool("list_suppliers", "List the names of all suppliers.",
                      {}, [])
sheet_tool = make_tool("read_sheet", "Read the whole sheet of one supplier.",
                       who, ["supplier"])
catalogue_tool = make_tool("read_catalogue", "Read the whole catalogue of one "
                           "supplier. It is very long.", who, ["supplier"])

# each role is a list of tools: what a helper of that kind is allowed to do
ROLES = {
    "sheet reader": ([sheet_tool], {"read_sheet": read_sheet}),
    "catalogue reader": ([catalogue_tool], {"read_catalogue": read_catalogue}),
    "stock clerk": ([shop.tools[0]], {"check_stock": shop.check_stock}),
    "buyer": ([shop.tools[1]], {"place_order": shop.place_order}),
    "restocker": (shop.tools, shop.available),
}
trace = []     # one row for every helper that runs, so we can see who did what

def delegate(role, task):
    if role not in ROLES:
        return {"error": f"There is no role called {role}. "
                         f"The roles are {list(ROLES)}."}
    role_tools, role_available = ROLES[role]
    # a brand new agent: its context holds only the task and its own work
    run = run_agent(task, role_tools, role_available, max_steps=8)
    trace.append({"role": role, "task": task,
                  "steps": run["steps"], "tokens": run["tokens"]})
    return {"report": run["answer"]}      # only the final report comes back

delegate_tool = make_tool(
    "delegate", "Hand a task to a helper agent that has its own clean "
    "context. Name the role and describe the task completely, because the "
    "helper knows nothing except what you write. Roles: "
    + ", ".join(ROLES) + ".",
    {"role": {"type": "string", "description": "The kind of helper"},
     "task": {"type": "string", "description": "The full task for the helper"}},
    ["role", "task"])

brief = ("Read the sheet of Blue Hill Growers and reply with one line: the "
         "price per kilogram of cardamom and of ginger, and whether each is "
         "in stock.")
report = delegate("sheet reader", brief)
print(report["report"])
print()
print("the helper used", trace[0]["steps"], "steps and",
      trace[0]["tokens"], "tokens")

GOAL_A = ("Do the weekly restock. Check the stock of cardamom, ginger, tea "
          "leaves, cinnamon, milk powder and sugar. For every item that is "
          "below its minimum, order enough kilograms to bring it up to double "
          "its minimum. When you are done, say what you ordered in two "
          "sentences.")

thin = "Restock the low items."   # a short brief, as a hurry might write it

shop.fresh_start()
report = delegate("restocker", thin)
print("thin brief:")
print(textwrap.fill(report["report"], width=64))
shop.show_orders()
print()

shop.fresh_start()
report = delegate("restocker", GOAL_A)      # the full brief, with the rule
print("full brief:")
print(textwrap.fill(report["report"], width=64))
shop.show_orders()

class Metered:
    # wraps the client and notes the tokens of every request
    def __init__(self, real):
        self.real, self.calls = real, []
        self.chat = self.completions = self     # so the old calls still work

    def create(self, **kwargs):
        response = self.real.chat.completions.create(**kwargs)
        self.calls.append((response.usage.prompt_tokens,
                           response.usage.completion_tokens))
        return response

meter = Metered(agent_loop.client)
agent_loop.client = meter      # from now on, every agent is counted

def price_of(prompt, answer):
    # dollars for one request, with Haiku 5.5 rates, which jump above 100,000
    big = prompt > 100_000
    return (prompt * (0.50 if big else 0.10)
            + answer * (2.50 if big else 0.50)) / 1e6

def usage(since):
    # tokens, the largest prompt and the cost of every request after `since`
    used = meter.calls[since:]
    return (sum(p + a for p, a in used), max(p for p, a in used),
            sum(price_of(p, a) for p, a in used))

rows = []     # one row for each approach, to compare at the end

def right_b(answer):
    # the true answers: Golden Leaf at 53 coins and Blue Hill at 7.8 coins
    return all(w in (answer or "")
               for w in ["Golden Leaf", "53", "Blue Hill", "7.8"])

def right_a():
    # the right restock is exactly three orders of the right sizes
    orders = shop.read_ledger()
    sizes = {o["item"]: o["kilos"] for o in orders}
    return len(orders) == 3 and sizes == {"cardamom": 8, "ginger": 9,
                                          "milk powder": 16}

def record(label, task, agents, steps, since, seconds, ok):
    tokens, peak, dollars = usage(since)
    rows.append({"task": task, "label": label, "agents": agents,
                 "steps": steps, "tokens": tokens, "peak": peak,
                 "dollars": round(dollars, 4), "seconds": round(seconds),
                 "ok": ok})
    print(f"{label}: {agents} agent(s), {steps} steps, {tokens} tokens")
    print(f"largest prompt {peak}, cost ${dollars:.4f}, correct: {ok}")

GOAL_B = ("Which supplier has the lowest price per kilogram for cardamom, and "
          "which has the lowest for ginger? Give both prices. Skip any item "
          "marked OUT OF STOCK. Use list_suppliers for the names and "
          "read_sheet to read a sheet. Answer in two sentences.")
sheet_tools = [list_tool, sheet_tool]
sheet_available = {"list_suppliers": list_suppliers, "read_sheet": read_sheet}

start, began = len(meter.calls), time.time()
run = run_agent(GOAL_B, sheet_tools, sheet_available, max_steps=14)
print(textwrap.fill(run["answer"], width=64))
record("one agent", "sheets", 1, run["steps"], start, time.time() - began,
       right_b(run["answer"]))

GOAL_B_TEAM = (GOAL_B + " You cannot read sheets yourself. Send one 'sheet "
               "reader' helper for each sheet, and ask each for one line.")
manager_tools = [list_tool, delegate_tool]
manager_available = {"list_suppliers": list_suppliers, "delegate": delegate}

trace.clear()
start, began = len(meter.calls), time.time()
run = run_agent(GOAL_B_TEAM, manager_tools, manager_available, max_steps=8)
print(textwrap.fill(run["answer"], width=64))
record("manager and helpers", "sheets", 1 + len(trace),
       run["steps"] + sum(t["steps"] for t in trace), start,
       time.time() - began, right_b(run["answer"]))

def show_trace():
    # who did what, and what each one cost
    print(f"{'helper':<18}{'steps':<7}{'tokens':<8}task")
    for t in trace:
        task = textwrap.shorten(t["task"], width=50, placeholder="...")
        print(f"{t['role']:<18}{t['steps']:<7}{t['tokens']:<8}{task}")

show_trace()

shop.fresh_start()
start, began = len(meter.calls), time.time()
run = run_agent(GOAL_A, shop.tools, shop.available, max_steps=12)
print(textwrap.fill(run["answer"], width=64))
shop.show_orders()
record("one agent", "restock", 1, run["steps"], start, time.time() - began,
       right_a())

GOAL_A_TEAM = (GOAL_A + " You have no tools except delegate. Use a 'stock "
               "clerk' helper to check stock and a 'buyer' helper to place "
               "each order.")

shop.fresh_start()
trace.clear()
start, began = len(meter.calls), time.time()
run = run_agent(GOAL_A_TEAM, [delegate_tool], {"delegate": delegate},
                max_steps=10)
print(textwrap.fill(run["answer"], width=64))
shop.show_orders()
record("manager and helpers", "restock", 1 + len(trace),
       run["steps"] + sum(t["steps"] for t in trace), start,
       time.time() - began, right_a())
print()
show_trace()

print("characters in each catalogue:", len(CATALOGUES[0]))
print("catalogues:", len(CATALOGUES))
first = CATALOGUES[0].splitlines()
print()
print("\n".join(first[:4]))

GOAL_C = ("Which supplier has the lowest price per kilogram for whole green "
          "cardamom pods, and which has the lowest for dried ginger root? "
          "Give both prices. Skip any item marked OUT OF STOCK, and ignore "
          "lookalike products such as tea bags, ground spice or biscuits. Use "
          "list_suppliers for the names and read_catalogue to read a "
          "catalogue. Answer in two sentences.")
big_tools = [list_tool, catalogue_tool]
big_available = {"list_suppliers": list_suppliers,
                 "read_catalogue": read_catalogue}

start, began = len(meter.calls), time.time()
run = run_agent(GOAL_C, big_tools, big_available, max_steps=14)
print(textwrap.fill(run["answer"] or "(no answer)", width=64))
record("one agent", "catalogues", 1, run["steps"], start, time.time() - began,
       right_b(run["answer"]))

GOAL_C_TEAM = (GOAL_C + " You cannot read catalogues yourself. Send one "
               "'catalogue reader' helper for each catalogue, and ask each "
               "for one line.")

trace.clear()
start, began = len(meter.calls), time.time()
run = run_agent(GOAL_C_TEAM, manager_tools, manager_available, max_steps=8)
print(textwrap.fill(run["answer"] or "(no answer)", width=64))
record("manager and helpers", "catalogues", 1 + len(trace),
       run["steps"] + sum(t["steps"] for t in trace), start,
       time.time() - began, right_b(run["answer"]))

print(f"{'task':<11}{'approach':<21}{'agents':<7}{'tokens':<8}{'peak':<8}"
      f"{'cost':<9}{'secs':<5}right")
for r in rows:
    print(f"{r['task']:<11}{r['label']:<21}{r['agents']:<7}{r['tokens']:<8}"
          f"{r['peak']:<8}${r['dollars']:<8}{r['seconds']:<5}{r['ok']}")
