import unittest

from app.main import app


class RoutePathTests(unittest.TestCase):
    def test_auth_routes_use_versioned_paths(self):
        paths = set(app.openapi()["paths"])
        self.assertIn("/api/v1/auth/register", paths)
        self.assertIn("/api/v1/auth/login", paths)
        self.assertIn("/api/v1/auth/google", paths)
        self.assertIn("/api/v1/auth/me", paths)
        self.assertIn("/api/v1/auth/refresh", paths)
        self.assertNotIn("/auth/register", paths)

    def test_users_route_uses_versioned_path_and_public_schema(self):
        operation = app.openapi()["paths"]["/api/v1/users"]["get"]
        self.assertEqual(operation["responses"]["200"]["content"]["application/json"]["schema"]["type"], "array")


if __name__ == "__main__":
    unittest.main()
