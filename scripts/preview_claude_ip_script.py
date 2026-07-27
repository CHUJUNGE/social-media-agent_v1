from __future__ import annotations

import sys
from dataclasses import replace

from social_media_agent.config import Settings
from social_media_agent.llm import ModelClient


SYSTEM = (
    "你是IP漫画脚本作者。请用中文写小红书黑白简笔漫画脚本，"
    "克制、温暖、轻微幽默，角色塑造优先，不要产品广告。"
)

USER = """
请基于以下故事种子写一版9页漫画脚本，每页两个画面。

开头必须是小斗第一人称独白。不要省略任何情节：
1. 小斗留学毕业，为来上海积极投递简历。
2. 在小红书刷到一家AI初创公司的招聘。
3. 愉快面试后回国迅速入职。
4. 入职后喵总监和熊总分别介绍公司和自己。
5. 小斗主动问：“我们和咨询公司的区别是什么？”
6. 喵总监用“高定成衣”和“缝纫机”解释AI与咨询区别。
7. 小斗似懂非懂，开启“成衣制作之旅”。
8. 熊总在一旁默默观察。

角色：
- 小斗：温和内向但理解力强的新入职产品研究经理。不是懵懂新人，要有观察力和主动提问能力。
- 喵总监：理性敏锐、表达清楚的研究负责人。克制，但不是冷漠。
- 熊总：CEO，产品理想主义、思维发散，但会观察团队。

要求：
- 每页给：页标题、画面A、画面B、旁白/对白。
- 对白短，不要让画面依赖模型生成中文文字。
- 背景简洁，服务剧情。
- 结尾轻吐槽，不要硬讲道理。
- 最后给3个小红书标题。
- 不要使用emoji或特殊符号。
""".strip()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    settings = replace(
        Settings.load(),
        model_name="claude-sonnet-5",
        model_timeout_seconds=120,
    )
    client = ModelClient.from_settings(settings)
    print(client.complete_text(SYSTEM, USER, max_tokens=3500))


if __name__ == "__main__":
    main()
