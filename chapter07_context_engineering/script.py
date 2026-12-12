"""Chapter 7: Context Engineering -- code from the book, run top to bottom."""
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

import json        # tool results and saved notes travel as JSON text
import textwrap    # to wrap long lines when we print them
from agent_loop import client, MODEL, make_tool, run_tool   # Chapter 2 pieces

# the eight suppliers: name, town, year founded, minimum order, delivery days
SUPPLIERS = [
    ("Green Valley Spice Co", "Munnar", 1987, 20, 3),
    ("Harbour Tea Traders", "Mombasa", 1994, 50, 5),
    ("Sunrise Agro", "Kandy", 2003, 25, 4),
    ("Blue Hill Growers", "Darjeeling", 1979, 30, 2),
    ("Maple Lane Supply", "Vancouver", 2011, 40, 6),
    ("Golden Leaf Merchants", "Guwahati", 1991, 15, 3),
    ("Riverbend Farms", "Chiang Mai", 2006, 35, 4),
    ("Coastal Spice House", "Zanzibar", 1998, 10, 7),
]
# price per kilogram in coins, then whether it is in stock (cardamom, ginger)
PRICES = [(58, 9.0, True, True), (61, 8.5, True, True), (49, 9.5, False, True),
          (55, 7.8, True, True), (57, 8.2, True, True), (53, 8.9, True, True),
          (60, 7.1, True, False), (54, 8.0, True, True)]

def build_sheet(i):
    name, town, year, minimum, days = SUPPLIERS[i]
    card, ginger, card_ok, ginger_ok = PRICES[i]
    stock = lambda ok: "in stock" if ok else "OUT OF STOCK"   # table wording
    return f"""SUPPLIER SHEET: {name}
Based in {town} and trading since {year}. We are a family run business and we
pack every order by hand. Please read the whole sheet before you order, because
our terms change from season to season and we cannot honour old quotes.

PRICES PER KILOGRAM (coins)
  cardamom      {card:>5}   {stock(card_ok)}
  ginger        {ginger:>5}   {stock(ginger_ok)}
  tea leaves    {12 + i:>5}   in stock
  cinnamon      {20 + i:>5}   in stock
  milk powder   {7 + i * 0.5:>5}   in stock

DELIVERY
The minimum order is {minimum} kilograms. Orders placed before noon leave the
same day and arrive in about {days} days. Orders over 200 coins ship free, and
smaller orders pay a flat 6 coin handling fee. We cannot deliver on public
holidays, and during the harvest weeks the delivery time may grow by two days.

PAYMENT AND RETURNS
Payment is due within 14 days of delivery. Any bag that arrives damaged will be
replaced at no charge if you send us a photo within 48 hours. Spices that were
opened cannot be returned. Large buyers who order every month can ask our
office for a standing price, which is reviewed every quarter.

PACKING AND CERTIFICATES
Spices are packed in sealed bags of 1, 5 or 25 kilograms, and every bag carries
a batch number so that we can trace it back to the field it grew in. Our
{town} warehouse is inspected twice a year, and our organic certificate is
renewed each spring. Tea leaves are packed in foil lined sacks to keep them dry.

SEASON CALENDAR
Cardamom is harvested from October to January, ginger from December to March,
and tea leaves are picked all year with two busy flushes in spring and autumn.
Prices on this sheet are fixed until the end of the month. After that they may
move by a few coins, up or down, depending on the harvest and on the weather.

A NOTE FROM THE OFFICE
This season our {town} warehouse was repainted and our packing line was moved
closer to the loading door, so orders now leave about an hour earlier than
last year. Our founder still signs the first order of every new customer, and
we are always glad to hear which blends you make with our spices."""

SHEETS = [build_sheet(i) for i in range(len(SUPPLIERS))]   # all eight
print(SHEETS[3])                                            # look at one sheet
print()
print("characters per sheet:", len(SHEETS[3]), " sheets:", len(SHEETS))

reader = {"next": 0}    # which sheet the agent will receive next

def next_sheet():
    # hand over the next supplier sheet, or say that none are left
    i = reader["next"]
    if i >= len(SHEETS):
        return {"error": "There are no more sheets."}
    reader["next"] += 1
    return {"sheet": SHEETS[i], "sheets_left": len(SHEETS) - reader["next"]}

sheet_tools = [make_tool("next_sheet", "Get the next supplier sheet, one at a "
                         "time, in order. It says how many sheets are left.",
                         {}, [])]
sheet_available = {"next_sheet": next_sheet}

