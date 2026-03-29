"""
mcp_server/server.py
FastAPI-based MCP server exposing tools as JSON-RPC 2.0 endpoints.
Runs on MCP_SERVER_PORT (default 8001).
"""
from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from mcp_server.tools import scrape_url, read_pdf, read_docx, save_artifact

load_dotenv()

app = FastAPI(
    title="Job Co-pilot MCP Server",
    description="Model Context Protocol tool server for web scraping and file handling.",
    version="1.0.0",
)

# ── JSON-RPC request/response models ─────────────────────────────────────────

class JsonRPCRequest(BaseModel):
    jsonrpc: str = "2.0"
    method: str
    params: dict = {}
    id: Any = None


class JsonRPCResponse(BaseModel):
    jsonrpc: str = "2.0"
    result: Any = None
    error: Any = None
    id: Any = None


# ── Tool registry ─────────────────────────────────────────────────────────────

TOOL_REGISTRY = {
    "scrape_url": {
        "description": "Fetch and clean a web page to markdown text",
        "params": ["url"],
        "async": True,
    },
    "read_pdf": {
        "description": "Extract text from a PDF (base64-encoded bytes)",
        "params": ["file_b64"],
        "async": False,
    },
    "read_docx": {
        "description": "Extract text from a DOCX (base64-encoded bytes)",
        "params": ["file_b64"],
        "async": False,
    },
    "save_artifact": {
        "description": "Persist a text artifact to disk",
        "params": ["filename", "content"],
        "async": False,
    },
}


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/mcp/tools", summary="List available MCP tools")
async def list_tools():
    return {"tools": TOOL_REGISTRY}


@app.post("/mcp/call", response_model=JsonRPCResponse, summary="Call a tool via JSON-RPC 2.0")
async def call_tool(request: JsonRPCRequest):
    method = request.method
    params = request.params

    try:
        if method == "scrape_url":
            result = await scrape_url(url=params["url"], timeout=params.get("timeout", 15))

        elif method == "read_pdf":
            import base64
            file_bytes = base64.b64decode(params["file_b64"])
            result = read_pdf(file_bytes)

        elif method == "read_docx":
            import base64
            file_bytes = base64.b64decode(params["file_b64"])
            result = read_docx(file_bytes)

        elif method == "save_artifact":
            result = save_artifact(
                filename=params["filename"],
                content=params["content"],
                subdir=params.get("subdir"),
            )

        else:
            return JsonRPCResponse(
                error={"code": -32601, "message": f"Method '{method}' not found"},
                id=request.id,
            )

    except KeyError as exc:
        return JsonRPCResponse(
            error={"code": -32602, "message": f"Missing parameter: {exc}"},
            id=request.id,
        )
    except Exception as exc:  # noqa: BLE001
        return JsonRPCResponse(
            error={"code": -32000, "message": str(exc)},
            id=request.id,
        )

    return JsonRPCResponse(result=result, id=request.id)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "mcp_server"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("MCP_SERVER_PORT", "8001"))
    uvicorn.run("mcp_server.server:app", host="0.0.0.0", port=port, reload=True)
