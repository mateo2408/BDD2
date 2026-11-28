import os
import sys
import unittest
from contextlib import contextmanager
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from werkzeug.security import generate_password_hash

os.environ.setdefault('FLASK_SECRET_KEY', 'test-secret-for-auth-tests')

database_stub = ModuleType('database')
database_stub.db_config = SimpleNamespace(get_cursor=None)
sys.modules['database'] = database_stub

from app import app, db_config


class LoginTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()
        self.user = SimpleNamespace(
            id=1,
            email='admin@example.com',
            password_hash=generate_password_hash(
                'a-unique-test-password',
                method='pbkdf2:sha256',
            ),
            is_active=True,
        )

    def mock_user_query(self):
        user = self.user

        class FakeCursor:
            def execute(self, query, parameters):
                self.parameters = parameters

            def fetchone(self):
                return user if self.parameters[0] == user.email else None

        @contextmanager
        def fake_cursor():
            yield FakeCursor()

        return fake_cursor

    def test_valid_credentials_create_session_and_redirect(self):
        with patch.object(db_config, 'get_cursor', self.mock_user_query()):
            response = self.client.post(
                '/login',
                data={'email': 'ADMIN@example.com', 'password': 'a-unique-test-password'},
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/')
        with self.client.session_transaction() as session:
            self.assertEqual(session['user_id'], self.user.id)

    def test_invalid_credentials_do_not_create_session(self):
        with patch.object(db_config, 'get_cursor', self.mock_user_query()):
            response = self.client.post(
                '/login',
                data={'email': self.user.email, 'password': 'wrong-password'},
            )

        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id', session)

    def test_application_routes_require_login(self):
        response = self.client.get('/reportes')
        api_response = self.client.get('/api/catequizandos')

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.location)
        self.assertEqual(api_response.status_code, 401)


if __name__ == '__main__':
    unittest.main()
