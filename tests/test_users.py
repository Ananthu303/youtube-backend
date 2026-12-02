import unittest
from unittest.mock import AsyncMock, Mock

from fastapi import HTTPException

from app.routers.users import list_users
from app.models.user import User


class ListUsersTests(unittest.IsolatedAsyncioTestCase):
    async def test_admin_can_list_users_in_id_order(self):
        db = AsyncMock()
        result = Mock()
        result.all.return_value = [User(id=1), User(id=2)]
        db.scalars.return_value = result

        users = await list_users(db=db, current_user=User(id=3, role="admin"))

        self.assertEqual([user.id for user in users], [1, 2])
        query = str(db.scalars.await_args.args[0].compile(compile_kwargs={"literal_binds": True}))
        self.assertIn("ORDER BY users.id", query)

    async def test_member_cannot_list_users(self):
        db = AsyncMock()
        with self.assertRaises(HTTPException) as error:
            await list_users(db=db, current_user=User(id=3, role="member"))
        self.assertEqual(error.exception.status_code, 403)
        db.scalars.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
