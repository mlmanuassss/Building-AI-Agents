"""Chapter 8: Long Running Agents -- code from the book, run top to bottom."""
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

import json        # the saved state and the order ledger are JSON files
import os          # to check whether a file exists, and to delete one
import textwrap    # to wrap long lines when we print them
import threading   # to run a job in the background
import time        # to wait, and to read the clock
from agent_loop import client, MODEL, make_tool, run_tool   # Chapter 2 pieces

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

def fresh_start():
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

def to_dict(message):
    # turn the client's reply object into a plain dictionary that JSON can hold
    d = {"role": "assistant", "content": message.content}
    if message.tool_calls:
        d["tool_calls"] = [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name,
                                         "arguments": c.function.arguments}}
                           for c in message.tool_calls]
    return d

def save_state(path, state):
    # write to a temporary file first, then swap it in, so a crash while
    # saving can never leave a half written file behind
    json.dump(state, open(path + ".tmp", "w"))
    os.replace(path + ".tmp", path)

def load_state(path):
    # the saved state, or None if this job has never run
    return json.load(open(path)) if os.path.exists(path) else None

class SimulatedCrash(Exception):
    pass    # stands in for a notebook that disconnects or a power cut

def run_durable(goal, tools, available, path=None, max_steps=14, crash=None,
                after_step=None, timeout=30, note=None):
    state = load_state(path) if path else None
    if state is None:       # a brand new job
        state = {"messages": [{"role": "user", "content": goal}],
                 "steps": 0, "prompt": 0, "completion": 0}
    elif note:              # resuming, with a new message from a person
        state["messages"].append({"role": "user", "content": note})
    messages = state["messages"]
    last = messages[-1]
    if last["role"] == "assistant" and not last.get("tool_calls"):
        return summary("already finished", last["content"], state)
    ran = {}                # how often each tool has run in this session
    status, answer = "step budget reached", None
    while state["steps"] < max_steps:
        try:   # a failed model call must not lose the work done so far
            response = client.with_options(
                timeout=timeout, max_retries=0).chat.completions.create(
                    model=MODEL, messages=messages, tools=tools,
                    parallel_tool_calls=False)
        except Exception as problem:
            status = f"model call failed: {type(problem).__name__}"
            break
        state["steps"] += 1
        state["prompt"] += response.usage.prompt_tokens
        state["completion"] += response.usage.completion_tokens
        reply = response.choices[0].message
        messages.append(to_dict(reply))
        if not reply.tool_calls:        # no tool wanted, so this is the answer
            status, answer = "finished", reply.content
            if path: save_state(path, state)
            break
        for call in reply.tool_calls:
            result = run_tool(call, available)     # act, as in Chapter 2
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
            name = call.function.name
            ran[name] = ran.get(name, 0) + 1
            hit = (crash and crash["tool"] == name
                   and ran[name] == crash["nth"])    # the planned crash?
            if hit and crash["before_save"]:
                where = f"in step {state['steps']}, after {name} ran"
                raise SimulatedCrash(where)
        if path: save_state(path, state)           # the checkpoint
        if hit and not crash["before_save"]:
            raise SimulatedCrash(f"at the end of step {state['steps']}")
        reason = after_step(state) if after_step else None   # a hook, used soon
        if reason:                                  # it asked us to stop
            status = reason
            break
    return summary(status, answer, state)

def summary(status, answer, state):
    return {"status": status, "answer": answer, "steps": state["steps"],
            "tokens": state["prompt"] + state["completion"],
            "prompt": state["prompt"], "completion": state["completion"]}

GOAL = ("Do the weekly restock. Check the stock of cardamom, ginger, tea "
        "leaves, cinnamon, milk powder and sugar. For every item that is "
        "below its minimum, order enough kilograms to bring it up to double "
        "its minimum. When you are done, say what you ordered in two "
        "sentences.")

def tell(run, label="status:"):
    # one line that says how a run ended and what it cost
    print(label, run["status"], "  steps:", run["steps"],
          "  tokens:", run["tokens"])

CRASH_AFTER_2ND_ORDER = {"tool": "place_order", "nth": 2, "before_save": False}
scenarios = []     # (what we tried, how many orders ended up in the ledger)

fresh_start()
try:   # the notebook dies at the end of the step that placed the second order
    run_durable(GOAL, tools, available, path=None, crash=CRASH_AFTER_2ND_ORDER)
except SimulatedCrash as crash_note:
    print("CRASH:", crash_note)
show_orders()

