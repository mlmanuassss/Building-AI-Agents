# Chapter 11: Agent Frameworks

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Building-AI-Agents/blob/main/chapter11_agent_frameworks/notebook.ipynb)

Code for Chapter 11 of *Building AI Agents*, Book 10 of the [ML Manuals](https://github.com/MLManuals) series.

- `notebook.ipynb` -- the chapter's code as a notebook with the book's section headings, ready for Colab.
- There is no `script.py` for this chapter, because its code uses top level `await`, which works in Colab and Jupyter but not in a plain script.

The Claude Agent SDK starts its own helper program, so run this notebook where that is allowed (Colab works).

The helper files the chapter imports live in the `shared` folder, and the notebook fetches them for you.

Model answers vary from run to run, so your output will make the same points as the book without matching it word for word.
