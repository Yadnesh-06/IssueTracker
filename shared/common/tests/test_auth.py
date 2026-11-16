
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from common.auth import get_current_user

from common.auth import CurrentUser, verify_access_token


class TestJWTVerification(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )

        cls.private_key = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()

        cls.public_key = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()

        cls.user_id = str(uuid4())

    def create_token(self, **overrides):
        now = datetime.now(timezone.utc)

        payload = {
            "sub": self.user_id,
            "username": "testuser",
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "type": "access",
        }

        payload.update(overrides)

        return jwt.encode(
            payload,
            self.private_key,
            algorithm="RS256",
        )

    def setUp(self):
        self.key_patch = patch.dict(
            os.environ,
            {"JWT_PUBLIC_KEY": self.public_key},
        )
        self.key_patch.start()
        self.addCleanup(self.key_patch.stop)

    def test_valid_access_token(self):
        token = self.create_token()
        user = verify_access_token(token)

        self.assertIsInstance(user, CurrentUser)
        self.assertEqual(str(user.id), self.user_id)
        self.assertEqual(user.username, "testuser")

    def test_expired_token(self):
        token = self.create_token(
            exp=datetime.now(timezone.utc)
            - timedelta(minutes=2)
        )

        with self.assertRaises(HTTPException) as error:
            verify_access_token(token)

        self.assertEqual(error.exception.status_code, 401)

    def test_refresh_token_rejected(self):
        token = self.create_token(type="refresh")

        with self.assertRaises(HTTPException) as error:
            verify_access_token(token)

        self.assertEqual(error.exception.status_code, 401)

    def test_invalid_signature(self):
        other_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )

        token = jwt.encode(
            {
                "sub": self.user_id,
                "username": "testuser",
                "iat": datetime.now(timezone.utc),
                "exp": datetime.now(timezone.utc)
                + timedelta(minutes=15),
                "type": "access",
            },
            other_key,
            algorithm="RS256",
        )

        with self.assertRaises(HTTPException) as error:
            verify_access_token(token)

        self.assertEqual(error.exception.status_code, 401)

    def test_missing_required_claim(self):
        token = self.create_token()
        payload = jwt.decode(
            token,
            self.public_key,
            algorithms=["RS256"],
        )

        del payload["sub"]

        invalid_token = jwt.encode(
            payload,
            self.private_key,
            algorithm="RS256",
        )

        with self.assertRaises(HTTPException) as error:
            verify_access_token(invalid_token)

        self.assertEqual(error.exception.status_code, 401)

    def test_invalid_user_uuid(self):
        token = self.create_token(sub="invalid-uuid")

        with self.assertRaises(HTTPException) as error:
            verify_access_token(token)

        self.assertEqual(error.exception.status_code, 401)

    def test_missing_public_key(self):
        token = self.create_token()

        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                verify_access_token(token)

    
    def test_token_within_expiration_leeway(self):
        token = self.create_token(
            exp=datetime.now(timezone.utc)
            - timedelta(seconds=20)
        )

        user = verify_access_token(token)

        self.assertEqual(str(user.id), self.user_id)

    def test_token_beyond_expiration_leeway(self):
        token = self.create_token(
            exp=datetime.now(timezone.utc)
            - timedelta(seconds=40)
        )

        with self.assertRaises(HTTPException) as error:
            verify_access_token(token)

        self.assertEqual(error.exception.status_code, 401)

    def test_missing_bearer_credentials(self):
        with self.assertRaises(HTTPException) as error:
            get_current_user(credentials=None)

        self.assertEqual(error.exception.status_code, 401)

    def test_valid_bearer_credentials(self):
        token = self.create_token()

        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=token,
        )

        user = get_current_user(credentials=credentials)

        self.assertEqual(str(user.id), self.user_id)
        self.assertEqual(user.username, "testuser")



if __name__ == "__main__":
    unittest.main()
