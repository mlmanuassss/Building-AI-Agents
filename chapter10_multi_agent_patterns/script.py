"""Chapter 10: Multi Agent Patterns -- code from the book, run top to bottom."""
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
import re          # to read a restock plan written as text
import textwrap    # to wrap long lines when we print them
import time        # to time each approach
from concurrent.futures import ThreadPoolExecutor   # runs jobs at the same time
import agent_loop                                    # the Chapter 2 loop
from agent_loop import MODEL, make_tool, run_agent, run_tool
from team_kit import meter, usage, read_sheet, read_catalogue, NAMES
from team_kit import list_tool, sheet_tool, catalogue_tool, list_suppliers
import restock_world as shop                         # the store room, Chapter 8

def make_team(roles):
    trace = []        # who did what, for this team only
    def delegate(role, task):
        if role not in roles:
            return {"error": f"There is no role called {role}. "
                             f"The roles are {list(roles)}."}
        role_tools, role_available = roles[role]
        # a brand new agent, with a clean context and only its own tools
        run = run_agent(task, role_tools, role_available, max_steps=8)
        trace.append({"role": role, "task": task,
                      "steps": run["steps"], "tokens": run["tokens"]})
        return {"report": run["answer"]}
    tool = make_tool(
        "delegate", "Hand a task to a helper agent that has its own clean "
        "context. Name the role and describe the task completely, because "
        "the helper knows nothing except what you write. Roles: "
        + ", ".join(roles) + ".",
        {"role": {"type": "string", "description": "The kind of helper"},
         "task": {"type": "string", "description": "The full task"}},
        ["role", "task"])
    return delegate, tool, trace

STOCK_CLERK = ([shop.tools[0]], {"check_stock": shop.check_stock})
BUYER = ([shop.tools[1]], {"place_order": shop.place_order})
ALL_ROLES = {                       # the long list that failed in Chapter 9
    "sheet reader": ([sheet_tool], {"read_sheet": read_sheet}),
    "catalogue reader": ([catalogue_tool], {"read_catalogue": read_catalogue}),
    "stock clerk": STOCK_CLERK, "buyer": BUYER,
    "restocker": (shop.tools, shop.available),
}
NARROW_ROLES = {"stock clerk": STOCK_CLERK, "buyer": BUYER}

GOAL_A = ("Do the weekly restock. Check the stock of cardamom, ginger, tea "
          "leaves, cinnamon, milk powder and sugar. For every item that is "
          "below its minimum, order enough kilograms to bring it up to double "
          "its minimum. When you are done, say what you ordered in two "
          "sentences.")
TEAM_GOAL = (GOAL_A + " You have no tools except delegate. Use a 'stock "
             "clerk' helper to check stock and a 'buyer' helper to place "
             "each order.")
BRIEF_RULE = ("Write every task for a helper in full. Name the exact items, "
              "state the rule for how many kilograms to order, and say what "
              "the reply must contain.")

def right_a():
    # the right restock is exactly three orders of the right sizes
    orders = shop.read_ledger()
    sizes = {o["item"]: o["kilos"] for o in orders}
    return len(orders) == 3 and sizes == {"cardamom": 8, "ginger": 9,
                                          "milk powder": 16}

results = []      # one row for each experiment of the chapter

def trial(label, roles, extra="", runs=5):
    delegate, tool, trace = make_team(roles)
    right, spent = 0, 0
    print(label)
    for n in range(1, runs + 1):
        shop.fresh_start()
        trace.clear()
        start = len(meter.calls)
        run_agent(TEAM_GOAL + extra, [tool], {"delegate": delegate},
                  max_steps=10)
        tokens = usage(start)[0]
        ok = right_a()
        right, spent = right + ok, spent + tokens
        print(f"  run {n}: {'right' if ok else 'wrong'}, "
              f"{1 + len(trace)} agents, {tokens} tokens")
    results.append({"label": label, "right": right, "runs": runs,
                    "tokens": round(spent / runs)})

trial("all five roles", ALL_ROLES)
trial("two roles", NARROW_ROLES)
trial("two roles and a rule for briefs", NARROW_ROLES, " " + BRIEF_RULE)

print(f"{'setup':<34}{'right':<8}{'tokens per run'}")
for r in results:
    print(f"{r['label']:<34}{str(r['right']) + ' of ' + str(r['runs']):<8}"
          f"{r['tokens']}")

