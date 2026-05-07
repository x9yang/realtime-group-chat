# 实时群聊系统 — 架构设计文档

## 概述

基于 TCP + 自定义 JSON Lines 协议 + asyncio 的终端实时群聊系统。包含中心聊天服务器（单进程 asyncio）、Textual TUI 客户端、以及覆盖所有交互类型的应用层通信协议。

**技术栈**: Python 3.11+, asyncio, aiosqlite, Textual, bcrypt

---

## 1. 系统架构

```
┌──────────────────────────────────────────────────────┐
│                   Chat Server                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐             │
│  │Connection │ │  Auth    │ │  Group   │             │
│  │ Manager  │ │ Manager  │ │ Manager  │             │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘             │
│       │             │            │                    │
│  ┌────┴─────────────┴────────────┴─────┐             │
│  │         Message Router              │             │
│  └────────────────┬────────────────────┘             │
│                   │                                  │
│  ┌────────────────┴────────────────────┐             │
│  │  Persistence Layer (aiosqlite)      │             │
│  └─────────────────────────────────────┘             │
└────────────┬─────────────────────────────────────────┘
             │  TCP (JSON Lines, \n 分隔)
    ┌────────┼────────┬────────────┐
    ▼        ▼        ▼            ▼
 ┌──────┐ ┌──────┐ ┌──────┐   ┌──────┐
 │Client│ │Client│ │Client│ … │Client│
 └──────┘ └──────┘ └──────┘   └──────┘
```

单进程 asyncio 事件循环处理所有连接、消息路由和 DB 操作。aiosqlite 确保 DB 不阻塞事件循环。

---

## 2. 通信协议

### 传输格式

- TCP 传输，每条消息为一行完整 JSON，以 `\n` 结尾（JSON Lines）
- 消息体内部换行符需转义为 `\n`
- 字符编码：UTF-8

### 消息结构

```json
{
  "type": "MESSAGE_TYPE",
  "ts": 1700000000,
  /* type-specific fields */
}
```

`type` 为必填字段，所有消息必须包含。`ts` 为发送方时间戳（Unix 秒），可选但建议。

### 客户端 → 服务器

| Type | 必填字段 | 说明 |
|------|---------|------|
| `REGISTER` | username, password | 注册新用户 |
| `LOGIN` | username, password | 登录 |
| `LOGOUT` | — | 登出 |
| `CREATE_GROUP` | group_name | 创建群组 |
| `JOIN_GROUP` | group_id | 加入群组 |
| `LEAVE_GROUP` | group_id | 退出群组 |
| `LIST_GROUPS` | — | 列出所有群组 |
| `SEND_MSG` | content, msg_type, to_group 或 to_user | 发送消息 |
| `GET_HISTORY` | session_id, session_type, before_ts, limit | 拉取历史消息 |
| `GET_ONLINE` | — | 获取在线用户列表 |
| `PING` | — | 心跳 |

`SEND_MSG` 中 `msg_type` 取值：`"text"` 或 `"image_base64"`。扩展新类型只需增加新值。

### 服务器 → 客户端

| Type | 必填字段 | 说明 |
|------|---------|------|
| `REGISTER_RESULT` | ok, error? | 注册结果 |
| `LOGIN_RESULT` | ok, token?, error? | 登录结果 |
| `NEW_MSG` | msg_id, from_user, content, msg_type, ts, to_group? 或 to_user? | 新消息投递 |
| `GROUP_LIST` | groups[] | 群组列表 |
| `GROUP_INFO` | group_id, group_name, owner, members[], created_at | 群组详情 |
| `USER_STATUS` | username, online | 用户上下线通知 |
| `HISTORY` | session_id, messages[] | 历史消息 |
| `ONLINE_USERS` | users[] | 在线用户列表 |
| `ERROR` | code, message | 错误响应 |
| `PONG` | — | 心跳应答 |

### 典型交互流

