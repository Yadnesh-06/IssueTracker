
import unittest
from unittest.mock import MagicMock

from sqlalchemy.exc import OperationalError

from common.database import check_database_health


class TestDatabaseHealth(unittest.TestCase):

    def setUp(self):
        self.engine = MagicMock()

    def test_database_healthy(self):
        connection = self.engine.connect.return_value.__enter__.return_value

        result = check_database_health(self.engine)

        self.assertTrue(result)
        self.engine.connect.assert_called_once()

        connection.execute.assert_called_once()

        query = connection.execute.call_args.args[0]
        self.assertEqual(str(query), "SELECT 1")

    def test_database_unavailable(self):
        self.engine.connect.side_effect = OperationalError(
            statement="SELECT 1",
            params=None,
            orig=Exception("Database unavailable"),
        )

        result = check_database_health(self.engine)

        self.assertFalse(result)
        self.engine.connect.assert_called_once()

    def test_database_query_failure(self):
        connection = self.engine.connect.return_value.__enter__.return_value

        connection.execute.side_effect = OperationalError(
            statement="SELECT 1",
            params=None,
            orig=Exception("Query failed"),
        )

        result = check_database_health(self.engine)

        self.assertFalse(result)
        connection.execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
