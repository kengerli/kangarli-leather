"""Тесты платформенных эндпоинтов (health check, robots, sitemap)."""
from unittest.mock import patch

from django.test import TestCase


class HealthzTests(TestCase):
    def test_healthz_ok(self):
        response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    def test_healthz_reports_db_outage_as_503(self):
        with patch('core.views.connection') as mock_conn:
            mock_conn.cursor.side_effect = Exception('db down')
            response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['status'], 'error')

    def test_healthz_rejects_post(self):
        response = self.client.post('/healthz/')
        self.assertEqual(response.status_code, 405)


class RobotsSitemapTests(TestCase):
    def test_robots_txt_points_to_sitemap(self):
        response = self.client.get('/robots.txt')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Sitemap:', response.content.decode())
        self.assertIn('/sitemap.xml', response.content.decode())

    def test_sitemap_renders(self):
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<urlset', response.content)
