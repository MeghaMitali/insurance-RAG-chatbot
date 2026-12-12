from __future__ import annotations

import unittest
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

import auth
import main
from models import User, UserSession


class MemorySession:
    def __init__(self) -> None:
        self.user: User | None = None
        self.sessions: dict[str, UserSession] = {}

    def add(self, instance: object) -> None:
        if isinstance(instance, User):
            instance.id = instance.id or str(uuid4())
            instance.created_at = datetime.now(timezone.utc)
            self.user = instance
        elif isinstance(instance, UserSession):
            self.sessions[instance.token_hash] = instance

    def scalar(self, statement: object) -> User | None:
        return self.user

    def get(self, model: type, key: str) -> object | None:
        if model is User:
            return self.user if self.user is not None and self.user.id == key else None
        if model is UserSession:
            return self.sessions.get(key)
        return None

    def delete(self, instance: object) -> None:
        if isinstance(instance, UserSession):
            self.sessions.pop(instance.token_hash, None)

    def commit(self) -> None:
        pass

    def refresh(self, instance: object) -> None:
        pass

    def rollback(self) -> None:
        pass


class AuthenticationTests(unittest.TestCase):
    def test_signup_login_and_logout_use_revocable_server_session(self) -> None:
        db = MemorySession()
        created = main.signup(
            main.SignupRequest(
                name="  Test User ",
                email="TEST@example.com",
                password="a-strong-password",
            ),
            db,
        )
        login = main.login(
            main.LoginRequest(email="test@example.com", password="a-strong-password"),
            db,
        )

        self.assertEqual(created.email, "test@example.com")
        self.assertNotEqual(db.user.password_hash, "a-strong-password")
        self.assertEqual(len(db.sessions), 1)
        session_hash = next(iter(db.sessions))
        self.assertNotEqual(session_hash, login.access_token)

        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=login.access_token,
        )
        session = auth.get_current_session(credentials, db)
        self.assertEqual(auth.get_current_user(session, db).id, str(created.id))

        main.logout(session, db)
        with self.assertRaises(HTTPException) as raised:
            auth.get_current_session(credentials, db)
        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
