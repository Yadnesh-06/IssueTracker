
import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError


logger = logging.getLogger(__name__)


def check_database_health(engine: Engine) -> bool:
    """
    Check database connectivity by executing SELECT 1.

    Returns:
        True if the database is reachable.
        False if the database check fails.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True

    except SQLAlchemyError:
        logger.warning("database.health_check_failed")
        return False