def run_managed(goal, tools, available, prepare=None, max_steps=14,
                parallel=False):
    messages = [{"role": "user", "content": goal}]   # the full record
    per_step = []        # how many prompt tokens the model read at each step
    total = 0            # every token spent, prompt and answer together
    status, answer = "step budget reached", None
    for step in range(1, max_steps + 1):
        # a context rule may reshape what the model sees; the record stays whole
        shown = prepare(messages) if prepare else messages
        response = client.chat.completions.create(
            model=MODEL, messages=shown, tools=tools,
            parallel_tool_calls=parallel)   # False means one call per step
        per_step.append(response.usage.prompt_tokens)   # what it read this step
        total += response.usage.total_tokens
        reply = response.choices[0].message
        messages.append(reply)                  # the record keeps the reply
        if not reply.tool_calls:
            status, answer = "finished", reply.content
            break
        for call in reply.tool_calls:
            result = run_tool(call, available)  # act, as in Chapter 2
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
    return {"status": status, "answer": answer, "steps": step,
            "per_step": per_step, "tokens": total, "messages": messages}

GOAL = ("Read the supplier sheets one at a time with next_sheet until there "
        "are none left. Then tell me which supplier has the lowest price per "
        "kilogram for cardamom and which has the lowest for ginger, giving "
        "both prices. Skip any item that is marked OUT OF STOCK. Answer in "
        "two sentences.")

results = []    # one row for each approach, so we can compare them at the end

def right(answer):
    # the true answers: Golden Leaf at 53 coins and Blue Hill at 7.8 coins
    text = answer or ""
    return all(w in text for w in ["Golden Leaf", "53", "Blue Hill", "7.8"])

def report(label, run, extra=0, tail=""):
    # print what the model read at each step, then the answer and the verdict
    print("prompt tokens at each step:", run["per_step"])
    print(textwrap.fill(run["answer"] or "(no answer)", width=64))
    ok = right(run["answer"])
    print(f"steps: {run['steps']}   total tokens: {run['tokens'] + extra}   "
          f"correct: {ok}")
    results.append({"label": label, "steps": run["steps"],
                    "per_step": run["per_step"],
                    "tokens": run["tokens"] + extra, "ok": ok})

reader["next"] = 0      # start from the first sheet
run = run_managed(GOAL, sheet_tools, sheet_available)
report("Keep everything", run)

def drop_old_results(messages, keep=2):
    # find every tool result in the record
    spots = [i for i, m in enumerate(messages)
             if isinstance(m, dict) and m["role"] == "tool"]
    old = set(spots[:-keep])        # everything except the latest few results
    view = []                       # the shorter copy the model will read
    for i, m in enumerate(messages):
        if i in old:
            # swap the long result for a one line stand in
            m = {**m, "content": '"[old result removed to save space]"'}
        view.append(m)
    return view

reader["next"] = 0      # start from the first sheet again
run = run_managed(GOAL, sheet_tools, sheet_available, prepare=drop_old_results)
report("Drop old results", run)

def role(m):
    # messages are plain dictionaries or objects from the client, so ask both
    return m["role"] if isinstance(m, dict) else m.role

def as_text(m):
    # turn one message into plain text that a summary can be written from
    if isinstance(m, dict):
        return f"{m['role']}: {m['content']}"
    calls = [c.function.name for c in (m.tool_calls or [])]
    return f"assistant: {m.content or ''} called {calls}"

def make_summariser(keep_steps=2, trigger=1500):
    memory = {"text": "", "upto": 1}   # the summary so far, and what it covers
    def prepare(messages):
        starts = [i for i, m in enumerate(messages) if role(m) == "assistant"]
        cut = starts[-keep_steps] if len(starts) >= keep_steps else 1
        fresh = "\n".join(as_text(m) for m in messages[memory["upto"]:cut])
        if cut > memory["upto"] and len(fresh) / 4 > trigger:
            # enough old material has piled up, so fold it into the summary
            ask = ("Update this summary of an agent's work. For each supplier "
                   "keep only the cardamom and ginger price and stock "
                   "status, and drop everything else.\n\nSummary so far:\n"
                   + (memory["text"] or "(none yet)")
                   + "\n\nNew material:\n" + fresh)
            reply = client.chat.completions.create(
                model=MODEL, messages=[{"role": "user", "content": ask}])
            memory["text"] = reply.choices[0].message.content
            memory["upto"] = cut               # these messages are now covered
            prepare.spent += reply.usage.total_tokens
        head = messages[0]["content"]          # the goal, always kept
        if memory["text"]:
            head += "\n\nSummary of your work so far:\n" + memory["text"]
        return [{"role": "user", "content": head}] + messages[memory["upto"]:]
    prepare.spent, prepare.memory = 0, memory  # so we can read the cost later
    return prepare

