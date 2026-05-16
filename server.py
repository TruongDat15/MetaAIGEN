"""
Mock Server - Mô phỏng kiểu Meta
─────────────────────────────────
POST /graphql          → nhận GraphQL query, trả session_id + ws_endpoint
WS   /ws/{session_id} → stream Protobuf binary messages mỗi 2 giây

Chạy: python server.py
"""

import asyncio
import time
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Any

app = FastAPI(title="Mock Meta Server")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


# ─── Protobuf encoder ─────────────────────────────────────────────────────────
#
# Schema:
#   message Notification {
#       int32   msg_id    = 1;
#       string  msg_type  = 2;
#       string  sender    = 3;
#       string  content   = 4;
#       int64   timestamp = 5;
#       Payload payload   = 6;
#   }
#   message Payload {
#       string  url      = 1;
#       int32   priority = 2;
#   }
# ──────────────────────────────────────────────────────────────────────────────

def encode_varint(n: int) -> bytes:
    out = []
    while True:
        group = n & 0x7F
        n >>= 7
        out.append(group | 0x80 if n else group)
        if not n:
            break
    return bytes(out)

def field(num: int, wire: int, body: bytes) -> bytes:
    return encode_varint((num << 3) | wire) + body

def proto_int(num: int, val: int) -> bytes:
    return field(num, 0, encode_varint(val))

def proto_str(num: int, val: str) -> bytes:
    enc = val.encode()
    return field(num, 2, encode_varint(len(enc)) + enc)

def proto_msg(num: int, body: bytes) -> bytes:
    return field(num, 2, encode_varint(len(body)) + body)


def build_proto(msg_id: int, msg_type: str, sender: str, content: str) -> bytes:
    payload = (
        proto_str(1, f"https://scontent.xx.fbcdn.net/v/{msg_id}.jpg")
        + proto_int(2, 1 if msg_type == "image" else 0)
    )
    return (
        proto_int(1, msg_id)
        + proto_str(2, msg_type)
        + proto_str(3, sender)
        + proto_str(4, content)
        + proto_int(5, int(time.time()))
        + proto_msg(6, payload)
    )


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.post("/graphql")
async def graphql(body: dict[str, Any]):
    query     = body.get("query", "")
    variables = body.get("variables", {})
    print(f"\n[GraphQL] ← {query.strip()[:60]}...")
    print(f"          variables={variables}")

    session_id = f"sess_{int(time.time() * 1000)}"
    return JSONResponse({
        "data": {
            "subscribe": {
                "session_id":  session_id,
                "ws_endpoint": f"ws://localhost:8765/ws/{session_id}",
                "topic":       variables.get("topic", "notifications"),
                "status":      "ok",
            }
        }
    })


@app.websocket("/ws/{session_id}")
async def ws_endpoint(ws: WebSocket, session_id: str):
    await ws.accept()
    print(f"\n[WS] Client kết nối: {session_id}")
    senders = ["Alice", "Bob", "Charlie", "Diana"]
    types   = ["text", "image", "reaction", "sticker"]
    try:
        # Handshake
        await ws.send_bytes(proto_str(1, "connected") + proto_str(2, session_id))

        seq = 1
        while True:
            await asyncio.sleep(2)
            sender  = senders[seq % len(senders)]
            mtype   = types[seq % len(types)]
            content = f"[{mtype.upper()}] Tin nhắn #{seq} từ {sender}"
            proto   = build_proto(seq, mtype, sender, content)
            await ws.send_bytes(proto)
            print(f"[WS] → {len(proto)}B | #{seq} | {sender}: {content}")
            seq += 1
    except WebSocketDisconnect:
        print(f"[WS] Ngắt kết nối: {session_id}")


if __name__ == "__main__":
    print("🚀 Mock Meta Server → http://localhost:8765")
    print("   POST /graphql  |  WS /ws/:session_id\n")
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="warning")
