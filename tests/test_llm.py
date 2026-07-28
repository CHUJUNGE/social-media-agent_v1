from __future__ import annotations

import unittest

from social_media_agent.llm import ModelClient


class _Message:
    def __init__(self, content: str) -> None:
        self.content = content


class _Choice:
    def __init__(self, content: str) -> None:
        self.message = _Message(content)


class _Response:
    def __init__(self, content: str) -> None:
        self.choices = [_Choice(content)]


class _FakeCompletions:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> _Response:
        self.calls.append(kwargs)
        return _Response(self.responses.pop(0))


class _FakeChat:
    def __init__(self, responses: list[str]) -> None:
        self.completions = _FakeCompletions(responses)


class _FakeOpenAI:
    def __init__(self, responses: list[str]) -> None:
        self.chat = _FakeChat(responses)


class ModelClientTests(unittest.TestCase):
    def test_complete_json_retries_after_empty_response(self) -> None:
        fake = _FakeOpenAI(["", '{"ok": true}'])
        client = ModelClient(client=fake, model="fake-model")  # type: ignore[arg-type]

        result = client.complete_json(
            system="Return JSON only.",
            user='{"input": "value"}',
            max_tokens=100,
        )

        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(fake.chat.completions.calls), 2)
        retry_messages = fake.chat.completions.calls[1]["messages"]
        self.assertIn("上一轮模型输出不是可解析的 JSON 对象", str(retry_messages))


if __name__ == "__main__":
    unittest.main()