# nothing was saved, so all we can do is start the whole job again
run = run_durable(GOAL, tools, available, path=None)
tell(run)
show_orders()
scenarios.append(("start again, nothing saved", len(read_ledger())))

fresh_start()
try:   # the same crash, but this time the agent saves a checkpoint every step
    run_durable(GOAL, tools, available, path="restock_state.json",
                crash=CRASH_AFTER_2ND_ORDER)
except SimulatedCrash as crash_note:
    print("CRASH:", crash_note)
print("steps saved in the checkpoint:",
      load_state("restock_state.json")["steps"])
show_orders()

# the same call again: it finds the checkpoint and carries on from it
run = run_durable(GOAL, tools, available, path="restock_state.json")
tell(run)
print(textwrap.fill(run["answer"], width=64))
show_orders()
scenarios.append(("checkpoint, crash between steps", len(read_ledger())))

CRASH_BEFORE_SAVE = {"tool": "place_order", "nth": 2, "before_save": True}

fresh_start()
try:   # the worst moment: the order was placed, but the step was never saved
    run_durable(GOAL, tools, available, path="restock_state.json",
                crash=CRASH_BEFORE_SAVE)
except SimulatedCrash as crash_note:
    print("CRASH:", crash_note)
print("steps saved in the checkpoint:",
      load_state("restock_state.json")["steps"])
show_orders()
run = run_durable(GOAL, tools, available, path="restock_state.json")
print("after resuming:", run["status"])
show_orders()
scenarios.append(("checkpoint, crash before saving", len(read_ledger())))

def safe_place_order(item, kilos):
    # refuse to order an item twice, so a repeated request does no harm
    for o in read_ledger():
        if o["item"] == item:
            return {"already_ordered": True, "order_id": o["id"],
                    "item": item, "kilos": o["kilos"]}
    return place_order(item, kilos)

safe_available = {**available, "place_order": safe_place_order}

fresh_start()
try:   # the same worst moment, with the safer tool
    run_durable(GOAL, tools, safe_available, path="restock_state.json",
                crash=CRASH_BEFORE_SAVE)
except SimulatedCrash as crash_note:
    print("CRASH:", crash_note)
run = run_durable(GOAL, tools, safe_available, path="restock_state.json")
print("after resuming:", run["status"])
show_orders()
scenarios.append(("checkpoint plus a safe tool", len(read_ledger())))

print(f"{'what we tried':<36}{'orders':<8}right")
for label, count in scenarios:
    print(f"{label:<36}{count:<8}{count == 3}")

def last_tool(state):
    # the name of the tool called most recently, read from the saved messages
    for m in reversed(state["messages"]):
        if m.get("tool_calls"):
            return m["tool_calls"][-1]["function"]["name"]
    return "none yet"

class Job:
    def __init__(self, goal, tools, available, path, limits=None):
        self.args = (goal, tools, available)      # what the job will run
        self.path, self.limits = path, limits
        self.stop_flag = threading.Event()        # set it to stop the job
        self.now = "not started"                  # a line anyone can read
        self.result = None                        # filled in when the job ends

    def _after_step(self, state):
        # runs in the background after every step: report, then check limits
        self.now = (f"step {state['steps']}, last tool {last_tool(state)}, "
                    f"{state['prompt'] + state['completion']} tokens")
        if self.stop_flag.is_set():
            return "stopped by a person"
        return self.limits(state) if self.limits else None

    def _work(self):
        self.result = run_durable(*self.args, path=self.path,
                                  after_step=self._after_step)

    def start(self):
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()                       # runs on its own thread
        return self

    def running(self):
        return self.thread.is_alive()

    def stop(self):
        self.stop_flag.set()                      # takes effect after this step

fresh_start()
job = Job(GOAL, tools, safe_available, "restock_state.json").start()
began = time.time()
print("the job has started, and the notebook is free")
while job.running():          # look at the job every two seconds
    print(f"{time.time() - began:4.1f}s  {job.now}")
    time.sleep(2)
print(f"{time.time() - began:4.1f}s  done: {job.result['status']}")
show_orders()

REQUESTS = "requests.json"    # orders that are waiting for a person to decide
LIMIT = 100                   # the most an order may cost without a person

def read_requests():
    return json.load(open(REQUESTS)) if os.path.exists(REQUESTS) else []

