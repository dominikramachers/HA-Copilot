"""Warten auf die Person zählt nicht zum Zeitlimit der Antwort."""
import asyncio

from app.main import Run


def test_waiting_does_not_count_against_the_time_limit():
    async def scenario() -> str:
        run = Run.__new__(Run)
        run.waiting, run.limit, run._left = 0, None, None
        async with asyncio.timeout(0.2) as run.limit:
            with run.paused():
                with run.paused():  # zwei Rückfragen gleichzeitig
                    await asyncio.sleep(0.3)
                assert run.limit.when() is None
                await asyncio.sleep(0.1)
            assert run.limit.when() is not None and run.waiting == 0
        return "ok"

    assert asyncio.run(scenario()) == "ok"
