"""Tools and a token meter from Chapter 9, saved so that later chapters can reuse them."""
import agent_loop
from agent_loop import make_tool
from supplier_sheets import SHEETS, SUPPLIERS
from big_catalogues import CATALOGUES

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
