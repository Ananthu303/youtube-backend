"""API names and paths shared by routers and application setup."""

API_PREFIX = "/api/v1"

AUTH = "auth"
AUTH_BASE = f"/{AUTH}"
AUTH_REGISTER = "/register"
AUTH_LOGIN = "/login"
AUTH_GOOGLE = "/google"
AUTH_ME = "/me"
AUTH_REFRESH = "/refresh"

USERS = "users"
USERS_BASE = f"/{USERS}"
USER_BY_ID = f"{USERS_BASE}/{{user_id}}"
