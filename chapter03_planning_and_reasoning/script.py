"""Chapter 3: Planning and Reasoning -- code from the book, run top to bottom."""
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

import json       # to read the plan the model writes, which arrives as JSON
import textwrap   # wraps long text neatly for printing
import re         # finds where one sentence ends and the next begins

# the loop you finished in Chapter 2, saved in a file called agent_loop.py
from agent_loop import client, MODEL, run_agent, make_tool

prices = {"tea": 4, "milk": 3, "cinnamon": 5, "cardamom": 8, "ginger": 2}
recipes = {"masala chai": {"tea": 2, "milk": 3, "cinnamon": 1,
                           "cardamom": 1, "ginger": 1}}   # units per batch
storeroom = {}            # filled in by reset_shop below
wallet = {"coins": 0}     # the coins the shop can spend

def reset_shop(coins=60):
    # put the shelf and the wallet back to where this chapter starts
    storeroom.clear()
    storeroom.update({"tea": 6, "milk": 2, "cinnamon": 2,
                      "cardamom": 1, "ginger": 12})
    wallet["coins"] = coins

def get_recipe(drink):
    # the units of each ingredient that one batch of a drink needs
    return {"drink": drink, "units_per_batch": recipes[drink]}

def check_stock(item):
    # how many units of an ingredient are on the shelf
    return {"item": item, "units": storeroom[item]}

def check_wallet():
    # how many coins the shop can still spend
    return {"coins": wallet["coins"]}

def get_price(item):
    # the price of one unit of an ingredient, in coins
    return {"item": item, "coins_each": prices[item]}

def order_supply(item, amount):
    # an order is paid from the wallet, and fails if the wallet is too small
    cost = prices[item] * amount
    if cost > wallet["coins"]:
        raise ValueError(f"not enough coins: the order costs {cost}, "
                         f"the wallet holds {wallet['coins']}")
    wallet["coins"] -= cost
    storeroom[item] += amount
    return {"item": item, "ordered": amount, "cost": cost,
            "units_now": storeroom[item], "coins_left": wallet["coins"]}

item_prop = {"item": {"type": "string", "description": "The ingredient"}}

tools = [
    make_tool("get_recipe", "Get the units of each ingredient that one "
              "batch of a drink needs.",
              {"drink": {"type": "string", "description": "The drink"}},
              ["drink"]),
    make_tool("check_stock", "Check how many units of an ingredient "
              "are on the shelf.", item_prop, ["item"]),
    make_tool("check_wallet", "Check how many coins the wallet holds.",
              {}, []),
    make_tool("get_price", "Get the price in coins of one unit of "
              "an ingredient.", item_prop, ["item"]),
    make_tool("order_supply", "Order units of an ingredient, paid "
              "from the wallet.",
              {"item": {"type": "string", "description": "The ingredient"},
               "amount": {"type": "integer", "description": "Units to order"}},
              ["item", "amount"]),
]

# the code behind each tool name
available = {"get_recipe": get_recipe, "check_stock": check_stock,
             "check_wallet": check_wallet, "get_price": get_price,
             "order_supply": order_supply}

def describe(result):
    # turn a tool's result into one short phrase for printing
    if "error" in result:
        return "error: " + result["error"]
    if "units_per_batch" in result:
        return "one batch: " + ", ".join(
            f"{v} {k}" for k, v in result["units_per_batch"].items())
    if "coins_each" in result:
        return f"{result['item']} costs {result['coins_each']} coins"
    if "coins_left" in result:
        return (f"ordered {result['ordered']} {result['item']}, "
                f"{result['coins_left']} coins left")
    if "coins" in result:
        return f"wallet holds {result['coins']} coins"
    return f"{result['item']} has {result['units']}"

def show_log(run):
    # one tidy line per tool call, then a summary line
    print(f"{'step':<5}{'tool':<14}{'result'}")
    for row in run["log"]:
        print(f"{row['step']:<5}{row['tool']:<14}"
              f"{describe(row['result'])}")
    print(f"status: {run['status']}   steps: {run['steps']}   "
          f"tokens: {run['tokens']}")

goal = ("Saturday's market stall needs 3 batches of masala chai. Make sure "
        "the storeroom holds enough of every ingredient for 3 batches by "
        "ordering whatever is missing, without spending more coins than "
        "the wallet holds.")

reset_shop(60)   # the wallet holds 60 coins, plenty for this job
run = run_agent(goal, tools, available, max_steps=10)
show_log(run)

def write_plan(goal, notes=(), problem=None):
    # ask the model for a plan, as a list of short tasks, and nothing else
    prompt = (f"Goal: {goal}\n"
              f"Tools available: {', '.join(available)}\n"
              f"Work already done: {' '.join(notes) or 'none yet'}\n")
    if problem:
        # when replanning, tell the model what went wrong
        prompt += f"Problem so far: {problem}\n"
    prompt += ("Write a plan for what still has to be done, as a JSON list "
               "of 3 to 6 short tasks, each at most 15 words, each doing "
               "one thing the tools above can do. Do not put backup "
               "options inside a task. Reply with the JSON list only.")
    response = client.chat.completions.create(
        model=MODEL, messages=[{"role": "user", "content": prompt}])
    text = response.choices[0].message.content.strip()
    # models sometimes wrap JSON in a code fence, so strip that if present
    text = text.removeprefix("```json").removeprefix("```").removesuffix("```")
    return json.loads(text)

plan = write_plan(goal)
for number, task in enumerate(plan, start=1):
    print(textwrap.fill(f"{number}. {task}", width=70,
                        subsequent_indent="   "))