```
注册:
  C→S: {"type":"REGISTER","username":"alice","password":"***"}
  S→C: {"type":"REGISTER_RESULT","ok":true}

登录:
  C→S: {"type":"LOGIN","username":"alice","password":"***"}
  S→C: {"type":"LOGIN_RESULT","ok":true,"token":"abc123"}
  S→*: {"type":"USER_STATUS","username":"alice","online":true}

群聊消息:
  C→S: {"type":"SEND_MSG","to_group":"g1","content":"hi","msg_type":"text"}
  S→*: {"type":"NEW_MSG","msg_id":"m1","from":"alice","to_group":"g1",
         "content":"hi","msg_type":"text","ts":1700000000}

私聊消息:
  C→S: {"type":"SEND_MSG","to_user":"bob","content":"hi","msg_type":"text"}
  S→B: {"type":"NEW_MSG","msg_id":"m2","from":"alice","to_user":"bob",
         "content":"hi","msg_type":"text","ts":1700000000}
```

### 协议容错

- JSON 解析失败 → 返回 `{"type":"ERROR","code":"PARSE_ERROR","message":"..."}`，不断开连接
- 缺少 `type` 字段 → 返回 `ERROR`，code=`MISSING_TYPE`
- 未知 `type` 值 → 返回 `ERROR`，code=`UNKNOWN_TYPE`
- 必填字段缺失 → 返回 `ERROR`，code=`MISSING_FIELD`
- 任何非法消息格式不导致服务器崩溃

---

## 3. 服务器设计

### 目录结构

```
server/
├── main.py              # 入口：解析参数、启动服务器
├── config.py            # 配置常量（端口、DB 路径、心跳间隔等）
├── connection.py        # ConnectionManager：TCP 连接生命周期管理
├── auth.py              # AuthManager：注册、登录、登出、会话管理
├── group.py             # GroupManager：群组 CRUD、成员管理
├── router.py            # MessageRouter：消息分发、handler 路由表
├── heartbeat.py         # HeartbeatMonitor：心跳检测、断线清理
├── db.py                # 数据库初始化和迁移
├── models.py            # 数据模型（dataclass）
└── protocol.py          # 消息序列化/反序列化、校验
```

### 模块职责

#### ConnectionManager (`connection.py`)
- `accept` 循环：`asyncio.start_server` 接收 TCP 连接
- 每个连接维护 `(reader, writer)` 对
- `read_loop(reader, writer)`：按 `\n` 拆行 → `protocol.deserialize()` → 交给 MessageRouter
- `send_to_user(user_id, msg)`：序列化 JSON + 写入对应 writer；用户不在线时跳过
- `broadcast_to_group(group_id, msg, exclude_user=None)`：群播，排除发送者
- 连接注册表：`{user_id: asyncio.StreamWriter}`
- 断开时通知 HeartbeatMonitor 和 MessageRouter 清理

#### AuthManager (`auth.py`)
- `register(username, password)`：bcrypt 哈希密码 → 写入 users 表，用户名唯一约束
- `login(username, password)`：验证密码 → 生成随机 32 字符 token → 标记在线
- `logout(token)`：清除在线状态，通知相关方
- 在线用户集合：`{user_id: session_info}` 内存字典
- 重复登录检查：同一用户名已在线时拒绝新连接

#### GroupManager (`group.py`)
- `create_group(name, owner_id)` → 插入 groups 表
- `join_group(group_id, user_id)` → 插入 group_members 表
- `leave_group(group_id, user_id)` → 删除成员记录
- `list_groups()` → 查询所有群组
- `get_group_info(group_id)` → 群组详情 + 成员列表
- `get_user_groups(user_id)` → 用户所属群组

#### MessageRouter (`router.py`)
- 路由表：`{"SEND_MSG": handle_send_msg, "GET_HISTORY": handle_get_history, ...}`
- `dispatch(msg, user_id)`：查表 → 调用 handler
- `handle_SEND_MSG`：持久化消息到 DB → 群播 or 点对点投递
- `handle_USER_STATUS` 变更时：通知群组成员 + 当前私聊对象
- `handle_CREATE_GROUP` / `JOIN_GROUP` / `LEAVE_GROUP` 后广播群组变化

#### HeartbeatMonitor (`heartbeat.py`)
- 每 30 秒对所有已认证连接发送 PING
- 10 秒超时无 PONG → 判定连接断开
- 断开处理：关闭 writer → 从 ConnectionManager 移除 → 标记用户离线 → 广播状态变化

