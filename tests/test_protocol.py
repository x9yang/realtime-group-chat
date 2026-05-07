import pytest
import json
from common.constants import (
    MSG_TYPE_REGISTER, MSG_TYPE_LOGIN, MSG_TYPE_LOGOUT,
    MSG_TYPE_CREATE_GROUP, MSG_TYPE_JOIN_GROUP, MSG_TYPE_LEAVE_GROUP,
    MSG_TYPE_LIST_GROUPS, MSG_TYPE_SEND_MSG, MSG_TYPE_GET_HISTORY,
    MSG_TYPE_GET_ONLINE, MSG_TYPE_PING,
    MSG_TYPE_REGISTER_RESULT, MSG_TYPE_LOGIN_RESULT, MSG_TYPE_NEW_MSG,
    MSG_TYPE_GROUP_LIST, MSG_TYPE_GROUP_INFO, MSG_TYPE_USER_STATUS,
    MSG_TYPE_HISTORY, MSG_TYPE_ONLINE_USERS, MSG_TYPE_ERROR, MSG_TYPE_PONG,
    MSG_TYPE_TEXT, MSG_TYPE_IMAGE_BASE64,
    ERROR_PARSE, ERROR_MISSING_TYPE, ERROR_UNKNOWN_TYPE, ERROR_MISSING_FIELD,
    ERROR_AUTH, ERROR_NOT_FOUND, ERROR_INTERNAL,
    ALL_MESSAGE_TYPES, CLIENT_MESSAGE_TYPES, SERVER_MESSAGE_TYPES,
    VALID_MSG_TYPES,
)
from common.protocol import serialize, deserialize, validate, make_error


class TestConstants:
    def test_client_message_types(self):
        assert MSG_TYPE_REGISTER == "REGISTER"
        assert MSG_TYPE_LOGIN == "LOGIN"
        assert MSG_TYPE_SEND_MSG == "SEND_MSG"
        assert MSG_TYPE_PING == "PING"

    def test_server_message_types(self):
        assert MSG_TYPE_REGISTER_RESULT == "REGISTER_RESULT"
        assert MSG_TYPE_NEW_MSG == "NEW_MSG"
        assert MSG_TYPE_ERROR == "ERROR"
        assert MSG_TYPE_PONG == "PONG"

    def test_msg_type_values(self):
        assert MSG_TYPE_TEXT == "text"
        assert MSG_TYPE_IMAGE_BASE64 == "image_base64"

    def test_error_codes(self):
        assert ERROR_PARSE == "PARSE_ERROR"
        assert ERROR_MISSING_TYPE == "MISSING_TYPE"
        assert ERROR_UNKNOWN_TYPE == "UNKNOWN_TYPE"
        assert ERROR_MISSING_FIELD == "MISSING_FIELD"
        assert ERROR_AUTH == "AUTH_ERROR"
        assert ERROR_NOT_FOUND == "NOT_FOUND"
        assert ERROR_INTERNAL == "INTERNAL_ERROR"

    def test_all_message_types_are_strings(self):
        for t in ALL_MESSAGE_TYPES:
            assert isinstance(t, str)

    def test_valid_msg_types_contains_both(self):
        assert "text" in VALID_MSG_TYPES
        assert "image_base64" in VALID_MSG_TYPES


class TestSerialize:
    def test_serialize_simple_message(self):
        msg = {"type": "LOGIN", "username": "alice"}
        result = serialize(msg)
        assert result.endswith(b"\n")
        parsed = json.loads(result.decode("utf-8").strip())
        assert parsed["type"] == "LOGIN"
        assert parsed["username"] == "alice"
        assert "ts" in parsed

    def test_serialize_with_timestamp(self):
        msg = {"type": "SEND_MSG", "content": "hi", "ts": 1700000000}
        result = serialize(msg)
        assert result.endswith(b"\n")
        parsed = json.loads(result.decode("utf-8").strip())
        assert parsed["type"] == "SEND_MSG"


class TestDeserialize:
    def test_deserialize_valid_message(self):
        line = b'{"type": "LOGIN", "username": "alice"}\n'
        result = deserialize(line)
        assert result["type"] == "LOGIN"
        assert result["username"] == "alice"

    def test_deserialize_strips_newline(self):
        line = b'{"type": "PING"}\n'
        result = deserialize(line)
        assert result["type"] == "PING"

    def test_deserialize_invalid_json(self):
        result = deserialize(b"not json\n")
        assert result is None

    def test_deserialize_empty_string(self):
        result = deserialize(b"\n")
        assert result is None

    def test_deserialize_empty_bytes(self):
        result = deserialize(b"")
        assert result is None


class TestValidate:
    def test_valid_message(self):
        msg = {"type": "LOGIN", "username": "alice", "password": "123"}
        ok, error_msg = validate(msg)
        assert ok is True
        assert error_msg is None

    def test_missing_type_field(self):
        msg = {"username": "alice"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_TYPE" in error_msg

    def test_unknown_message_type(self):
        msg = {"type": "UNKNOWN_TYPE_XYZ"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "UNKNOWN_TYPE" in error_msg

    def test_register_missing_username(self):
        msg = {"type": "REGISTER", "password": "123"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_FIELD" in error_msg

    def test_send_msg_missing_content(self):
        msg = {"type": "SEND_MSG", "to_group": "g1", "msg_type": "text"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_FIELD" in error_msg or "content" in error_msg.lower()

    def test_send_msg_no_target(self):
        msg = {"type": "SEND_MSG", "content": "hi", "msg_type": "text"}
        ok, error_msg = validate(msg)
        assert ok is False

    def test_send_msg_invalid_msg_type(self):
        msg = {"type": "SEND_MSG", "content": "hi", "to_group": "g1", "msg_type": "video"}
        ok, error_msg = validate(msg)
        assert ok is False

    def test_create_group_missing_group_name(self):
        msg = {"type": "CREATE_GROUP"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_FIELD" in error_msg

    def test_join_group_missing_group_id(self):
        msg = {"type": "JOIN_GROUP"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_FIELD" in error_msg

    def test_leave_group_missing_group_id(self):
        msg = {"type": "LEAVE_GROUP"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_FIELD" in error_msg

    def test_get_history_missing_session_id(self):
        msg = {"type": "GET_HISTORY", "session_type": "group"}
        ok, error_msg = validate(msg)
        assert ok is False
        assert "MISSING_FIELD" in error_msg

    def test_ping_passes_validation(self):
        msg = {"type": "PING"}
        ok, error_msg = validate(msg)
        assert ok is True
        assert error_msg is None


class TestMakeError:
    def test_make_error_parse(self):
        msg = make_error("PARSE_ERROR", "invalid json")
        assert msg["type"] == "ERROR"
        assert msg["code"] == "PARSE_ERROR"

    def test_make_error_missing_type(self):
        msg = make_error("MISSING_TYPE")
        assert msg["type"] == "ERROR"
        assert msg["code"] == "MISSING_TYPE"
