import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.models import PasswordResetToken, Usuario
from app.routers import auth


class PasswordResetTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)
        self.addCleanup(engine.dispose)
        self.addCleanup(Base.metadata.drop_all, bind=engine)
        self.db = sessionmaker(bind=engine)()
        self.addCleanup(self.db.close)

        self.user = Usuario(
            username="prestamista",
            email="duena@gmail.com",
            hashed_password=auth.get_password_hash("old-password"),
            nombre_completo="Dueña del negocio",
            role="admin",
        )
        self.db.add(self.user)
        self.db.commit()

        self.smtp_config = patch.dict(
            os.environ,
            {
                "SMTP_HOST": "smtp.example.com",
                "SMTP_PORT": "587",
                "SMTP_USER": "mailer@example.com",
                "SMTP_PASSWORD": "test-only",
                "SMTP_FROM": "mailer@example.com",
                "FRONTEND_URL": "https://app.example.com",
            },
        )
        self.smtp_config.start()
        self.addCleanup(self.smtp_config.stop)
        sender_patcher = patch.object(auth, "send_password_reset_email")
        self.send_email = sender_patcher.start()
        self.addCleanup(sender_patcher.stop)

    def test_email_can_be_used_as_login_identifier(self):
        found = auth.get_user_by_login(self.db, "  DUENA@gmail.com ")

        self.assertEqual(found.id, self.user.id)

    def test_login_accepts_registered_email(self):
        form_data = OAuth2PasswordRequestForm(
            username="duena@gmail.com",
            password="old-password",
        )

        response = auth.login(form_data, self.db)

        self.assertEqual(response["username"], self.user.username)
        self.assertEqual(response["role"], self.user.role)

    def test_forgot_password_does_not_disclose_unknown_email(self):
        known_response = auth.forgot_password(
            auth.PasswordResetRequest(email="duena@gmail.com"),
            self.db,
        )
        unknown_response = auth.forgot_password(
            auth.PasswordResetRequest(email="nadie@gmail.com"),
            self.db,
        )

        self.assertEqual(known_response, unknown_response)
        self.assertEqual(self.send_email.call_count, 1)

    def test_reset_link_changes_password_and_cannot_be_reused(self):
        auth.forgot_password(
            auth.PasswordResetRequest(email="duena@gmail.com"),
            self.db,
        )
        reset_url = self.send_email.call_args.args[1]
        token = parse_qs(urlparse(reset_url).query)["reset_token"][0]
        stored_token = self.db.query(PasswordResetToken).one()
        self.assertNotEqual(stored_token.token_hash, token)

        auth.reset_password(
            auth.PasswordResetConfirm(
                token=token,
                new_password="new-password",
            ),
            self.db,
        )

        self.db.refresh(self.user)
        self.assertTrue(auth.verify_password("new-password", self.user.hashed_password))
        with self.assertRaises(HTTPException):
            auth.reset_password(
                auth.PasswordResetConfirm(
                    token=token,
                    new_password="another-password",
                ),
                self.db,
            )

    def test_expired_reset_link_is_rejected(self):
        token = "expired-reset-token-" + ("x" * 24)
        self.db.add(
            PasswordResetToken(
                user_id=self.user.id,
                token_hash=auth.hash_reset_token(token),
                expires_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1),
            )
        )
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            auth.reset_password(
                auth.PasswordResetConfirm(
                    token=token,
                    new_password="new-password",
                ),
                self.db,
            )

        self.assertEqual(error.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
