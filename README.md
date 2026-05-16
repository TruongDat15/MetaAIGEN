# Mock Meta — GraphQL + WebSocket + Protobuf Demo

Mô phỏng luồng hoạt động của Meta (Facebook): nhấn một nút → gửi GraphQL → nhận real-time binary stream qua WebSocket được encode bằng Protobuf.

---

## Kiến trúc

```
client.py                          server.py (FastAPI)
    │                                    │
    │── POST /graphql ─────────────────> │  nhận GraphQL subscription
    │<─ { session_id, ws_endpoint } ──── │  trả về session + WS URL
    │                                    │
    │── WS /ws/{session_id} ───────────> │  kết nối WebSocket
    │<─ [binary] handshake frame ─────── │  frame xác nhận kết nối
    │<─ [binary] Protobuf message ─────── │  stream mỗi 2 giây
    │<─ [binary] Protobuf message ─────── │
    │           ...                      │
```

---

## Cài đặt

```bash
pip install fastapi uvicorn websockets httpx
```

---

## Chạy

```bash
# Terminal 1 — khởi động server
python server.py

# Terminal 2 — chạy client
python client.py
```

---

## Cấu trúc file

```
.
├── server.py   # FastAPI server: POST /graphql + WS /ws/{session_id}
├── client.py   # Client: gửi GraphQL → kết nối WS → decode Protobuf
└── README.md
```

---

## Protobuf Schema

Không dùng file `.proto`. Encode/decode thủ công theo wire format.

```
message Notification {
    int32   msg_id    = 1;
    string  msg_type  = 2;   // text | image | reaction | sticker
    string  sender    = 3;
    string  content   = 4;
    int64   timestamp = 5;
    Payload payload   = 6;
}

message Payload {
    string  url      = 1;   // https://scontent.xx.fbcdn.net/...
    int32   priority = 2;
}
```

---

## Protobuf Wire Format (tham khảo)

| Wire Type | ID | Dùng cho |
|---|---|---|
| Varint | 0 | int32, int64, bool |
| 64-bit | 1 | fixed64, double |
| Length-delimited | 2 | string, bytes, nested message |
| 32-bit | 5 | fixed32, float |

Mỗi field được encode theo dạng:
```
[tag varint] [value]
 └── tag = (field_number << 3) | wire_type
```

---

## Ví dụ output

```
[1] POST /graphql ...
    ✓ session_id  = sess_1778924198546
    ✓ ws_endpoint = ws://localhost:8765/ws/sess_1778924198546

[2] WebSocket connect → ws://localhost:8765/ws/sess_1778924198546

  📦 #1  31 bytes  hex=0a09636f6e6e
    [1] msg_id   = 'connected'
    [2] msg_type = 'sess_1778924198546'

  📦 #2  95 bytes  hex=08011205696d
    [1] msg_id    = 1
    [2] msg_type  = 'image'
    [3] sender    = 'Bob'
    [4] content   = '[IMAGE] Tin nhắn #1 từ Bob'
    [5] timestamp = 1778924200  (09:36:40)
    [6] payload:
        [1] url      = 'https://scontent.xx.fbcdn.net/v/1.jpg'
        [2] priority = 1
```

---

## Mở rộng

**Thêm authentication header:**
```python
async with httpx.AsyncClient() as http:
    resp = await http.post(
        "http://localhost:8765/graphql",
        json={...},
        headers={
            "Authorization": "Bearer <token>",
            "Cookie": "xs=abc; c_user=123",
        }
    )
```

**Gửi message ngược từ client lên server:**
```python
async with websockets.connect(ws_url) as ws:
    await ws.send(b'\x01\x00\x00\x00')   # binary frame
    async for raw in ws:
        ...
```

**Dùng blackboxprotobuf để decode tự động:**
```bash
pip install blackboxprotobuf
```
```python
import blackboxprotobuf
decoded, typedef = blackboxprotobuf.decode_message(raw_bytes)
print(decoded)
```

**Bắt traffic thật bằng mitmproxy:**
```bash
pip install mitmproxy
mitmdump -s ws_capture.py --listen-port 8080
```