def gated_place_order(item, kilos):
    cost = round(kilos * PRICE[item], 1)
    if cost <= LIMIT:
        return safe_place_order(item, kilos)       # small orders go straight in
    queue = read_requests()
    if not any(r["item"] == item for r in queue):  # ask once, not every time
        queue.append({"item": item, "kilos": kilos, "cost": cost,
                      "status": "waiting"})
        json.dump(queue, open(REQUESTS, "w"))
    return {"status": "needs approval", "item": item,
            "message": f"This order costs {cost} coins, which is over the "
                       f"limit of {LIMIT}. It has been sent to Maya and will "
                       "be placed only if she approves. Do not order it again."}

def show_requests():
    for r in read_requests():
        print(f"{r['item']}: {r['kilos']} kg, {r['cost']} coins, {r['status']}")

def approve(item):
    # Maya's side: the order is placed by our code, not by the model
    queue = read_requests()
    for r in queue:
        if r["item"] == item:
            r["status"] = "approved"
            safe_place_order(r["item"], r["kilos"])
    json.dump(queue, open(REQUESTS, "w"))

def decline(item, reason):
    queue = read_requests()
    for r in queue:
        if r["item"] == item:
            r["status"] = "declined: " + reason
    json.dump(queue, open(REQUESTS, "w"))

gated_available = {**available, "place_order": gated_place_order}

fresh_start()
run = run_durable(GOAL, tools, gated_available, path="restock_state.json")
print(textwrap.fill(run["answer"], width=64))
print()
print("orders placed so far:")
show_orders()
print()
print("waiting for Maya:")
show_requests()

# hours later, Maya reads the queue and decides
approve("cardamom")
decline("milk powder", "a delivery is already on its way")
show_requests()

# the agent hears the decisions and wraps up, from the same checkpoint
news = "Maya has decided on your requests:\n" + "\n".join(
    f"- {r['item']}: {r['status']}" for r in read_requests())
run = run_durable(GOAL, tools, gated_available, path="restock_state.json",
                  note=news)
print()
print(textwrap.fill(run["answer"], width=64))
print()
show_orders()

# dollars per million tokens, for prompts of up to 100,000 tokens
PRICE_IN, PRICE_OUT = 0.10, 0.50

def dollars(state):
    # what the job has cost so far, counting prompt and answer tokens
    return (state["prompt"] * PRICE_IN + state["completion"] * PRICE_OUT) / 1e6

def make_limits(max_tokens=None, max_dollars=None, seconds=None):
    began = time.time()                 # the clock starts when the job does
    def check(state):
        used = state["prompt"] + state["completion"]
        if max_tokens and used >= max_tokens:
            return f"token limit reached ({used:,} of {max_tokens:,})"
        if max_dollars and dollars(state) >= max_dollars:
            return f"cost limit reached (${dollars(state):.4f})"
        if seconds and time.time() - began >= seconds:
            return f"time limit reached ({seconds} seconds)"
        return None                     # no limit hit, so carry on
    return check

fresh_start()
run = run_durable(GOAL, tools, safe_available, path="restock_state.json",
                  after_step=make_limits(max_tokens=4000))
print("status:", run["status"])
cost = dollars(load_state("restock_state.json"))
print(f"steps: {run['steps']}   cost so far: ${cost:.4f}")
show_orders()

# the limit was too tight, so raise it and carry on from the checkpoint
run = run_durable(GOAL, tools, safe_available, path="restock_state.json",
                  after_step=make_limits(max_tokens=20000))
state = load_state("restock_state.json")
tell(run)
print(f"final cost: ${dollars(state):.4f}")
show_orders()

fresh_start()
# three good steps, saved to the checkpoint
run = run_durable(GOAL, tools, safe_available, path="restock_state.json",
                  max_steps=3)
print("first session:", run["status"], "  steps:", run["steps"])
# now the model call fails, because it may take only a thousandth of a second
run = run_durable(GOAL, tools, safe_available, path="restock_state.json",
                  timeout=0.001)
print("second session:", run["status"], "  steps:", run["steps"])
# with a sensible timeout the job carries on and finishes
run = run_durable(GOAL, tools, safe_available, path="restock_state.json")
print("third session:", run["status"], "  steps:", run["steps"])
show_orders()

fresh_start()
job = Job(GOAL, tools, safe_available, "restock_state.json").start()
time.sleep(3)                       # let it work for a few seconds
print("before the stop:", job.now)
job.stop()                          # the kill switch
job.thread.join()                   # wait for it to notice and stop
print("after the stop: ", job.result["status"])
print("steps saved:", load_state("restock_state.json")["steps"])
show_orders()

run = run_durable(GOAL, tools, safe_available, path="restock_state.json")
tell(run, "resumed:")
show_orders()