#### Persistence (`db.py`)
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at REAL NOT NULL DEFAULT (unixepoch())
);

CREATE TABLE groups_table (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    created_at REAL NOT NULL DEFAULT (unixepoch()),
    FOREIGN KEY (owner_id) REFERENCES users(id)
);

CREATE TABLE group_members (
    group_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    joined_at REAL NOT NULL DEFAULT (unixepoch()),
    PRIMARY KEY (group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES groups_table(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    from_user_id INTEGER NOT NULL,
    to_group_id TEXT,
    to_user_id INTEGER,
    content TEXT NOT NULL,
    msg_type TEXT NOT NULL DEFAULT 'text',
    ts REAL NOT NULL DEFAULT (unixepoch()),
    FOREIGN KEY (from_user_id) REFERENCES users(id)
);
CREATE INDEX idx_messages_group_ts ON messages(to_group_id, ts);
CREATE INDEX idx_messages_private_ts ON messages(to_user_id, ts);
```

所有 DB 操作通过 aiosqlite 执行，连接池 size=1（SQLite 单写）。

### 请求处理流程

```
TCP 数据到达 reader
 → 按 \n 拆行（buffer 处理半行情况）
 → protocol.deserialize(line)  → JSON 解析
   失败 → 返回 ERROR，继续处理下一行
 → protocol.validate(msg)  → 检查 type 字段
   失败 → 返回 ERROR
 → router.dispatch(msg, user_id)
 → handler 执行业务逻辑 + DB 操作
 → 结果持久化 + 消息投递/广播
```

---

## 4. 客户端设计

### 目录结构

```
client/
├── main.py              # 入口：创建 Textual App，连接服务器
├── config.py            # 服务器地址、端口、本地 DB 路径
├── screens/
│   ├── login.py         # 登录/注册界面
│   └── chat.py          # 主聊天界面
├── widgets/
│   ├── session_list.py  # 会话列表侧边栏
│   ├── message_view.py  # 消息展示区
│   ├── input_bar.py     # 消息输入框
│   └── status_bar.py    # 底部状态栏
├── network.py           # 异步 TCP 客户端
├── session.py           # SessionManager：会话状态、未读计数
├── db.py                # 本地 SQLite 持久化
└── protocol.py          # 协议编解码（与服务器对称）
```

### Textual 界面布局

```
┌──────────────┬──────────────────────────────┐
│  Session     │  Message View                │
│  List        │                              │
│              │  [alice]: Hello!             │
│  # General ──│  [bob]:   Hi there           │
│  # DevTeam   │  [alice]: How's it going?    │
│  @ bob      █│                              │
│  @ charlie   │                              │
│              │                              │
│              ├──────────────────────────────┤
│              │  Input Bar                   │
├──────────────┴──────────────────────────────┤
│  Status: ● Connected  |  Online: 12         │
└──────────────────────────────────────────────┘
```

- **Session List**（左侧 25% 宽度）：群组（`#` 前缀）和私聊（`@` 前缀），未读计数徽章，高亮当前选中
- **Message View**（中央）：消息滚动展示，Base64 图片显示 `[图片]` 占位符，可按键保存到文件
- **Input Bar**（底部固定）：消息输入，Enter 发送；`/help`、`/quit` 等系统命令
- **Status Bar**：连接状态 ●/○、在线人数、当前会话名

### 屏幕流转

```
App 启动 → LoginScreen
              ├─ register → LoginScreen
              ├─ login 成功 → ChatScreen
              │                ├─ 从本地 SQLite 恢复会话和未读计数
              │                ├─ 与服务器同步群组列表
              │                └─ 进入消息收发主循环
              └─ 退出 → App 终止
```

### SessionManager (`session.py`)

```python
@dataclass
class Session:
    session_id: str        # group_id 或 "private:<username>"
    session_type: str      # "group" 或 "private"
    display_name: str
    unread_count: int = 0
    messages: list[Message]
```

- 非活跃会话收到 NEW_MSG → `unread_count += 1`，UI 刷新徽章，写入 SQLite
- 切换到会话 → `unread_count = 0`，更新 `last_active`
- 启动时从 SQLite 恢复所有会话状态

### 网络层 (`network.py`)

```python
class ChatClient:
    async def connect(host, port)
    async def send(msg: dict)          # JSON → bytes + \n
    async def read_loop()              # 读行 → 解析 → dispatch
    async def reconnect()              # 断线重连，指数退避，max 5 次
    def on_message(callback)           # 注册消息处理器
```

`read_loop` 根据 type 分发：
- `NEW_MSG` → SessionManager 更新未读 + 本地 DB 写入 + UI 刷新
- `USER_STATUS` → 在线列表更新 + StatusBar 刷新
- `LOGIN_RESULT` → 触发屏幕切换
- `GROUP_LIST` → 同步群组到 Session List

### 本地持久化 (`db.py`)

```sql
CREATE TABLE messages (
    msg_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    session_type TEXT NOT NULL,
    from_user TEXT NOT NULL,
    content TEXT NOT NULL,
    msg_type TEXT NOT NULL DEFAULT 'text',
    timestamp REAL NOT NULL,
    is_mine INTEGER DEFAULT 0
);

CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY,
    session_type TEXT NOT NULL,
    display_name TEXT NOT NULL,
    unread_count INTEGER DEFAULT 0,
    last_active REAL NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX idx_msg_session_ts ON messages(session_id, timestamp);
```

---

## 5. 共享模块

服务端和客户端共享 `protocol.py`（消息编解码）和部分数据模型定义，放在共享目录：

```
common/
├── protocol.py          # serialize / deserialize / validate
└── constants.py         # 消息类型枚举
```

---

## 6. 项目结构总览

```
livechat/
├── Readme.md
├── requirements.txt
├── start_server.py      # 一键启动脚本
├── common/
│   ├── __init__.py
│   ├── protocol.py
│   └── constants.py
├── server/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── connection.py
│   ├── auth.py
│   ├── group.py
│   ├── router.py
│   ├── heartbeat.py
│   ├── db.py
│   └── models.py
├── client/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── screens/
│   │   ├── __init__.py
│   │   ├── login.py
│   │   └── chat.py
│   ├── widgets/
│   │   ├── __init__.py
│   │   ├── session_list.py
│   │   ├── message_view.py
│   │   ├── input_bar.py
│   │   └── status_bar.py
│   ├── network.py
│   ├── session.py
│   ├── db.py
│   └── protocol.py
├── tests/
│   ├── test_protocol.py
│   ├── test_server.py
│   ├── test_client.py
│   ├── test_integration.py
│   └── test_performance.py
└── docs/
    └── superpowers/
        └── specs/
            └── 2026-05-07-realtime-group-chat-design.md
```

---

## 7. 错误处理策略

### 服务端
- 所有 handler 用 try/except 包裹，异常返回 ERROR 消息，不断开连接
- DB 操作失败时记录日志，返回服务器内部错误
- 连接异常断开：捕获 `ConnectionResetError` / `asyncio.IncompleteReadError`，触发清理流程
- 使用 Python `logging` 模块记录所有异常，stdout + 文件双输出

### 客户端
- 网络异常：自动重连（指数退避 1s → 2s → 4s → 8s → 16s，最多 5 次）
- 重连成功后重新登录（使用保存的 token）
- 重连期间 UI 显示 "重新连接中..."，输入框禁用
- 所有重连尝试失败后提示用户手动重试

---

## 8. 测试策略

### 单元测试
- `test_protocol.py`：序列化/反序列化/校验、非法消息容错
- `test_server.py`：AuthManager、GroupManager、MessageRouter 各模块独立测试
- `test_client.py`：SessionManager 未读计数逻辑

### 集成测试
- `test_integration.py`：端到端流程（注册 → 登录 → 建群 → 群聊 → 私聊 → 历史消息）
- 多客户端并发消息测试
- 断线重连测试（主动断开 + 异常断开）
- 消息持久化恢复测试

### 性能测试
- `test_performance.py`：50 并发连接，消息延迟测量（目标 ≤ 500ms）
- 50 空闲连接 CPU 占用测量（目标 ≤ 5%）

### 验收测试
覆盖 Readme 要求的 7 个维度：基础功能全流程、多会话切换与未读计数、并发压力、断线检测与重连、协议容错、数据持久化恢复、TUI 高频消息流畅性
