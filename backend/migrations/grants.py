"""Give the API's database user access to a table. It has none until a migration calls this."""

from alembic import context, op


def grant_to_app(table: str, *privileges: str) -> None:
    app_user = context.config.attributes["app_user"]
    op.execute(f"GRANT {', '.join(privileges)} ON {table} TO {app_user}")
