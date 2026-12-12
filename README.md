# Building AI Agents: Code Companion

This repository holds the code for every chapter of *Building AI Agents: Planning, MCP and Multi Agent Systems*, the tenth book in the [ML Manuals](https://github.com/MLManuals) series. The book builds an agent from a loop of thirty lines, gives it planning, tools through the Model Context Protocol, memory for long jobs and teams of agents, and ends with a customer support agent that a person supervises.

Each chapter has its own folder with a notebook for Google Colab and, where it works, an equivalent plain Python script.

## Chapters

| # | Chapter | Open in Colab |
|---|---|---|
| 1 | [What Makes an Agent](chapter01_what_makes_an_agent/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter01_what_makes_an_agent/notebook.ipynb) |
| 2 | [Building the Agent Loop from Scratch](chapter02_building_the_agent_loop_from_scratch/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter02_building_the_agent_loop_from_scratch/notebook.ipynb) |
| 3 | [Planning and Reasoning](chapter03_planning_and_reasoning/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter03_planning_and_reasoning/notebook.ipynb) |
| 4 | [MCP: One Standard for Tools](chapter04_mcp_one_standard_for_tools/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter04_mcp_one_standard_for_tools/notebook.ipynb) |
| 5 | [Building Your Own MCP Server](chapter05_building_your_own_mcp_server/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter05_building_your_own_mcp_server/notebook.ipynb) |
| 6 | [Agents That Act on Computers](chapter06_agents_that_act_on_computers/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter06_agents_that_act_on_computers/notebook.ipynb) |
| 7 | [Context Engineering](chapter07_context_engineering/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter07_context_engineering/notebook.ipynb) |
| 8 | [Long Running Agents](chapter08_long_running_agents/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter08_long_running_agents/notebook.ipynb) |
| 9 | [When One Agent Isn't Enough](chapter09_when_one_agent_isnt_enough/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter09_when_one_agent_isnt_enough/notebook.ipynb) |
| 10 | [Multi Agent Patterns](chapter10_multi_agent_patterns/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter10_multi_agent_patterns/notebook.ipynb) |
| 11 | [Agent Frameworks](chapter11_agent_frameworks/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter11_agent_frameworks/notebook.ipynb) |
| 12 | [Why Agents Fail and How to Debug Them](chapter12_why_agents_fail_and_how_to_debug_them/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter12_why_agents_fail_and_how_to_debug_them/notebook.ipynb) |
| 13 | [Project: A Customer Support Agent](chapter13_project_a_customer_support_agent/) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter13_project_a_customer_support_agent/notebook.ipynb) |

## What is in each folder

- `notebook.ipynb` -- the chapter's code with the book's section headings. Open the Colab badge and run the cells from the top.
- `script.py` -- the same code as a plain Python script, for the chapters whose code can run outside a notebook.
- `README.md` -- what the chapter needs.

Two more folders are shared by all chapters. `shared` holds the helper files that the chapters build on, such as `agent_loop.py` from Chapter 2, `mcp_bridge.py` from Chapter 4 and `handoff_kit.py` from Chapter 10. The first cell of every notebook fetches it. `servers` holds finished copies of the MCP servers that Chapters 5 and 13 write.

## Your key

Every example calls Claude through Anthropic's OpenAI compatible address, `https://api.anthropic.com/v1/`, with the small model `claude-haiku-5-5`, so a whole chapter costs a few cents. Create a key at [platform.claude.com/settings/keys](https://platform.claude.com/settings/keys). In Colab, save it under Secrets with the name `ANTHROPIC_API_KEY`. Outside Colab, set the environment variable of the same name.

**Never put a key in a notebook, a script or a commit.**

## Running locally

```
git clone https://github.com/MLManuals/Building-AI-Agents.git
cd Building-AI-Agents
pip install -r requirements.txt
export ANTHROPIC_API_KEY=your-key-here
python chapter02_building_the_agent_loop_from_scratch/script.py
```

## Good to know

- Language models answer a little differently every time, so treat the outputs printed in the book as what you should land close to, not as exact text.
- The code in these folders is the code printed in the book. The explanations are in the book.
- Chapters 4, 5, 6 and 13 start small programs called MCP servers, and Chapter 11 installs three agent frameworks whose names and details change quickly, so check their documentation if a name has moved.