def run_handoff(agents, start, goal, max_steps=14):
    messages = [{"role": "user", "content": goal}]   # one shared conversation
    holder, path, tokens = start, [start], 0         # who holds control
    for step in range(1, max_steps + 1):
        agent = agents[holder]
        # the agent's own tools, plus one transfer tool for each colleague
        transfers = [make_tool("transfer_to_" + name, agents[name]["about"],
                               {}, []) for name in agent["handoffs"]]
        offered = agent["tools"] + transfers
        system = {"role": "system", "content": agent["instructions"]}
        shown = [system] + messages
        response = agent_loop.client.chat.completions.create(
            model=MODEL, messages=shown, parallel_tool_calls=False,
            **({"tools": offered} if offered else {}))
        tokens += response.usage.total_tokens
        reply = response.choices[0].message
        messages.append(reply)
        if not reply.tool_calls:                     # the holder answered
            return {"answer": reply.content, "path": path, "steps": step,
                    "tokens": tokens}
        for call in reply.tool_calls:
            if call.function.name.startswith("transfer_to_"):
                holder = call.function.name[len("transfer_to_"):]
                path.append(holder)             # control moves, context stays
                result = {"transferred_to": holder}
            else:
                result = run_tool(call, agent["available"])
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
    return {"answer": None, "path": path, "steps": max_steps, "tokens": tokens}

agents = {
    "clerk": {
        "about": "Hand over to the stock clerk, who checks stock.",
        "instructions": "You are the stock clerk. Check the stock of every "
            "ingredient the job names. If the job only asks a question about "
            "stock, answer it yourself. If the job asks for a restock and you "
            "know which items are low, hand over to the buyer. Never place "
            "orders yourself.",
        "tools": [shop.tools[0]],
        "available": {"check_stock": shop.check_stock},
        "handoffs": ["buyer"]},
    "buyer": {
        "about": "Hand over to the buyer, who places orders.",
        "instructions": "You are the buyer. Use the stock results already in "
            "the conversation and the rule in the job to place every order "
            "that is needed. Do not check stock again. When you are done, say "
            "what you ordered in two sentences.",
        "tools": [shop.tools[1]],
        "available": {"place_order": shop.place_order},
        "handoffs": []},
}

shop.fresh_start()
start = len(meter.calls)
run = run_handoff(agents, "clerk", GOAL_A)
print("control passed along:", " -> ".join(run["path"]))
print(textwrap.fill(run["answer"], width=64))
shop.show_orders()
print(f"steps: {run['steps']}   tokens: {usage(start)[0]}")
print("correct:", right_a())

agents["triage"] = {
    "about": "Hand over to the front desk, which reads each message.",
    "instructions": "You are the front desk of Maya's Chai Corner. Read the "
        "message and hand it to the right colleague at once. The clerk "
        "answers questions about stock. The buyer places orders that a "
        "person has asked for. Do not answer anything yourself.",
    "tools": [], "available": {}, "handoffs": ["clerk", "buyer"]}

messages = ["Do we have enough sugar for the weekend?",
            "Please order 5 kg of ginger today."]
shop.fresh_start()
for text in messages:
    run = run_handoff(agents, "triage", text)
    print("message:", text)
    print("  path:", " -> ".join(run["path"]))
    print("  answer:", textwrap.shorten(run["answer"], width=70))
shop.show_orders()

RULE = ("For every item whose stock is below its minimum, order enough "
        "kilograms to bring it up to double its minimum. Never order an item "
        "that is at or above its minimum.")

def review(plan, extra=""):
    # an independent agent: it sees the rule and the plan, not the work behind
    task = (f"{RULE}\n\nHere is a proposed restock plan:\n{plan}\n\n"
            "Check it yourself with check_stock for every item. Start your "
            "reply with VERDICT: APPROVE or VERDICT: REJECT, then give one "
            "or two sentences of reasons. " + extra)
    run = run_agent(task, [shop.tools[0]], {"check_stock": shop.check_stock},
                    max_steps=10)
    verdict = run["answer"].strip().splitlines()[0].upper()
    return "APPROVE" in verdict and "REJECT" not in verdict, run["answer"]

plans = {
    "correct plan": ("cardamom 8 kg, ginger 9 kg, milk powder 16 kg", True),
    "ginger too small": ("cardamom 8 kg, ginger 6 kg, milk powder 16 kg",
                         False),
    "an item not needed": ("cardamom 8 kg, ginger 9 kg, milk powder 16 kg, "
                           "tea leaves 5 kg", False),
    "a decimal slip": ("cardamom 80 kg, ginger 9 kg, milk powder 16 kg",
                       False),
    "an item missing": ("cardamom 8 kg, ginger 9 kg", False),
}
caught = 0
for label, (plan, should_pass) in plans.items():
    approved, reasons = review(plan)
    ok = approved == should_pass
    caught += ok
    print(f"{label}: {'approved' if approved else 'rejected'}"
          f"  ({'as it should' if ok else 'WRONG'})")
    print("   ", textwrap.shorten(reasons.split("\n", 1)[-1], width=72))
print(f"\nthe reviewer judged {caught} of {len(plans)} plans correctly")

