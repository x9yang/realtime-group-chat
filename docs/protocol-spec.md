# Chat Protocol Specification

## Transport Layer

- **Protocol**: TCP
- **Encoding**: UTF-8
- **Format**: JSON Lines (one JSON object per line, terminated by `\n`)
- **Default Port**: 9000
- **Framing**: Each message is a single line of valid JSON followed by a newline character. The receiver reads bytes until a newline, then parses the preceding bytes as JSON.

## Message Structure

Every message is a JSON object. All messages include a `type` field (string) identifying the message kind.

Optional common fields:
- `ts`: Unix timestamp (float). The server sets this automatically when serializing if not present.
- `token`: Authentication token (string). Sent by the client after login to identify the session.

## Client to Server Message Types

| Type | Required Fields | Description |
|------|----------------|-------------|
| `REGISTER` | `username`, `password` | Register a new user account |
| `LOGIN` | `username`, `password` | Authenticate and receive a session token |
| `LOGOUT` | (none) | End the current session |
| `CREATE_GROUP` | `group_name` | Create a new chat group |
| `JOIN_GROUP` | `group_id` | Join an existing group |
| `LEAVE_GROUP` | `group_id` | Leave a group |
| `LIST_GROUPS` | (none) | List all groups on the server |
| `SEND_MSG` | `content`, `msg_type`, and one of `to_group` or `to_user` | Send a message to a group or user |
| `GET_HISTORY` | `session_id`, `session_type` | Retrieve message history for a group or private chat |
| `GET_ONLINE` | (none) | Get list of online users |
| `PING` | (none) | Connection keep-alive ping |
| `PONG` | (none) | Connection keep-alive pong response |

### SEND_MSG details

- `content` (string): The message content
- `msg_type` (string): Content type, one of `text` or `image_base64`
- `to_group` (string): Target group ID (mutually exclusive with `to_user`)
- `to_user` (string): Target username (mutually exclusive with `to_group`)

### GET_HISTORY details

- `session_id` (string): Group ID or private session ID
- `session_type` (string): `group` or `private`
- `limit` (int, optional): Max messages to return (default 50)
- `before_ts` (float, optional): Timestamp upper bound (default now)

## Server to Client Message Types

| Type | Description |
|------|-------------|
| `REGISTER_RESULT` | Response to REGISTER with `ok` (bool) and optional `error` (string) |
| `LOGIN_RESULT` | Response to LOGIN with `ok` (bool) and `token` (string) |
| `NEW_MSG` | Delivered message with `msg_id`, `from_user`, `content`, `msg_type`, `ts`, and target (`to_group` or `to_user`) |
| `GROUP_LIST` | List of groups with `groups` array |
| `GROUP_INFO` | Group details with `group_id`, `group_name`, `owner`, `members` |
| `USER_STATUS` | Broadcast when a user comes online/offline with `username` and `online` (bool) |
| `HISTORY` | History query result with `session_id` and `messages` array |
| `ONLINE_USERS` | Online user list with `users` array of usernames |
| `ERROR` | Error response with `code` and `message` |
| `PONG` | Response to PING |

## Error Codes

| Code | Meaning |
|------|---------|
| `PARSE_ERROR` | Invalid JSON syntax |
| `MISSING_TYPE` | Message missing `type` field |
| `UNKNOWN_TYPE` | Unrecognized message `type` value |
| `MISSING_FIELD` | Required field missing from message |
| `AUTH_ERROR` | Authentication required or invalid credentials |
| `NOT_FOUND` | Requested resource (user, group) not found |
| `INTERNAL_ERROR` | Unexpected server-side error |

All error messages have the structure:
```json
{"type": "ERROR", "code": "<error_code>", "message": "<description>"}
```

## Typical Interaction Flows

### Registration

```
Client → {"type": "REGISTER", "username": "alice", "password": "secret123"}
Server → {"type": "REGISTER_RESULT", "ok": true, "error": null}
```

If the username already exists:
```json
{"type": "REGISTER_RESULT", "ok": false, "error": "Username already exists"}
```

### Login

```
Client → {"type": "LOGIN", "username": "alice", "password": "secret123"}
Server → {"type": "LOGIN_RESULT", "ok": true, "token": "abc123..."}
Server → {"type": "USER_STATUS", "username": "alice", "online": true}  (broadcast to all)
```

If login fails:
```json
{"type": "LOGIN_RESULT", "ok": false, "token": "Invalid username or password"}
```

### Group Chat

Create a group:
```
Client → {"type": "CREATE_GROUP", "group_name": "General"}
Server → {"type": "GROUP_INFO", "group_id": "a1b2c3d4", "group_name": "General", "owner": 1, "members": [1]}
```

Join a group:
```
Client → {"type": "JOIN_GROUP", "group_id": "a1b2c3d4"}
Server → {"type": "GROUP_INFO", "group_id": "a1b2c3d4", ...}  (sent to joiner and existing members)
```

Send a group message:
```
Client → {"type": "SEND_MSG", "to_group": "a1b2c3d4", "content": "Hello everyone!", "msg_type": "text"}
Server → {"type": "NEW_MSG", "msg_id": "...", "from_user": "alice", "to_group": "a1b2c3d4", "content": "Hello everyone!", "msg_type": "text", "ts": 1700000000.0}  (delivered to all group members)
```

### Private Chat

```
Client → {"type": "SEND_MSG", "to_user": "bob", "content": "Hey Bob", "msg_type": "text"}
Server → {"type": "NEW_MSG", "msg_id": "...", "from_user": "alice", "to_user": "bob", "content": "Hey Bob", "msg_type": "text", "ts": 1700000000.0}  (delivered to both sender and receiver)
```

### Get History

```
Client → {"type": "GET_HISTORY", "session_id": "a1b2c3d4", "session_type": "group", "limit": 20}
Server → {"type": "HISTORY", "session_id": "a1b2c3d4", "messages": [{"msg_id": "...", "from_user": "alice", "content": "Hello!", "msg_type": "text", "ts": 1700000000.0}, ...]}
```

### Heartbeat

```
Client → {"type": "PING"}
Server → {"type": "PONG"}
```

### Logout

```
Client → {"type": "LOGOUT"}
Server → {"type": "USER_STATUS", "username": "alice", "online": false}  (broadcast to all)
```
