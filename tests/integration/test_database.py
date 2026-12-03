"""The database wrapper: what a read can and cannot see while a write is under way."""

from __future__ import annotations

from vinted_bot.db.connection import Database


async def test_a_read_during_a_transaction_does_not_see_its_unfinished_writes(
    db: Database,
) -> None:
    """Reads shared the writer's connection, so a page drawn mid-transaction showed rows
    that might yet be rolled back."""
    await db.execute("CREATE TABLE t (x INTEGER)")

    async with db.transaction() as conn:
        await conn.execute("INSERT INTO t VALUES (1)")
        during = await db.fetch_value("SELECT COUNT(*) FROM t")

    assert during == 0
    assert await db.fetch_value("SELECT COUNT(*) FROM t") == 1
