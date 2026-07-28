from __future__ import annotations

import unittest

from social_media_agent.ip_mapping import IPMapping
from social_media_agent.ip_state import validate_ip_status_machine
from social_media_agent.mapping import FeishuMapping
from social_media_agent.official_state import validate_official_status_machine


class StatusMachineTests(unittest.TestCase):
    def test_configured_official_status_machine_is_valid(self) -> None:
        mapping = FeishuMapping.load("config/feishu_mapping.example.json")
        self.assertEqual(validate_official_status_machine(mapping), [])

    def test_configured_ip_status_machine_is_valid(self) -> None:
        mapping = IPMapping.load("config/feishu_mapping_ip.json")
        self.assertEqual(validate_ip_status_machine(mapping), [])


if __name__ == "__main__":
    unittest.main()
