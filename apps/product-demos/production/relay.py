"""Fixed-target session-only TCP forwarding, not an application command API."""

import asyncio
import os
import re
import sys

target = sys.argv[1]
if not re.fullmatch(r"showcase-[0-9a-f]{16}-backend", target):
    raise ValueError("Invalid owned backend target")
os.environ.clear()


async def pump(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()


async def accept(reader, writer):
    try:
        other_reader, other_writer = await asyncio.open_connection(target, 8888)
        await asyncio.gather(pump(reader, other_writer), pump(other_reader, writer))
    except (OSError, ConnectionError):
        writer.close()


async def main():
    server = await asyncio.start_server(accept, "0.0.0.0", 8888)
    async with server:
        await server.serve_forever()


asyncio.run(main())
