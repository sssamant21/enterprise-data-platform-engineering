"""Single-event-loop cache comparison with manually gated source reads."""
import asyncio
import unittest

KEY = ("north", "A")


class Catalog:
    def __init__(self):
        self.rows = {KEY: "pump", ("south", "A"): "seal"}
        self.calls = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.fail = False

    async def load(self, key):
        self.calls += 1
        snapshot = self.rows[key]
        self.started.set()
        await asyncio.wait_for(self.release.wait(), timeout=2)
        if self.fail:
            raise ConnectionError("catalog unavailable")
        return snapshot


async def cache_aside(cache, source, key):
    if key not in cache:
        cache[key] = await source.load(key)
    return cache[key]


class Superseded(Exception):
    pass


class ReadThrough:
    def __init__(self, loader):
        self.loader = loader
        self.values = {}
        self.pending = {}
        self.tasks = set()

    def invalidate(self, key):
        self.values.pop(key, None)
        self.pending.pop(key, None)

    def finished(self, task):
        self.tasks.discard(task)
        if not task.cancelled():
            task.exception()  # Observe failures even if all callers disconnected.

    async def fill(self, key):
        task = asyncio.current_task()
        try:
            value = await self.loader(key)
            if self.pending.get(key) is not task:
                raise Superseded(key)
            self.values[key] = value
            return value
        finally:
            if self.pending.get(key) is task:
                del self.pending[key]

    async def get(self, key):
        if key in self.values:
            return self.values[key]
        if key not in self.pending:
            task = asyncio.create_task(self.fill(key))
            self.pending[key] = task
            self.tasks.add(task)
            task.add_done_callback(self.finished)
        return await asyncio.shield(self.pending[key])


class PatternTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.source = Catalog()
        self.cache = ReadThrough(self.source.load)

    async def burst(self, read):
        callers = [asyncio.create_task(read()) for _ in range(20)]
        await asyncio.wait_for(self.source.started.wait(), timeout=2)
        self.source.release.set()
        self.assertEqual(await asyncio.gather(*callers), ["pump"] * 20)

    async def test_uncoordinated_aside(self):
        entries = {}
        await self.burst(lambda: cache_aside(entries, self.source, KEY))
        self.assertEqual(self.source.calls, 20)

    async def test_shared_fill(self):
        await self.burst(lambda: self.cache.get(KEY))
        self.assertEqual(await self.cache.get(KEY), "pump")
        self.assertEqual(self.source.calls, 1)

    async def test_invalidation_during_load(self):
        old = asyncio.create_task(self.cache.get(KEY))
        await asyncio.wait_for(self.source.started.wait(), timeout=2)
        self.source.rows[KEY] = "pump kit"
        self.cache.invalidate(KEY)
        self.source.release.set()
        with self.assertRaises(Superseded):
            await old
        self.assertEqual(await self.cache.get(KEY), "pump kit")
        self.assertEqual(self.source.calls, 2)

    async def test_failed_load_and_retry(self):
        self.source.release.set()
        self.source.fail = True
        with self.assertRaises(ConnectionError):
            await self.cache.get(KEY)
        self.assertFalse(self.cache.pending)
        self.assertFalse(self.cache.values)
        self.source.fail = False
        self.assertEqual(await self.cache.get(KEY), "pump")

    async def test_cancel_one_waiter(self):
        first = asyncio.create_task(self.cache.get(KEY))
        await asyncio.wait_for(self.source.started.wait(), timeout=2)
        second = asyncio.create_task(self.cache.get(KEY))
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.source.release.set()
        self.assertEqual(await second, "pump")
        self.assertEqual(self.source.calls, 1)

    async def test_independent_tenants(self):
        self.source.release.set()
        results = await asyncio.gather(self.cache.get(KEY), self.cache.get(("south", "A")))
        self.assertEqual(results, ["pump", "seal"])
        self.assertEqual(self.source.calls, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
