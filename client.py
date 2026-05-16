"""
Client - Mô phỏng browser nhấn nút
────────────────────────────────────
Bước 1: POST /graphql  → lấy session_id + ws_endpoint
Bước 2: Connect WS     → nhận và decode Protobuf binary stream

Chạy: python client.py
"""

import asyncio
import httpx
import websockets
import time


# ─── Protobuf decoder ─────────────────────────────────────────────────────────

def read_varint(data: bytes, pos: int) -> tuple[int, int]:
    result, shift = 0, 0
    while pos < len(data):
        b = data[pos]; pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
    raise ValueError("Varint không hợp lệ")


def decode_proto(data: bytes, depth: int = 0) -> dict:
    """Decode Protobuf binary → dict, không cần .proto file"""
    pos, fields = 0, {}
    while pos < len(data):
        tag, pos  = read_varint(data, pos)
        field_num = tag >> 3
        wire_type = tag & 0x07

        if wire_type == 0:                          # Varint
            val, pos = read_varint(data, pos)
            fields[field_num] = val

        elif wire_type == 1:                        # 64-bit fixed
            fields[field_num] = int.from_bytes(data[pos:pos+8], "little")
            pos += 8

        elif wire_type == 2:                        # String / bytes / nested
            length, pos = read_varint(data, pos)
            chunk = data[pos:pos+length]; pos += length
            try:
                fields[field_num] = chunk.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    fields[field_num] = decode_proto(chunk, depth + 1)
                except Exception:
                    fields[field_num] = chunk       # raw bytes

        elif wire_type == 5:                        # 32-bit fixed
            fields[field_num] = int.from_bytes(data[pos:pos+4], "little")
            pos += 4

        else:
            break
    return fields


# ─── Pretty print ─────────────────────────────────────────────────────────────

FIELD_NAMES = {
    1: "msg_id",
    2: "msg_type",
    3: "sender",
    4: "content",
    5: "timestamp",
    6: "payload",
}

def pretty(fields: dict, indent: int = 4):
    pad = " " * indent
    for k, v in fields.items():
        name = FIELD_NAMES.get(k, f"field_{k}")
        if isinstance(v, dict):
            print(f"{pad}[{k}] {name}:")
            pretty(v, indent + 4)
        elif isinstance(v, int) and k == 5:
            print(f"{pad}[{k}] {name} = {v}  ({time.strftime('%H:%M:%S', time.localtime(v))})")
        elif isinstance(v, bytes):
            print(f"{pad}[{k}] {name} = <bytes {len(v)}> {v[:12].hex()}")
        else:
            print(f"{pad}[{k}] {name} = {v!r}")


# ─── Main ─────────────────────────────────────────────────────────────────────

async def run():
    print("=" * 55)
    print("  Mô phỏng Meta: GraphQL → WebSocket → Protobuf")
    print("=" * 55)

    # ── Bước 1: POST GraphQL ─────────────────────────────
    print("\n[1] POST /graphql ...")
    async with httpx.AsyncClient() as http:
        resp = await http.post(
            "http://localhost:8765/graphql",
            json={
                "query": """
                    subscription OnNotification($topic: String!) {
                        subscribe(topic: $topic) {
                            session_id
                            ws_endpoint
                        }
                    }
                """,
                "variables": {"topic": "notifications"},
            },
            headers={"Content-Type": "application/json"},
        )

    sub        = resp.json()["data"]["subscribe"]
    session_id = sub["session_id"]
    ws_url     = sub["ws_endpoint"]
    print(f"    ✓ session_id  = {session_id}")
    print(f"    ✓ ws_endpoint = {ws_url}")

    # ── Bước 2: Kết nối WebSocket ────────────────────────
    print(f"\n[2] WebSocket connect → {ws_url}")
    print("    Nhận Protobuf stream...\n" + "─" * 55)

    async with websockets.connect(ws_url) as ws:
        count = 0
        async for raw in ws:
            if not isinstance(raw, bytes):
                continue
            count += 1
            print(f"\n  📦 #{count}  {len(raw)} bytes  hex={raw[:6].hex()}")
            try:
                pretty(decode_proto(raw))
            except Exception as e:
                print(f"    ⚠ {e}  raw={raw.hex()}")

            if count >= 6:
                print("\n  ✅ Demo hoàn tất (6 messages)")
                break


if __name__ == "__main__":
    asyncio.run(run())
