"""Test-only MCP server (stdio). Implements initialize, tools/list and tools/call."""
import json
import sys

TOOLS = [{"name": "echo", "description": "echo text", "inputSchema": {"type": "object"}},
         {"name": "add", "description": "add numbers", "inputSchema": {"type": "object"}}]

for raw in sys.stdin:
    raw = raw.strip()
    if not raw:
        continue
    msg = json.loads(raw)
    if "id" not in msg:
        continue  # notification
    method, mid, params = msg.get("method"), msg["id"], msg.get("params", {})
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake", "version": "0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        args = params.get("arguments", {})
        if params["name"] == "echo":
            text = args.get("text", "")
        elif params["name"] == "add":
            text = str(args.get("a", 0) + args.get("b", 0))
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "no tool"}}), flush=True)
            continue
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "unknown"}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}), flush=True)