# the same job, but the plan is handed to the loop inside the prompt
reset_shop(60)
numbered = "\n".join(f"{n}. {t}" for n, t in enumerate(plan, start=1))
run = run_agent(goal + "\n\nFollow this plan:\n" + numbered,
                tools, available, max_steps=10)
show_log(run)

def run_task(goal, task, notes):
    # one small loop that does exactly one task of the plan
    prompt = (f"Overall goal: {goal}\n"
              f"Done so far: {' '.join(notes) or 'nothing yet'}\n"
              f"Your task now: {task}\n"
              "Do exactly this task and nothing else, using the tools. "
              "Finish with one line that starts with DONE: and says what "
              "you found or did, or FAILED: and says why the task cannot "
              "be done as written.")
    run = run_agent(goal=prompt, tools=tools, available=available,
                    max_steps=6)
    # look for the closing line that starts with one of the two words
    for line in (run["answer"] or "").splitlines():
        for verdict in ("DONE", "FAILED"):
            if line.strip().startswith(verdict + ":"):
                return verdict, line.strip()[len(verdict) + 1:].strip(), run
    # no closing line, or the loop was cut off: count that as a failure
    return "FAILED", "the task did not finish cleanly", run

def say(label, text, full=False):
    # print a label and text; unless asked for the full text, keep only
    # the first sentence so the log stays easy to read
    if not full:
        text = re.split(r"\.\s+(?=[A-Z])", text)[0].rstrip(".") + "."
    print(textwrap.fill(f"{label} {text}", width=70, subsequent_indent="    "))

def run_plan(goal):
    notes = []                       # what each finished task found or did
    steps = tokens = 0               # running totals across all tasks
    for number, task in enumerate(write_plan(goal), start=1):
        verdict, text, run = run_task(goal, task, notes)
        steps += run["steps"]
        tokens += run["tokens"]
        say(f"Task {number} {verdict}:", text)
        notes.append(f"{task} -> {text}")   # remember it for the next task
    print(f"{steps} steps and {tokens} tokens in all")
    return notes

reset_shop(60)
notes = run_plan(goal)
print("Wallet:", wallet["coins"], " Shelf:", storeroom)

def run_plan(goal, max_replans=2):
    notes, replans = [], 0
    tasks = write_plan(goal)         # the tasks still waiting to be done
    while tasks:
        task = tasks.pop(0)          # take the next task off the list
        verdict, text, run = run_task(goal, task, notes)
        say(f"{verdict}:", text)
        if verdict == "DONE":
            notes.append(f"{task} -> {text}")
            continue
        # the task failed, so decide whether to try a new plan
        replans += 1
        if replans > max_replans:
            print("Too many failed plans, stopping.")
            break
        problem = f"The task '{task}' failed because: {text}"
        tasks = write_plan(goal, notes, problem)   # a fresh plan
        print(f"New plan after failure {replans}:")
        for number, new_task in enumerate(tasks, start=1):
            say(f"  {number}.", new_task)
    return notes

reset_shop(30)    # now the wallet is too small for the whole order
notes = run_plan(goal)
print("Wallet:", wallet["coins"], " Shelf:", storeroom)

# a new rule for the planner: it may choose to ask a person instead
ASK_RULE = ("If the goal cannot be reached without a decision only a person "
            "can make, such as spending more than the wallet holds or "
            "settling for less than was asked, do not write a plan. Reply "
            "with ASK: followed by one clear question for the person.")

def write_plan(goal, notes=(), problem=None):
    # ask the model for a plan, or for a question if a person must decide
    prompt = (f"Goal: {goal}\n"
              f"Tools available: {', '.join(available)}\n"
              f"Work already done: {' '.join(notes) or 'none yet'}\n")
    if problem:
        prompt += f"Problem so far: {problem}\n"
    prompt += ("Write a plan for what still has to be done, as a JSON list "
               "of 3 to 6 short tasks, each at most 15 words, each doing "
               "one thing the tools above can do. Do not put backup "
               "options inside a task. Reply with the JSON list only.\n"
               + ASK_RULE)
    response = client.chat.completions.create(
        model=MODEL, messages=[{"role": "user", "content": prompt}])
    text = response.choices[0].message.content.strip()
    if text.startswith("ASK:"):
        return text[4:].strip()      # a question, as plain text
    text = text.removeprefix("```json").removeprefix("```").removesuffix("```")
    return json.loads(text)          # otherwise a list of tasks

def run_plan(goal, max_replans=2):
    notes, replans = [], 0
    plan = write_plan(goal)
    while True:
        if isinstance(plan, str):
            # the planner returned a question, so a person must decide
            say("Asking a person:", plan, full=True)
            return {"status": "needs a person", "notes": notes}
        if not plan:
            return {"status": "finished", "notes": notes}
        task = plan.pop(0)           # take the next task off the list
        verdict, text, run = run_task(goal, task, notes)
        say(f"{verdict}:", text)
        if verdict == "DONE":
            notes.append(f"{task} -> {text}")
            continue
        # the task failed: replan, but only a limited number of times
        replans += 1
        if replans > max_replans:
            say("Giving up after too many failed plans. Last problem:", text)
            return {"status": "needs a person", "notes": notes}
        plan = write_plan(goal, notes, f"The task '{task}' failed: {text}")

reset_shop(30)    # the same wallet that was too small before
result = run_plan(goal)
print("Status:", result["status"])
print("Wallet:", wallet["coins"], " Shelf:", storeroom)

# Maya reads the question and tops up the wallet with the missing 12 coins
wallet["coins"] += 12

# her answer changed the situation, so we simply run the plan again
result = run_plan(goal)
print("Status:", result["status"])
print("Wallet:", wallet["coins"], " Shelf:", storeroom)
