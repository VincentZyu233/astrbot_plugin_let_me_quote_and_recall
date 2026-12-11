import asyncio
import time
from collections import OrderedDict

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Reply
from astrbot.api.star import Context, Star, register


@register('astrbot_plugin_let_me_quote_and_recall', 'VincentZyu', '为回复添加引用并在支持的平台联动撤回', '0.1.1')
class QuoteRecall(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.entries = OrderedDict()
        self.clients = {}
        self.lock = asyncio.Lock()

    def _prune(self):
        now = time.monotonic()
        ttl = max(10, min(int(self.config.get('ttl_seconds', 300)), 86400))
        limit = max(1, min(int(self.config.get('max_entries', 1000)), 10000))
        for key, value in list(self.entries.items()):
            if now - value['time'] > ttl:
                self.entries.pop(key, None)
        while len(self.entries) > limit:
            self.entries.popitem(last=False)

    async def initialize(self):
        self._attach_clients()

    @filter.on_platform_loaded()
    async def attach_on_load(self):
        self._attach_clients()

    @filter.on_astrbot_loaded()
    async def attach_on_start(self):
        self._attach_clients()

    def _attach_clients(self):
        for platform in self.context.platform_manager.get_insts():
            if platform.meta().name != 'discord':
                continue
            client = getattr(platform, 'client', None)
            if client is None or client in self.clients:
                continue

            async def on_message(message, client=client):
                await self._discord_message(client, message)

            async def on_raw_message_delete(payload, client=client):
                await self._discord_deleted(client, payload)

            client.add_listener(on_message, 'on_message')
            client.add_listener(on_raw_message_delete, 'on_raw_message_delete')
            self.clients[client] = (on_message, on_raw_message_delete)

    @filter.on_decorating_result()
    async def quote_result(self, event: AstrMessageEvent):
        if not self.config.get('enable_quote', True):
            return
        platform = event.get_platform_name()
        if platform not in ('discord', 'qq_official'):
            return
        result = event.get_result()
        message_id = str(getattr(event.message_obj, 'message_id', '') or '')
        if not result or not result.chain or not message_id:
            return
        if any(isinstance(item, Reply) for item in result.chain):
            return
        if platform == 'discord':
            raw = getattr(event.message_obj, 'raw_message', None)
            # Discord interactions are not message IDs and cannot be referenced.
            if not getattr(raw, 'author', None) or not getattr(raw, 'channel', None):
                return
            client = getattr(event, 'client', None)
            if not client:
                return
            key = (client, str(raw.channel.id), message_id)
            async with self.lock:
                self.entries.setdefault(key, {'time': time.monotonic(), 'deleted': False, 'replies': set()})
                self.entries.move_to_end(key)
                self._prune()
        result.chain.insert(0, Reply(id=message_id))

    async def _discord_message(self, client, message):
        if not self.config.get('auto_recall', True) or not getattr(client, 'user', None):
            return
        if getattr(getattr(message, 'author', None), 'id', None) != client.user.id:
            return
        reference = getattr(message, 'reference', None)
        original = getattr(reference, 'message_id', None)
        channel = getattr(message, 'channel', None)
        if not original or not channel:
            return
        key = (client, str(channel.id), str(original))
        async with self.lock:
            self._prune()
            entry = self.entries.get(key)
            if entry is None:
                return
            deleted = entry['deleted']
            if not deleted:
                entry['replies'].add(int(message.id))
        if deleted:
            await self._delete_message(message)

    async def _discord_deleted(self, client, payload):
        if not self.config.get('auto_recall', True):
            return
        key = (client, str(payload.channel_id), str(payload.message_id))
        async with self.lock:
            self._prune()
            entry = self.entries.get(key)
            if entry is None or entry['deleted']:
                return
            entry['deleted'] = True
            reply_ids = list(entry['replies'])
            entry['replies'].clear()
        if not reply_ids:
            return
        channel = client.get_channel(payload.channel_id)
        if channel is None:
            try:
                channel = await client.fetch_channel(payload.channel_id)
            except Exception:
                logger.warning('[quote-recall] Discord channel unavailable')
                return
        for reply_id in reply_ids:
            try:
                message = channel.get_partial_message(reply_id)
            except (AttributeError, TypeError):
                logger.warning('[quote-recall] Discord channel does not support message deletion')
                return
            await self._delete_message(message)

    async def _delete_message(self, message):
        try:
            await message.delete()
        except Exception as exc:
            logger.warning('[quote-recall] Discord reply deletion failed: %s', type(exc).__name__)

    async def terminate(self):
        for client, (on_message, on_delete) in self.clients.items():
            client.remove_listener(on_message, 'on_message')
            client.remove_listener(on_delete, 'on_raw_message_delete')
        self.clients.clear()
        self.entries.clear()
