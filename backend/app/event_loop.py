"""Keep the async PostgreSQL driver usable on Windows as well as Linux."""
import asyncio
import os

def new_loop():
    if os.name == "nt":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()
