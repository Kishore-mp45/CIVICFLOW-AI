from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core import security
from app.core.errors import AuthenticationError
from tests.conftest import make_settings


@pytest.fixture
def settings():
    return make_settings()


class TestPasswords:
    def test_correct_password_verifies(self) -> None:
        hashed = security.hash_password("open sesame 1")
        assert security.verify_password(hashed, "open sesame 1")

    def test_wrong_password_fails(self) -> None:
        assert not security.verify_password(
            security.hash_password("open sesame 1"), "open sesame 2"
        )

    def test_hash_is_salted_and_not_the_password(self) -> None:
        first, second = (
            security.hash_password("same-password"),
            security.hash_password("same-password"),
        )
        assert first != second
        assert "same-password" not in first

    def test_account_without_a_password_never_verifies(self) -> None:
        assert not security.verify_password(None, "anything")

    def test_garbage_hash_fails_instead_of_crashing(self) -> None:
        assert not security.verify_password("not-a-hash", "anything")


class TestLoginTokens:
    def test_round_trip(self, settings) -> None:
        claims = security.decode_access_token(
            security.create_access_token(7, 3, settings), settings
        )
        assert claims["sub"] == "7"
        assert claims["ver"] == 3

    def test_tampered_token_is_rejected(self, settings) -> None:
        token = security.create_access_token(7, 0, settings)
        with pytest.raises(AuthenticationError):
            security.decode_access_token(token[:-3] + "abc", settings)

    def test_wrong_secret_is_rejected(self, settings) -> None:
        other = make_settings(jwt_secret="another-secret-that-is-at-least-32-chars!!")
        token = security.create_access_token(7, 0, other)
        with pytest.raises(AuthenticationError):
            security.decode_access_token(token, settings)

    def test_expired_token_is_rejected(self, settings) -> None:
        past = datetime.now(UTC) - timedelta(hours=2)
        token = jwt.encode(
            {"sub": "7", "ver": 0, "iat": past, "exp": past + timedelta(minutes=1)},
            settings.jwt_secret.get_secret_value(),
            algorithm="HS256",
        )
        with pytest.raises(AuthenticationError):
            security.decode_access_token(token, settings)

    def test_token_without_an_algorithm_is_rejected(self, settings) -> None:
        future = datetime.now(UTC) + timedelta(hours=1)
        token = jwt.encode(
            {"sub": "7", "ver": 0, "iat": datetime.now(UTC), "exp": future},
            key="",
            algorithm="none",
        )
        with pytest.raises(AuthenticationError):
            security.decode_access_token(token, settings)

    @pytest.mark.parametrize("missing", ["sub", "ver", "exp", "iat"])
    def test_token_missing_a_required_claim_is_rejected(self, settings, missing: str) -> None:
        now = datetime.now(UTC)
        claims = {"sub": "7", "ver": 0, "iat": now, "exp": now + timedelta(hours=1)}
        del claims[missing]
        token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
        with pytest.raises(AuthenticationError):
            security.decode_access_token(token, settings)

    def test_garbage_is_rejected(self, settings) -> None:
        with pytest.raises(AuthenticationError):
            security.decode_access_token("not.a.token", settings)


class TestCsrfTokens:
    def test_valid_for_the_user_it_was_made_for(self, settings) -> None:
        token = security.create_csrf_token(5, settings)
        assert security.csrf_token_is_valid(token, 5, settings)

    def test_useless_for_another_user(self, settings) -> None:
        assert not security.csrf_token_is_valid(
            security.create_csrf_token(5, settings), 6, settings
        )

    def test_each_token_is_different(self, settings) -> None:
        assert security.create_csrf_token(5, settings) != security.create_csrf_token(5, settings)

    @pytest.mark.parametrize("bad", ["", "nodot", ".", "a.", ".b", "a.b"])
    def test_malformed_tokens_are_invalid(self, settings, bad: str) -> None:
        assert not security.csrf_token_is_valid(bad, 5, settings)

    def test_unsigned_value_is_invalid(self, settings) -> None:
        nonce = security.create_csrf_token(5, settings).split(".")[0]
        assert not security.csrf_token_is_valid(f"{nonce}.deadbeef", 5, settings)


class TestResetCodes:
    def test_format(self) -> None:
        code = security.generate_reset_code()
        parts = code.split("-")
        assert [len(p) for p in parts] == [4, 4, 4]
        assert all(c in "ABCDEFGHJKLMNPQRSTUVWXYZ23456789" for c in code.replace("-", ""))

    def test_codes_are_unique(self) -> None:
        assert len({security.generate_reset_code() for _ in range(200)}) == 200

    @pytest.mark.parametrize(
        "typed", ["ABCD-EFGH-JKLM", "abcd-efgh-jklm", " abcd efgh jklm ", "ABCDEFGHJKLM"]
    )
    def test_how_it_is_typed_does_not_matter(self, typed: str) -> None:
        assert security.hash_reset_code(typed) == security.hash_reset_code("ABCD-EFGH-JKLM")

    def test_hash_hides_the_code(self) -> None:
        digest = security.hash_reset_code("ABCD-EFGH-JKLM")
        assert len(digest) == 64
        assert "ABCD" not in digest