THOROUGH = ("The six ingredients are cardamom, ginger, tea leaves, "
            "cinnamon, milk powder and sugar. Work through them one at a "
            "time. For each, say whether it needs an order and whether the "
            "plan contains it. Reject the plan if something that is needed "
            "is missing or anything in it is wrong.")

for label in ["an item missing", "correct plan"]:
    plan, should_pass = plans[label]
    approved, reasons = review(plan, THOROUGH)
    ok = approved == should_pass
    print(f"{label}: {'approved' if approved else 'rejected'}"
          f"  ({'as it should' if ok else 'WRONG'})")
    print("   ", textwrap.shorten(reasons.split("\n", 1)[-1], width=72))

def propose(draft=None, feedback=None):
    task = (f"{RULE}\nUse check_stock to look at every ingredient, then reply "
            "with a restock plan as one line, such as 'cardamom 8 kg, "
            "ginger 9 kg', and nothing else.")
    if draft:
        task += (f"\n\nA reviewer rejected this draft: {draft}\n"
                 f"The reviewer said: {feedback}\nWrite a corrected plan.")
    run = run_agent(task, [shop.tools[0]], {"check_stock": shop.check_stock},
                    max_steps=10)
    return run["answer"].strip().splitlines()[0]   # the plan line only

def place_plan(plan):
    # our own code places the orders, once a plan has been approved
    for item, kilos in re.findall(r"([a-z ]+?)\s+(\d+(?:\.\d+)?)\s*kg", plan):
        if item.strip(", ") in shop.PRICE:
            shop.place_order(item.strip(", "), float(kilos))

def reviewed_restock(first_draft=None, rounds=3):
    plan = first_draft or propose()
    for n in range(1, rounds + 1):
        approved, reasons = review(plan, THOROUGH)
        print(f"round {n}: {plan}")
        print("   ", "approved" if approved else "rejected")
        if approved:
            place_plan(plan)
            return plan
        plan = propose(plan, reasons)    # back to the author with the feedback
    print("no approved plan after", rounds, "rounds: ask a person")

shop.fresh_start()
reviewed_restock(first_draft="cardamom 8 kg, ginger 6 kg, milk powder 16 kg")
shop.show_orders()

def make_parallel(roles):
    delegate, _, trace = make_team(roles)
    def delegate_many(jobs):
        # run every job on its own thread, and keep the reports in order
        with ThreadPoolExecutor(max_workers=8) as pool:
            reports = list(pool.map(
                lambda job: delegate(job["role"], job["task"]), jobs))
        return {"reports": reports}
    job = {"type": "object", "properties": {"role": {"type": "string"},
                                            "task": {"type": "string"}},
           "required": ["role", "task"]}
    tool = make_tool("delegate_many", "Hand several tasks to helper agents "
                     "that all work at the same time. Describe each task "
                     "completely. Roles: " + ", ".join(roles) + ".",
                     {"jobs": {"type": "array", "items": job,
                               "description": "One entry for each helper"}},
                     ["jobs"])
    return delegate_many, tool, trace

READERS = {"catalogue reader": ([catalogue_tool],
                                {"read_catalogue": read_catalogue})}
GOAL_C = ("Which supplier has the lowest price per kilogram for whole green "
          "cardamom pods, and which has the lowest for dried ginger root? "
          "Give both prices. Skip any item marked OUT OF STOCK, and ignore "
          "lookalike products such as tea bags, ground spice or biscuits. Use "
          "list_suppliers for the names. You cannot read catalogues "
          "yourself. Answer in two sentences.")

def right_c(answer):
    return all(w in (answer or "") for w in
               ["Golden Leaf", "53", "Blue Hill", "7.8"])

def compare(label, how, extra):
    # run one team on the catalogue job and write down time, tokens and cost
    runner, tool, trace = how
    start, began = len(meter.calls), time.time()
    run = run_agent(GOAL_C + extra, [list_tool, tool],
                    {"list_suppliers": list_suppliers, tool["function"]["name"]:
                     runner}, max_steps=8)
    seconds = time.time() - began
    tokens, peak, dollars = usage(start)
    right = right_c(run["answer"])
    print(f"{label}: {1 + len(trace)} agents, {seconds:.0f} seconds, "
          f"{tokens} tokens, ${dollars:.4f}, correct: {right}")
    return {"label": label, "seconds": round(seconds), "tokens": tokens,
            "dollars": round(dollars, 4), "ok": right}

timing = []
for attempt in (1, 2):
    timing.append(compare(f"one after another, run {attempt}",
                          make_team(READERS),
                          " Send one 'catalogue reader' helper for each "
                          "catalogue, one at a time."))
    timing.append(compare(f"all at once, run {attempt}",
                          make_parallel(READERS),
                          " Send all the 'catalogue reader' helpers at once, "
                          "with one call to delegate_many."))
