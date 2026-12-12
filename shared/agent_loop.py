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

def make_tool(name, description, properties, required):
    # build a tool schema in the shape Book 9 taught, so we write it once
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required},
    }}
