import secrets
import unittest

import httpx

from agentmesh_monitoring_preview import DIMENSIONS, PROVIDERS, SERVICES, create_app


def fixture_snapshot():
    marker = 'fixture detail must remain private'
    return {
        'services': {name: {'port': 9000 + i, 'ready': True, 'private_detail': marker}
                     for i, name in enumerate(SERVICES)},
        'quota': {provider: {field: {'reserved': 1, 'limit': None if field == 'tpm' else 5,
                                     'remaining': marker} for field in DIMENSIONS} for provider in PROVIDERS},
        'status_checked_at': '2026-01-01T12:00:00+00:00', 'quota_checked_at': '2026-01-01T12:00:00+00:00',
        'owner_archive_verified': True, 'off_device_verified': False, 'startup_fixtures': 2,
        'private_detail': marker,
    }


class MonitoringTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe(32)
        self.authorization = {'Authorization': 'Bearer ' + self.key}
        self.reads = 0

    def read_snapshot(self):
        self.reads += 1
        return fixture_snapshot()

    def client(self, loader=None):
        app = create_app(loader or self.read_snapshot, self.key)
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://127.0.0.1')

    async def test_access_denied_before_data_read(self):
        async with self.client() as client:
            for headers in ({}, {'Authorization': 'Bearer denied'}, list(self.authorization.items()) * 2):
                response = await client.get('/status', headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual((await client.get('/status', params={'token': self.key})).status_code, 401)
            self.assertEqual((await client.get('/status', headers={**self.authorization, 'Host': 'example.invalid'})).status_code, 400)
        self.assertEqual(self.reads, 0)

    async def test_authorized_output_only_includes_approved_fields(self):
        async with self.client() as client:
            status = await client.get('/status', headers=self.authorization)
            page = await client.get('/', headers=self.authorization)
            self.assertEqual((await client.get('/openapi.json', headers=self.authorization)).status_code, 404)
        self.assertEqual((status.status_code, page.status_code, self.reads), (200, 200, 2))
        self.assertEqual(status.json()['quota']['Gemini']['rpm']['remaining'], 4)
        self.assertIsNone(status.json()['quota']['Gemini']['tpm']['remaining'])
        for response in (status, page):
            self.assertNotIn('fixture detail must remain private', response.text)
            self.assertNotIn(self.key, response.text)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')

    async def test_unavailable_or_malformed_telemetry_is_redacted(self):
        def unavailable():
            raise OSError('fixture detail must remain private')

        for loader in (unavailable, lambda: {'services': 'malformed'}):
            async with self.client(loader) as client:
                response = await client.get('/status', headers=self.authorization)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {'detail': 'Monitoring data unavailable'})
