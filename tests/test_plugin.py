import asyncio
import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

from astrbot.api.message_components import Plain, Reply

spec = importlib.util.spec_from_file_location('quote_recall_test_plugin', Path(__file__).parents[1] / 'main.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FakeClient:
    def __init__(self):
        self.user = SimpleNamespace(id=9)
        self.listeners = {}
        self.deleted = []

    def add_listener(self, fn, name):
        self.listeners[name] = fn

    def remove_listener(self, fn, name):
        assert self.listeners.pop(name) is fn

    def get_channel(self, channel_id):
        return SimpleNamespace(get_partial_message=lambda msg_id: self.message(msg_id, channel_id))

    def message(self, msg_id, channel_id=2, original=None):
        async def delete():
            self.deleted.append(msg_id)
        return SimpleNamespace(id=msg_id, author=self.user, channel=SimpleNamespace(id=channel_id),
                               reference=SimpleNamespace(message_id=original), delete=delete)


class QuoteRecallTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = FakeClient()
        platform = SimpleNamespace(client=self.client, meta=lambda: SimpleNamespace(name='discord'))
        context = SimpleNamespace(platform_manager=SimpleNamespace(get_insts=lambda: [platform]))
        self.plugin = module.QuoteRecall(context, {})
        await self.plugin.initialize()

    def event(self, platform='discord', chain=None):
        raw = SimpleNamespace(author=SimpleNamespace(id=10), channel=SimpleNamespace(id=2))
        result = SimpleNamespace(chain=chain if chain is not None else [Plain('hello')])
        event = SimpleNamespace(get_platform_name=lambda: platform, get_result=lambda: result,
                                message_obj=SimpleNamespace(message_id='123', raw_message=raw), client=self.client)
        return event, result

    async def test_quote_preserves_existing_and_ignores_other_platform(self):
        event, result = self.event()
        await self.plugin.quote_result(event)
        await self.plugin.quote_result(event)
        self.assertEqual(sum(isinstance(x, Reply) for x in result.chain), 1)
        self.assertEqual(str(result.chain[0].id), '123')
        other, other_result = self.event('wecom_ai_bot')
        await self.plugin.quote_result(other)
        self.assertFalse(any(isinstance(x, Reply) for x in other_result.chain))

    async def test_discord_recall_and_late_reply(self):
        event, _ = self.event()
        await self.plugin.quote_result(event)
        await self.plugin._discord_message(self.client, self.client.message(456, original=123))
        await self.plugin._discord_deleted(self.client, SimpleNamespace(channel_id=2, message_id=123))
        await self.plugin._discord_message(self.client, self.client.message(457, original=123))
        self.assertEqual(self.client.deleted, [456, 457])
        await self.plugin.terminate()
        self.assertFalse(self.client.listeners)

    async def test_unknown_message_never_deleted(self):
        await self.plugin._discord_deleted(self.client, SimpleNamespace(channel_id=2, message_id=123))
        await self.plugin._discord_message(self.client, self.client.message(456, original=123))
        self.assertEqual(self.client.deleted, [])


if __name__ == '__main__':
    unittest.main()
