#!/usr/bin/env python3
"""MCP server (stdio) for wireless iPhone control through iphone.py.

No dependencies beyond the Python standard library. Speaks JSON-RPC 2.0 over
stdin/stdout, one message per line, as the MCP stdio transport defines.
"""
import base64
import contextlib
import json
import sys
import traceback

import iphone

PROTOCOL = "2025-06-18"
_w = None


def wda():
    global _w
    if _w is None:
        _w = iphone.WDA()
    return _w


def _num(props):
    return {k: {"type": "number", "description": d} for k, d in props.items()}


TOOLS = [
    {"name": "start_agent", "description": "Wake the iPhone agent over Wi-Fi, no cable (10 to 16 s). Call this first. The phone must be unlocked.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "stop_agent", "description": "Stop the iPhone agent and hand the phone back. Call this when the job is done.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "status", "description": "Check before you act: is the agent ready, is the phone locked, which app is in front.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "screenshot", "description": "See the phone screen as an image (JPEG or PNG, as the agent returns it). Prefer ui_tree for finding controls.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "ui_tree", "description": "Read the screen as text: every control with its label (accessibility tree). Cheaper than a screenshot; use it first.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "tap", "description": "Tap a point on the real screen, in points (not pixels). Prefer tap_element when the control has a label.",
     "inputSchema": {"type": "object", "properties": _num({"x": "x in points", "y": "y in points"}), "required": ["x", "y"]}},
    {"name": "tap_element", "description": "Tap a control by its accessibility id or label. The reliable way to press a button.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "swipe", "description": "Swipe or scroll from one point to another, in points.",
     "inputSchema": {"type": "object", "properties": _num({"x1": "start x", "y1": "start y", "x2": "end x", "y2": "end y",
                                                            "ms": "duration in ms (default 300)"}),
                     "required": ["x1", "y1", "x2", "y2"]}},
    {"name": "type_text", "description": "Type text into the focused field, the whole string in one fast call. Tap the field first.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "find_element", "description": "Find one control by accessibility id, label or predicate; returns its id, label, value and frame.",
     "inputSchema": {"type": "object", "properties": {
         "using": {"type": "string", "enum": ["accessibility id", "predicate string", "class chain"], "default": "accessibility id"},
         "value": {"type": "string"}}, "required": ["value"]}},
    {"name": "launch_app", "description": "Open an app straight away by bundle id (for example com.apple.Preferences), no home-screen hunting.",
     "inputSchema": {"type": "object", "properties": {"bundle_id": {"type": "string"}}, "required": ["bundle_id"]}},
]


def call(name, a):
    if name == "start_agent":
        return {"url": iphone.start_agent()}
    if name == "stop_agent":
        global _w
        iphone.stop_agent()
        _w = None
        return "stopped"
    w = wda()
    if name == "status":
        return {"ready": w.status().get("ready"), "locked": w.locked(), "active": w.active_app().get("bundleId")}
    if name == "screenshot":
        img = w.screenshot()
        return ("image", base64.b64encode(img).decode(), "image/png" if img[:4] == b"\x89PNG" else "image/jpeg")
    if name == "ui_tree":
        return w.source()
    if name == "tap":
        w.tap(a["x"], a["y"])
        return "ok"
    if name == "tap_element":
        w.tap_id(a["id"])
        return "ok"
    if name == "swipe":
        ms = int(a.get("ms", 300))
        w.s("POST", "/actions", {"actions": [{"type": "pointer", "id": "finger1", "parameters": {"pointerType": "touch"},
                                             "actions": [{"type": "pointerMove", "duration": 0, "x": a["x1"], "y": a["y1"]},
                                                         {"type": "pointerDown", "button": 0},
                                                         {"type": "pointerMove", "duration": ms, "x": a["x2"], "y": a["y2"]},
                                                         {"type": "pointerUp", "button": 0}]}]})
        return "ok"
    if name == "type_text":
        w.type(a["text"])
        return "ok"
    if name == "find_element":
        el = w.find(a.get("using", "accessibility id"), a["value"])
        get = lambda attr: w.s("GET", f"/element/{el}/attribute/{attr}")["value"]
        return {"element": el, "label": get("label"), "value": get("value"),
                "rect": w.s("GET", f"/element/{el}/rect")["value"]}
    if name == "launch_app":
        w.launch(a["bundle_id"])
        return "ok"
    raise ValueError(f"unknown tool {name}")


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "iphone-wireless", "version": "0.1.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        p = msg["params"]
        try:
            with contextlib.redirect_stdout(sys.stderr):  # keep stdout for JSON-RPC only
                out = call(p["name"], p.get("arguments") or {})
        except Exception as e:  # report to the model, not as a protocol error
            return {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}
        if isinstance(out, tuple) and out[0] == "image":
            return {"content": [{"type": "image", "data": out[1], "mimeType": out[2]}]}
        text = out if isinstance(out, str) else json.dumps(out)
        return {"content": [{"type": "text", "text": text}]}
    if method == "ping":
        return {}
    if mid is None:
        return None  # a notification needs no reply
    raise LookupError(method)


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        mid = msg.get("id")
        try:
            res = handle(msg)
            if mid is not None:
                out = {"jsonrpc": "2.0", "id": mid, "result": res}
            else:
                continue
        except LookupError as e:
            out = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {e}"}}
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            out = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
