import json
from contextlib import asynccontextmanager

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

CUSTOMER_HEADER = "X-Orvessa-Customer"


class ToolServer:
    def __init__(self, url, token):
        self.url = url
        self.token = token

    @asynccontextmanager
    async def connect(self, customer_id):
        headers = {"Authorization": f"Bearer {self.token}", CUSTOMER_HEADER: customer_id}
        async with httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(30, read=60)) as http:
            async with Client(streamable_http_client(self.url, http_client=http, terminate_on_close=False)) as client:
                yield Session(client)


class Session:
    def __init__(self, client):
        self.client = client

    async def tools(self):
        listed = await self.client.list_tools()
        return [{"name": tool.name, "description": tool.description or "", "input_schema": tool.input_schema} for tool in listed.tools]

    async def call(self, name, arguments):
        result = await self.client.call_tool(name, arguments)
        if result.structured_content is not None:
            text = json.dumps(result.structured_content, default=str)
        else:
            text = "\n".join(getattr(block, "text", "") for block in result.content)
        return text, bool(result.is_error)
