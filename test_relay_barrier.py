import asyncio
import unittest
from evaluation.relay_barrier import require, wait_for_ready


class BarrierTests(unittest.IsolatedAsyncioTestCase):
    async def test_valid_clients(self):
        ready, release = asyncio.Queue(), asyncio.Event()
        async def client(index):
            ready.put_nowait(index)
            await release.wait()
        tasks = [asyncio.create_task(client(i)) for i in range(3)]
        try:
            await asyncio.wait_for(wait_for_ready(tasks, ready), 1)
        finally:
            release.set()
            await asyncio.gather(*tasks)

    async def test_early_failure(self):
        async def client():
            raise ValueError('synthetic failure')
        task = asyncio.create_task(client())
        try:
            with self.assertRaisesRegex(RuntimeError, 'ended before'):
                await asyncio.wait_for(wait_for_ready([task], asyncio.Queue()), 1)
        finally:
            await asyncio.gather(task, return_exceptions=True)

    async def test_duplicate_readiness(self):
        await self.invalid_indices([0, 0], 'duplicate')

    async def test_out_of_range_readiness(self):
        await self.invalid_indices([0, 2], 'invalid')

    async def test_boolean_readiness(self):
        await self.invalid_indices([0, True], 'invalid')

    async def invalid_indices(self, indices, message):
        ready, release = asyncio.Queue(), asyncio.Event()
        for index in indices:
            ready.put_nowait(index)
        tasks = [asyncio.create_task(release.wait()) for _ in indices]
        try:
            with self.assertRaisesRegex(RuntimeError, message):
                await asyncio.wait_for(wait_for_ready(tasks, ready), 1)
        finally:
            release.set()
            await asyncio.gather(*tasks)

    def test_explicit_check(self):
        require(True, 'unused')
        with self.assertRaisesRegex(RuntimeError, 'fixture failed'):
            require(False, 'fixture failed')


if __name__ == '__main__':
    unittest.main()
