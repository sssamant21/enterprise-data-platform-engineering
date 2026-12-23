"""One event loop, synthetic descriptions and a manually advanced clock."""
import asyncio
import unittest


class Busy(Exception):
    pass


class Guard:
    def __init__(self, load, limit=2):
        self.load = load
        self.limit = limit
        self.now = 0
        self.entries = {}
        self.pending = {}
        self.retry_at = {}

    @staticmethod
    def observe(task):
        if not task.cancelled():
            task.exception()  # A shared fill can outlive every waiting request.

    async def refresh(self, key):
        try:
            value = await asyncio.wait_for(self.load(key), timeout=5)
            self.entries[key] = (value, self.now + 10, self.now + 15)
            self.retry_at.pop(key, None)
            return value
        except (ConnectionError, TimeoutError):
            self.retry_at[key] = self.now + 3
            raise
        finally:
            del self.pending[key]

    async def read(self, key, allow_stale=False):
        entry = self.entries.get(key)
        if entry and self.now < entry[1]:
            return entry[0], "fresh"
        try:
            if key not in self.pending:
                if self.now < self.retry_at.get(key, 0) or len(self.pending) >= self.limit:
                    raise Busy(key)
                self.pending[key] = asyncio.create_task(self.refresh(key))
                self.pending[key].add_done_callback(self.observe)
            return await asyncio.shield(self.pending[key]), "loaded"
        except (Busy, ConnectionError, TimeoutError):
            if allow_stale and entry and self.now < entry[2]:
                return entry[0], "stale"
            raise


class GuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls = []
        self.release = asyncio.Event()
        self.started = asyncio.Event()
        self.full = asyncio.Event()
        self.down = False
        self.guard = Guard(self.origin)

    async def origin(self, key):
        self.calls.append(key)
        self.started.set()
        if len(self.calls) == 2:
            self.full.set()
        await self.release.wait()
        if self.down:
            raise ConnectionError("origin offline")
        return "description " + key

    async def test_hot_key(self):
        readers = [asyncio.create_task(self.guard.read("A")) for _ in range(20)]
        await asyncio.wait_for(self.started.wait(), 5)
        self.release.set()
        results = await asyncio.gather(*readers)
        self.assertEqual(results, [("description A", "loaded")] * 20)
        self.assertEqual(self.calls, ["A"])

    async def test_full_capacity_still_accepts_joiners(self):
        tasks = [asyncio.create_task(self.guard.read(k)) for k in ("A", "B")]
        await asyncio.wait_for(self.full.wait(), 5)
        with self.assertRaises(Busy):
            await self.guard.read("C")
        tasks.append(asyncio.create_task(self.guard.read("A")))
        await asyncio.sleep(0)
        self.release.set()
        self.assertEqual(len(await asyncio.gather(*tasks)), 3)
        self.assertCountEqual(self.calls, ["A", "B"])
        self.assertEqual(await self.guard.read("C"), ("description C", "loaded"))

    async def test_cooldown_and_recovery(self):
        self.release.set()
        self.down = True
        with self.assertRaises(ConnectionError):
            await self.guard.read("A")
        self.guard.now = 2
        with self.assertRaises(Busy):
            await self.guard.read("A")
        self.assertEqual(len(self.calls), 1)
        self.down = False
        self.guard.now = 3
        self.assertEqual(await self.guard.read("A"), ("description A", "loaded"))
        self.assertFalse(self.guard.pending)

    async def test_stale_boundary(self):
        self.release.set()
        await self.guard.read("A")
        self.down = True
        self.guard.now = 9
        self.assertEqual((await self.guard.read("A"))[1], "fresh")
        self.guard.now = 10
        self.assertEqual((await self.guard.read("A", True))[1], "stale")
        with self.assertRaises(Busy):
            await self.guard.read("A")
        self.guard.now = 15
        with self.assertRaises(ConnectionError):
            await self.guard.read("A", True)

    async def test_waiter_cancellation(self):
        first = asyncio.create_task(self.guard.read("A"))
        await asyncio.wait_for(self.started.wait(), 5)
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.release.set()
        self.assertEqual(await self.guard.read("A"), ("description A", "loaded"))
        self.assertEqual(self.calls, ["A"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
