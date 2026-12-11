# AstrBot 自动引用与联动撤回

参考 [Koishi let-me-quote-and-recall](https://github.com/VincentZyuApps/koishi-plugin-let-me-quote-and-recall)，为 AstrBot 的普通指令和非流式 LLM 结果添加引用，已有引用时不重复添加。插件通过 `on_decorating_result` 处理消息，不覆盖主动推送、插件直接调用 `event.send` 或流式发送。

| 平台 | 自动引用 | 关联撤回 |
| --- | --- | --- |
| QQ 官方 | 尽力引用，需平台提供有效引用标识，部分媒体有限制 | 群聊未发现用户撤回事件，无法自动联动 |
| Discord | 普通消息回复 | 原消息删除时撤回已观察到的机器人回复 |
| 其他 | 暂不支持 | 暂不支持 |

Discord 映射仅保存在内存，默认保留 300 秒、最多 1000 个原消息；重启失效。只处理本插件追踪的原消息与机器人引用回复，不扫描历史消息。Discord 斜杠交互、流式输出及未引用的直接发送无法关联。平台权限、事件投递和删除失败可能影响效果。

QQ 官方提供[群消息撤回接口](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/send-receive/reset.html)，允许机器人撤回自己发送的两分钟内消息。但官方群聊事件列表未列出群成员撤回消息的通知，因此当前无法根据用户撤回自动触发该接口；频道的 `MESSAGE_DELETE` 不是群聊撤回通知。

## 效果预览

QQ 群聊中，机器人回复会引用触发消息；原消息撤回后，机器人的回复仍会保留。

![QQ 群聊引用回复预览](preview/preview.qq.png)

## 配置

在 AstrBot 插件设置中可调整 `enable_quote`、`auto_recall`、`ttl_seconds`、`max_entries`。支持 AstrBot 4.30.x；请在测试群验证平台行为。
