import asyncio
import threading
from mcp import Client as MCPClient, StdioServerParameters

class MCPConnection:
    """Keeps one MCP server connected and turns its tools into tools
    for our loop. The server runs on a private background event loop."""

    def __init__(self, params, only=None):
        self.loop = asyncio.new_event_loop()      # a private event loop
        self.ready = threading.Event()            # set once we are connected
        self.problem = None                       # filled in if connecting fails
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        asyncio.run_coroutine_threadsafe(self._serve(params), self.loop)
        self.ready.wait()                         # wait until connected
        if self.problem:
            raise self.problem
        # keep only the tools we choose (or all of them), as Claude tool schemas
        wanted = [t for t in self.listing.tools if only is None or t.name in only]
        self.tools = [{"type": "function", "function": {
            "name": t.name, "description": t.description,
            "parameters": t.input_schema}} for t in wanted]
        # and one plain Python function per tool, for run_agent to call
        self.available = {t.name: self._caller(t.name) for t in wanted}

    async def _serve(self, params):
        self.stop = asyncio.Event()               # set when we want to leave
        try:
            async with MCPClient(params) as session:
                self.session = session
                self.listing = await session.list_tools()
                self.ready.set()
                await self.stop.wait()            # stay connected until told
        except Exception as problem:
            self.problem = problem
            self.ready.set()

    def _caller(self, name):
        def call(**arguments):
            # run the async tool call on the background loop and wait for it
            future = asyncio.run_coroutine_threadsafe(
                self.session.call_tool(name, arguments), self.loop)
            reply = future.result()
            text = " ".join(b.text for b in reply.content if b.type == "text")
            if reply.is_error:
                raise RuntimeError(text)          # the loop turns this into text
            return {"text": text}
        return call

    def close(self):
        self.loop.call_soon_threadsafe(self.stop.set)   # leave the server