summariser = make_summariser()
reader["next"] = 0
run = run_managed(GOAL, sheet_tools, sheet_available, prepare=summariser)
report("Summarise", run, extra=summariser.spent)
print()
print("the summary the model read at the end:")
print(summariser.memory["text"])

notebook = []      # the scratchpad: short notes the agent chose to keep

def save_note(note):
    notebook.append(note)                   # add one note to the scratchpad
    return {"saved": True, "notes_so_far": len(notebook)}

note_tools = sheet_tools + [make_tool(
    "save_note", "Save one short note for yourself. Old sheets are removed "
    "from your view as you read new ones, so write down every supplier's "
    "cardamom and ginger price and stock status before you move on.",
    {"note": {"type": "string", "description": "The note to keep"}}, ["note"])]
note_available = {**sheet_available, "save_note": save_note}

def prepare_with_notes(messages):
    view = drop_old_results(messages)       # long results shrink, as before
    if notebook:
        # pin the notes to the top of what the model reads, at every step
        pinned = "\n".join("- " + n for n in notebook)
        goal = view[0]["content"] + "\n\nYour saved notes:\n" + pinned
        view = [{"role": "user", "content": goal}] + view[1:]
    return view

notebook.clear()
reader["next"] = 0
run = run_managed(GOAL, note_tools, note_available,
                  prepare=prepare_with_notes, max_steps=20,
                  parallel=True)
report("Drop plus notes", run)
print()
print("the notebook at the end:")
for n in notebook:
    print(textwrap.fill("- " + n, width=76, subsequent_indent="  "))

def list_suppliers():
    # just the names, which costs almost nothing to read
    return {"suppliers": [s[0] for s in SUPPLIERS]}

def check_price(supplier, item):
    # find one supplier's line for one item, and return only that line
    for line in SHEETS[[s[0] for s in SUPPLIERS].index(supplier)].splitlines():
        if line.strip().startswith(item):
            return {"supplier": supplier, "line": " ".join(line.split())}
    return {"error": f"{supplier} has no line for {item}."}

price_tools = [
    make_tool("list_suppliers", "List the names of all suppliers.", {}, []),
    make_tool("check_price", "Get one supplier's price per kilogram and stock "
              "status for one item, such as cardamom or ginger.",
              {"supplier": {"type": "string", "description": "Supplier name"},
               "item": {"type": "string", "description": "Item name"}},
              ["supplier", "item"]),
]
price_available = {"list_suppliers": list_suppliers, "check_price": check_price}

ASK = ("Use list_suppliers, then check_price, to find which supplier has the "
       "lowest price per kilogram for cardamom and which has the lowest for "
       "ginger, giving both prices. Skip any item marked OUT OF STOCK. "
       "Answer in two sentences.")
run = run_managed(ASK, price_tools, price_available, max_steps=20,
                  parallel=True)
report("Smaller tool results", run)

spent_reading = {"tokens": 0}    # what the helper calls cost us

def next_sheet_condensed():
    # read the next sheet, but let a cheap call keep only what matters
    full = next_sheet()
    if "error" in full:
        return full
    ask = ("From this supplier sheet, write one line with the supplier name "
           "and the price and stock status of cardamom and ginger. Nothing "
           "else.\n\n" + full["sheet"])
    reply = client.chat.completions.create(
        model=MODEL, messages=[{"role": "user", "content": ask}])
    spent_reading["tokens"] += reply.usage.total_tokens   # count the helper
    return {"summary": reply.choices[0].message.content,
            "sheets_left": full["sheets_left"]}

condensed_tools = [make_tool("next_sheet", "Get the next supplier sheet, one "
                             "at a time, as a short line. It says how many "
                             "sheets are left.", {}, [])]
condensed_available = {"next_sheet": next_sheet_condensed}

reader["next"] = 0
run = run_managed(GOAL, condensed_tools, condensed_available, max_steps=14)
report("Condense at the door", run, extra=spent_reading["tokens"])

print(f"{'approach':<24}{'steps':<7}{'peak prompt':<13}"
      f"{'total tokens':<14}right")
for r in results:
    print(f"{r['label']:<24}{r['steps']:<7}{max(r['per_step']):<13}"
          f"{r['tokens']:<14}{r['ok']}")
