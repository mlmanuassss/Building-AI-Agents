"""The handoff loop from Chapter 10, saved so that later chapters can reuse it."""
import json
import agent_loop
from agent_loop import MODEL, make_tool, run_tool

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
