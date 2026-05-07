import pytest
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
