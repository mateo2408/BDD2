import os
import sys
import unittest
from types import ModuleType, SimpleNamespace
from werkzeug.security import generate_password_hash

os.environ.setdefault('FLASK_SECRET_KEY', 'test-secret-for-auth-tests')


class FakeUsers:
    def __init__(self):
        self.user = None

    def find_one(self, query):
        if self.user and self.user['email'] == query.get('email'):
            return self.user
        return None


class FakeDatabase:
    def __init__(self):
        self.users = FakeUsers()

    def __getitem__(self, collection_name):
        if collection_name == 'app_users':
            return self.users
        raise AssertionError(f'Unexpected collection requested: {collection_name}')


fake_database = FakeDatabase()
database_stub = ModuleType('database')
database_stub.db_config = SimpleNamespace(database=fake_database)
sys.modules['database'] = database_stub

from app import app


class LoginTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()
        fake_database.users.user = {
            '_id': 'admin@example.com',
            'email': 'admin@example.com',
            'password_hash': generate_password_hash(
                'a-unique-test-password',
                method='pbkdf2:sha256',
            ),
            'is_active': True,
        }

    def test_valid_credentials_create_session_and_redirect(self):
        response = self.client.post(
            '/login',
            data={'email': 'ADMIN@example.com', 'password': 'a-unique-test-password'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/')
        with self.client.session_transaction() as session:
            self.assertEqual(session['user_id'], 'admin@example.com')

    def test_invalid_credentials_do_not_create_session(self):
        response = self.client.post(
            '/login',
            data={'email': 'admin@example.com', 'password': 'wrong-password'},
        )

        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id', session)

    def test_external_next_url_does_not_redirect_off_site(self):
        response = self.client.post(
            '/login',
            data={
                'email': 'admin@example.com',
                'password': 'a-unique-test-password',
                'next': 'https://attacker.example/',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/')

    def test_application_routes_require_login(self):
        response = self.client.get('/reportes')
        api_response = self.client.get('/api/catequizandos')

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.location)
        self.assertEqual(api_response.status_code, 401)

    def test_css_is_available_without_login(self):
        with self.client.get('/css/style.css') as response:
            self.assertEqual(response.status_code, 200)


if __name__ == '__main__':
    unittest.main()
