from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from social_media_agent.site_packages import ensure_user_site

ensure_user_site()

from social_media_agent.config import CompanyProfile, Settings
from social_media_agent.integrations.feishu import (
    FeishuApiError,
    FeishuAuthClient,
    FeishuBaseClient,
)
from social_media_agent.ip_mapping import IPMapping
from social_media_agent.image_generation import ImageGenerationError, generate_ip_page_images
from social_media_agent.ip_orchestrator import (
    plan_ip_script_pipeline,
    run_ip_script_pipeline_next,
)
from social_media_agent.ip_state import format_ip_status_machine, validate_ip_status_machine
from social_media_agent.ip_workflow import (
    build_ip_feishu_client,
    create_ip_comic_brief,
    create_ip_comic_script,
    create_ip_story_seeds,
    create_ip_xhs_packaging,
    dialogue_from_full_script,
    make_ip_skill_runner,
    scan_ip_story_materials,
    scan_ip_story_seeds,
    sync_ip_script_dialogue_from_full_script,
)
from social_media_agent.mapping import FeishuMapping
from social_media_agent.llm import ModelClient
from social_media_agent.llm import test_model_connection
from social_media_agent.official_orchestrator import (
    plan_official_material_next,
    plan_official_topic_next,
    run_official_material_next,
    run_official_topic_next,
)
from social_media_agent.official_state import (
    format_official_status_machine,
    validate_official_status_machine,
)
from social_media_agent.scout import scout_materials_to_feishu
from social_media_agent.skill_runner import SkillRunner
from social_media_agent.task_log import ensure_task_log_table, task_log_store
from social_media_agent.workflow import (
    backfill_material_topic_generation_status,
    build_feishu_client,
    create_candidate_topic_from_material,
    parse_material_to_feishu,
    run_topic,
    scan_parsed_materials,
    scan_parsed_materials_pending_adoption,
    scan_confirmed_topics,
    scan_pending_materials,
    write_topic_to_feishu,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="social-media-agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_base = subparsers.add_parser(
        "inspect-base", help="Inspect the configured Feishu Base schema."
    )
    inspect_base.add_argument(
        "--output",
        default="data/feishu_schema/latest.json",
        help="Path for the schema snapshot JSON.",
    )
    inspect_base.add_argument(
        "--no-views",
        action="store_true",
        help="Skip listing views for each table.",
    )

    scan = subparsers.add_parser(
        "scan", help="List Feishu topics whose status is confirmed for production."
    )
    scan.add_argument("--limit", type=int, default=10)
    scan.add_argument(
        "--all",
        action="store_true",
        help="List all topic records instead of only confirmed topics.",
    )
    scan.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    run_topic_parser = subparsers.add_parser(
        "run-topic", help="Generate a local Canva Excel file for one topic record."
    )
    run_topic_parser.add_argument("--topic-record-id", required=True)
    run_topic_parser.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    run_scan = subparsers.add_parser(
        "run-scan", help="Generate local Canva Excel files for confirmed topics."
    )
    run_scan.add_argument("--limit", type=int, default=10)
    run_scan.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    write_topic = subparsers.add_parser(
        "write-topic", help="Write one confirmed topic into Feishu Canva export table."
    )
    write_topic.add_argument("--topic-record-id", required=True)
    write_topic.add_argument(
        "--next-status",
        default=None,
        help="Status to write back to the topic. Defaults to mapping pending_canva.",
    )
    write_topic.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be written without modifying Feishu.",
    )
    write_topic.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    write_scan = subparsers.add_parser(
        "write-scan", help="Write all confirmed topics into Feishu Canva export table."
    )
    write_scan.add_argument("--limit", type=int, default=10)
    write_scan.add_argument(
        "--next-status",
        default=None,
        help="Status to write back to each topic. Defaults to mapping pending_canva.",
    )
    write_scan.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview records without modifying Feishu.",
    )
    write_scan.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    scan_materials = subparsers.add_parser(
        "scan-materials", help="List materials by parse status."
    )
    scan_materials.add_argument(
        "--status",
        choices=["pending", "parsed", "pending-adoption"],
        default="pending",
    )
    scan_materials.add_argument("--limit", type=int, default=10)
    scan_materials.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    show_material = subparsers.add_parser(
        "show-material", help="Show one material summary and field lengths."
    )
    show_material.add_argument("--material-record-id", required=True)
    show_material.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    parse_material = subparsers.add_parser(
        "parse-material", help="Parse one material and write parsed fields to Feishu."
    )
    parse_material.add_argument("--material-record-id", required=True)
    parse_material.add_argument("--dry-run", action="store_true")
    parse_material.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    parse_materials = subparsers.add_parser(
        "parse-materials", help="Parse pending materials and write results to Feishu."
    )
    parse_materials.add_argument("--limit", type=int, default=10)
    parse_materials.add_argument("--dry-run", action="store_true")
    parse_materials.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    create_candidates = subparsers.add_parser(
        "create-candidates", help="Create candidate topics from parsed materials."
    )
    create_candidates.add_argument("--limit", type=int, default=10)
    create_candidates.add_argument("--dry-run", action="store_true")
    create_candidates.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    setup_scout_schema = subparsers.add_parser(
        "setup-scout-schema",
        help="Create missing Feishu material fields needed by material scouting.",
    )
    setup_scout_schema.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    setup_task_log_schema = subparsers.add_parser(
        "setup-task-log-schema",
        help="Create the Feishu Agent task log table and update the mapping JSON.",
    )
    setup_task_log_schema.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON to update.",
    )

    backfill_topic_status = subparsers.add_parser(
        "backfill-topic-generation-status",
        help="Mark materials that already have linked topics as topic generated.",
    )
    backfill_topic_status.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    scout_materials = subparsers.add_parser(
        "scout-materials",
        help="Use material-scout agent to create external discovered materials in Feishu.",
    )
    scout_materials.add_argument(
        "--brief",
        default=None,
        help="Optional temporary steering direction. If omitted, company profile is used.",
    )
    scout_materials.add_argument("--limit", type=int, default=3)
    scout_materials.add_argument(
        "--queries",
        type=int,
        default=3,
        help="Number of search briefs to generate from company profile.",
    )
    scout_materials.add_argument(
        "--profile",
        default="config/company_profile.json",
        help="Path to company profile JSON for proactive scouting.",
    )
    scout_materials.add_argument(
        "--source",
        choices=["last30days"],
        default="last30days",
        help="External discovery source adapter.",
    )
    scout_materials.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    run_pipeline = subparsers.add_parser(
        "run-pipeline",
        help="Run the Feishu workflow once: parse materials, optionally scout, create candidates, and write confirmed topics.",
    )
    run_pipeline.add_argument(
        "--parse-limit",
        type=int,
        default=10,
        help="Maximum pending materials to parse.",
    )
    run_pipeline.add_argument(
        "--candidate-limit",
        type=int,
        default=10,
        help="Maximum parsed/adopted materials to convert into candidate topics.",
    )
    run_pipeline.add_argument(
        "--write-limit",
        type=int,
        default=10,
        help="Maximum confirmed topics to write to Canva export tables.",
    )
    run_pipeline.add_argument(
        "--with-scout",
        action="store_true",
        help="Also run proactive external material scouting.",
    )
    run_pipeline.add_argument(
        "--scout-limit",
        type=int,
        default=3,
        help="Maximum external scouted materials to create when --with-scout is set.",
    )
    run_pipeline.add_argument(
        "--scout-queries",
        type=int,
        default=3,
        help="Number of external search briefs to run when --with-scout is set.",
    )
    run_pipeline.add_argument(
        "--profile",
        default="config/company_profile.json",
        help="Path to company profile JSON for proactive scouting.",
    )
    run_pipeline.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    schedule_scout = subparsers.add_parser(
        "schedule-scout",
        help="Run proactive material scouting once per day on a long-running schedule.",
    )
    schedule_scout.add_argument(
        "--time",
        default="09:00",
        help="Daily local run time in HH:MM, default 09:00.",
    )
    schedule_scout.add_argument(
        "--limit",
        type=int,
        default=8,
        help="Materials to create per daily scout run. Must be between 5 and 10.",
    )
    schedule_scout.add_argument(
        "--queries",
        type=int,
        default=3,
        help="Number of search briefs to run per daily scout.",
    )
    schedule_scout.add_argument(
        "--run-on-start",
        action="store_true",
        help="Run once immediately, then continue daily schedule.",
    )
    schedule_scout.add_argument(
        "--once",
        action="store_true",
        help="Run one scheduled scout cycle immediately and exit.",
    )
    schedule_scout.add_argument(
        "--running-lock-minutes",
        type=int,
        default=180,
        help="Treat same-day running task logs as active for this many minutes.",
    )
    schedule_scout.add_argument(
        "--profile",
        default="config/company_profile.json",
        help="Path to company profile JSON for proactive scouting.",
    )
    schedule_scout.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to Feishu field mapping JSON.",
    )

    ip_scan_materials = subparsers.add_parser(
        "ip-scan-materials",
        help="List IP story materials waiting for story seed generation.",
    )
    ip_scan_materials.add_argument("--limit", type=int, default=10)
    ip_scan_materials.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_seed = subparsers.add_parser(
        "ip-seed",
        help="Generate IP story seeds from one story material and write them to Feishu.",
    )
    ip_seed.add_argument("--material-record-id", required=True)
    ip_seed.add_argument("--dry-run", action="store_true")
    ip_seed.add_argument(
        "--update-seed-record-id",
        default=None,
        help="Update an existing story seed record instead of creating a new one.",
    )
    ip_seed.add_argument(
        "--verbose",
        action="store_true",
        help="When used with --dry-run, print the Feishu row preview JSON.",
    )
    ip_seed.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_scan_seeds = subparsers.add_parser(
        "ip-scan-seeds",
        help="List IP story seeds ready for comic script generation.",
    )
    ip_scan_seeds.add_argument("--limit", type=int, default=10)
    ip_scan_seeds.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_script = subparsers.add_parser(
        "ip-script",
        help="Generate an IP comic script from one story seed and write it to Feishu.",
    )
    ip_script.add_argument("--seed-record-id", required=True)
    ip_script.add_argument("--dry-run", action="store_true")
    ip_script.add_argument(
        "--verbose",
        action="store_true",
        help="When used with --dry-run, print the Feishu row preview JSON.",
    )
    ip_script.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_sync_dialogue = subparsers.add_parser(
        "ip-sync-dialogue",
        help="Sync IP script dialogue JSON from the human-readable full script field.",
    )
    ip_sync_dialogue.add_argument("--script-record-id", required=True)
    ip_sync_dialogue.add_argument("--dry-run", action="store_true")
    ip_sync_dialogue.add_argument(
        "--verbose",
        action="store_true",
        help="Print the generated dialogue JSON.",
    )
    ip_sync_dialogue.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_brief = subparsers.add_parser(
        "ip-brief",
        help="Generate IP comic page briefs from one script and write them to Feishu.",
    )
    ip_brief.add_argument("--script-record-id", required=True)
    ip_brief.add_argument("--dry-run", action="store_true")
    ip_brief.add_argument(
        "--force",
        action="store_true",
        help="Regenerate the brief from the current skill and refresh existing page records.",
    )
    ip_brief.add_argument(
        "--verbose",
        action="store_true",
        help="When used with --dry-run, print the Feishu row preview JSON.",
    )
    ip_brief.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_generate_images = subparsers.add_parser(
        "ip-generate-images",
        help="Generate comic panel images for one IP comic page.",
    )
    ip_generate_images.add_argument("--page-record-id", default=None)
    ip_generate_images.add_argument("--script-record-id", default=None)
    ip_generate_images.add_argument("--page-number", type=int, default=None)
    ip_generate_images.add_argument("--panel", type=int, choices=[1, 2], default=None)
    ip_generate_images.add_argument("--force", action="store_true")
    ip_generate_images.add_argument("--dry-run", action="store_true")
    ip_generate_images.add_argument(
        "--upload-to-feishu",
        action="store_true",
        help="Upload generated panel images to Feishu attachment fields. Requires panel image fields to be Attachment type.",
    )
    ip_generate_images.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_package = subparsers.add_parser(
        "ip-package",
        help="Generate Xiaohongshu packaging copy for one IP comic script.",
    )
    ip_package.add_argument("--script-record-id", required=True)
    ip_package.add_argument("--dry-run", action="store_true")
    ip_package.add_argument(
        "--include-unready",
        action="store_true",
        help="Use all comic pages for the script instead of only ready_for_publish pages.",
    )
    ip_package.add_argument(
        "--verbose",
        action="store_true",
        help="When used with --dry-run, print the Feishu row preview JSON.",
    )
    ip_package.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_status_machine = subparsers.add_parser(
        "ip-status-machine",
        help="Print and validate the IP workflow status machine.",
    )
    ip_status_machine.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    ip_next = subparsers.add_parser(
        "ip-next",
        help="Plan or execute the next IP pipeline step for one script.",
    )
    ip_next.add_argument("--script-record-id", required=True)
    ip_next.add_argument(
        "--execute",
        action="store_true",
        help="Execute the next step. Without this flag, only prints the plan.",
    )
    ip_next.add_argument(
        "--upload-to-feishu",
        action="store_true",
        help="When executing image generation, upload generated images to Feishu.",
    )
    ip_next.add_argument(
        "--mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    official_status_machine = subparsers.add_parser(
        "official-status-machine",
        help="Print and validate the official-account workflow status machine.",
    )
    official_status_machine.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to official-account Feishu field mapping JSON.",
    )

    official_next = subparsers.add_parser(
        "official-next",
        help="Plan or execute the next official-account pipeline step.",
    )
    official_target = official_next.add_mutually_exclusive_group(required=True)
    official_target.add_argument("--material-record-id")
    official_target.add_argument("--topic-record-id")
    official_next.add_argument(
        "--execute",
        action="store_true",
        help="Execute the next step. Without this flag, only prints the plan.",
    )
    official_next.add_argument(
        "--mapping",
        default="config/feishu_mapping.example.json",
        help="Path to official-account Feishu field mapping JSON.",
    )

    next_batch = subparsers.add_parser(
        "next-batch",
        help="Plan or execute one bounded batch across official-account and IP workflows.",
    )
    next_batch.add_argument(
        "--scope",
        choices=["all", "official", "ip"],
        default="all",
        help="Workflow scope to scan.",
    )
    next_batch.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum executable actions to plan or run.",
    )
    next_batch.add_argument(
        "--execute",
        action="store_true",
        help="Execute planned actions. Without this flag, only prints the plan.",
    )
    next_batch.add_argument(
        "--upload-to-feishu",
        action="store_true",
        help="When executing IP image generation, upload generated images to Feishu.",
    )
    next_batch.add_argument(
        "--official-mapping",
        default="config/feishu_mapping.example.json",
        help="Path to official-account Feishu field mapping JSON.",
    )
    next_batch.add_argument(
        "--ip-mapping",
        default="config/feishu_mapping_ip.json",
        help="Path to IP Feishu field mapping JSON.",
    )

    subparsers.add_parser(
        "test-model", help="Test the configured OpenAI-compatible model API."
    )

    args = parser.parse_args(argv)
    if args.command == "inspect-base":
        return _inspect_base(args)
    if args.command == "scan":
        return _scan(args)
    if args.command == "run-topic":
        return _run_topic(args)
    if args.command == "run-scan":
        return _run_scan(args)
    if args.command == "write-topic":
        return _write_topic(args)
    if args.command == "write-scan":
        return _write_scan(args)
    if args.command == "scan-materials":
        return _scan_materials(args)
    if args.command == "show-material":
        return _show_material(args)
    if args.command == "parse-material":
        return _parse_material(args)
    if args.command == "parse-materials":
        return _parse_materials(args)
    if args.command == "create-candidates":
        return _create_candidates(args)
    if args.command == "test-model":
        return _test_model(args)
    if args.command == "setup-scout-schema":
        return _setup_scout_schema(args)
    if args.command == "setup-task-log-schema":
        return _setup_task_log_schema(args)
    if args.command == "backfill-topic-generation-status":
        return _backfill_topic_generation_status(args)
    if args.command == "scout-materials":
        return _scout_materials(args)
    if args.command == "run-pipeline":
        return _run_pipeline(args)
    if args.command == "schedule-scout":
        return _schedule_scout(args)
    if args.command == "ip-scan-materials":
        return _ip_scan_materials(args)
    if args.command == "ip-seed":
        return _ip_seed(args)
    if args.command == "ip-scan-seeds":
        return _ip_scan_seeds(args)
    if args.command == "ip-script":
        return _ip_script(args)
    if args.command == "ip-sync-dialogue":
        return _ip_sync_dialogue(args)
    if args.command == "ip-brief":
        return _ip_brief(args)
    if args.command == "ip-generate-images":
        return _ip_generate_images(args)
    if args.command == "ip-package":
        return _ip_package(args)
    if args.command == "ip-status-machine":
        return _ip_status_machine(args)
    if args.command == "ip-next":
        return _ip_next(args)
    if args.command == "official-status-machine":
        return _official_status_machine(args)
    if args.command == "official-next":
        return _official_next(args)
    if args.command == "next-batch":
        return _next_batch(args)

    parser.error(f"Unknown command: {args.command}")
    return 2


def _ip_scan_materials(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        materials = scan_ip_story_materials(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    fields = mapping.story_materials.fields
    print(f"Found {len(materials)} IP story material(s) waiting for seed generation.")
    for material in materials:
        material_fields = material.get("fields", {})
        print(
            f"- {material.get('record_id')}: "
            f"{_field_for_display(material_fields.get(fields['material_id']))} "
            f"[characters={_field_for_display(material_fields.get(fields['target_characters']))}; "
            f"scene={_field_for_display(material_fields.get(fields['setting_notes']))}]"
        )
    return 0


def _ip_seed(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        if not args.dry_run:
            settings.require_model()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        skill_runner = make_ip_skill_runner(settings)
        result = create_ip_story_seeds(
            client=client,
            mapping=mapping,
            material_record_id=args.material_record_id,
            skill_runner=skill_runner,
            dry_run=args.dry_run,
            update_seed_record_id=args.update_seed_record_id,
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    action = "Prepared" if args.dry_run else "Created"
    print(
        f"{action} {len(result.seed_ids)} story seed(s) "
        f"for material {result.material_record_id}."
    )
    for seed_id in result.seed_ids:
        print(f"- {seed_id}")
    if args.dry_run and args.verbose and result.preview:
        print(json.dumps(result.preview, ensure_ascii=False, indent=2))
    return 0


def _ip_scan_seeds(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        seeds = scan_ip_story_seeds(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    fields = mapping.story_seeds.fields
    print(f"Found {len(seeds)} IP story seed(s) ready for script generation.")
    for seed in seeds:
        seed_fields = seed.get("fields", {})
        print(
            f"- {seed.get('record_id')}: "
            f"{_field_for_display(seed_fields.get(fields['seed_title']))} "
            f"[core={_field_for_display(seed_fields.get(fields['core_character']))}; "
            f"structure={_field_for_display(seed_fields.get(fields['primary_structure']))}]"
        )
    return 0


def _ip_script(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        skill_runner = make_ip_skill_runner(settings)
        result = create_ip_comic_script(
            client=client,
            mapping=mapping,
            seed_record_id=args.seed_record_id,
            skill_runner=skill_runner,
            dry_run=args.dry_run,
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    action = "Prepared" if args.dry_run else "Created"
    print(
        f"{action} {len(result.script_ids)} comic script(s) "
        f"for seed {result.seed_record_id}."
    )
    for script_id in result.script_ids:
        print(f"- {script_id}")
    if args.dry_run and args.verbose and result.preview:
        print(json.dumps(result.preview, ensure_ascii=False, indent=2))
    return 0


def _ip_sync_dialogue(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        record = client.get_record(mapping.scripts.table_id, args.script_record_id)
        if args.dry_run:
            full_script = _field_for_display(
                record.get("fields", {}).get(mapping.scripts.fields["full_script"])
            )
            dialogue = dialogue_from_full_script(full_script)
        else:
            dialogue = sync_ip_script_dialogue_from_full_script(
                client, mapping, args.script_record_id, record
            )
        if not dialogue:
            raise ValueError("No dialogue lines found in the full script field.")
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    action = "Prepared" if args.dry_run else "Updated"
    print(f"{action} dialogue JSON for script {args.script_record_id}.")
    print(f"- dialogue_items={len(dialogue)}")
    if args.verbose:
        print(json.dumps(dialogue, ensure_ascii=False, indent=2))
    return 0


def _ip_brief(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        skill_runner = make_ip_skill_runner(settings)
        result = create_ip_comic_brief(
            client=client,
            mapping=mapping,
            script_record_id=args.script_record_id,
            skill_runner=skill_runner,
            dry_run=args.dry_run,
            force=args.force,
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    action = "Prepared" if args.dry_run else ("Refreshed" if args.force else "Created")
    print(
        f"{action} {len(result.page_ids)} comic page brief(s) "
        f"for script {result.script_record_id}."
    )
    for page_id in result.page_ids:
        print(f"- {page_id}")
    if args.dry_run and args.verbose and result.preview:
        print(json.dumps(result.preview, ensure_ascii=False, indent=2))
    return 0


def _ip_generate_images(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        settings.require_image_generation()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        page_record_ids = _resolve_ip_page_record_ids(
            client=client,
            mapping=mapping,
            page_record_id=args.page_record_id,
            script_record_id=args.script_record_id,
            page_number=args.page_number,
        )
        if not page_record_ids:
            raise ValueError(
                "Provide --page-record-id, or provide --script-record-id with optional --page-number."
            )
        results = [
            generate_ip_page_images(
                client=client,
                mapping=mapping,
                settings=settings,
                page_record_id=page_record_id,
                panel=args.panel,
                dry_run=args.dry_run,
                force=args.force,
                upload_to_feishu=args.upload_to_feishu,
            )
            for page_record_id in page_record_ids
        ]
    except (ValueError, FeishuApiError, ImageGenerationError) as exc:
        print(f"Error: {exc}")
        return 1

    action = "Prepared" if args.dry_run else "Generated"
    total = sum(len(result.generated) for result in results)
    print(f"{action} {total} image(s) for {len(results)} page record(s).")
    for result in results:
        print(f"Page {result.page_id}:")
        for generated in result.generated:
            label = "page" if generated.kind == "page" else f"panel {generated.panel_number}"
            print(f"- {label}: {generated.output_path}")
            if args.dry_run:
                print(json.dumps(generated.response_summary, ensure_ascii=False, indent=2))
    return 0


def _ip_package(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = IPMapping.load(args.mapping)
        client = build_ip_feishu_client(settings, mapping)
        skill_runner = make_ip_skill_runner(settings)
        result = create_ip_xhs_packaging(
            client=client,
            mapping=mapping,
            script_record_id=args.script_record_id,
            skill_runner=skill_runner,
            dry_run=args.dry_run,
            require_ready_pages=not args.include_unready,
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    action = "Prepared" if args.dry_run else "Created/updated"
    print(
        f"{action} {len(result.publish_ids)} XHS publishing record(s) "
        f"for script {result.script_record_id}."
    )
    for publish_id in result.publish_ids:
        print(f"- {publish_id}")
    if args.dry_run and args.verbose and result.preview:
        print(json.dumps(result.preview, ensure_ascii=False, indent=2))
    return 0


def _resolve_ip_page_record_ids(
    client: FeishuBaseClient,
    mapping: IPMapping,
    page_record_id: str | None,
    script_record_id: str | None,
    page_number: int | None,
) -> list[str]:
    if page_record_id:
        return [page_record_id]
    if not script_record_id:
        return []
    matches: list[tuple[int, str]] = []
    for record in client.list_records(mapping.comic_panels.table_id):
        fields = record.get("fields", {})
        if _field_for_display(fields.get(mapping.comic_panels.fields["source_script"])) != script_record_id:
            continue
        current_page = _field_for_display(fields.get(mapping.comic_panels.fields["page_number"]))
        if page_number is not None and current_page != str(page_number):
            continue
        record_id = str(record.get("record_id") or record.get("id") or "")
        if record_id:
            try:
                sort_key = int(current_page)
            except ValueError:
                sort_key = 999
            matches.append((sort_key, record_id))
    return [record_id for _, record_id in sorted(matches)]


def _ip_status_machine(args: argparse.Namespace) -> int:
    try:
        mapping = IPMapping.load(args.mapping)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    print(format_ip_status_machine(mapping))
    problems = validate_ip_status_machine(mapping)
    if problems:
        print("Status mapping problems:")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print("Status mapping OK.")
    return 0


def _ip_next(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        if args.execute:
            settings.require_model()
            if args.upload_to_feishu:
                settings.require_image_generation()
            mapping = IPMapping.load(args.mapping)
            client = build_ip_feishu_client(settings, mapping)
            result = run_ip_script_pipeline_next(
                client=client,
                mapping=mapping,
                settings=settings,
                script_record_id=args.script_record_id,
                upload_to_feishu=args.upload_to_feishu,
            )
        else:
            mapping = IPMapping.load(args.mapping)
            client = build_ip_feishu_client(settings, mapping)
            result = plan_ip_script_pipeline(
                client=client,
                mapping=mapping,
                script_record_id=args.script_record_id,
            )
    except (ValueError, FeishuApiError, ImageGenerationError) as exc:
        print(f"Error: {exc}")
        return 1

    mode = "Executed" if result.executed else "Planned"
    print(f"{mode} next IP step for script {result.script_record_id}.")
    print(f"Action: {result.action}")
    print(f"Reason: {result.reason}")
    if result.page_count:
        print(f"Pages: {result.ready_page_count}/{result.page_count} ready")
    if result.pending_image_page_ids:
        print("Pending image page records:")
        for page_record_id in result.pending_image_page_ids:
            print(f"- {page_record_id}")
    if result.result_ids:
        print("Result ids:")
        for result_id in result.result_ids:
            print(f"- {result_id}")
    return 0


def _official_status_machine(args: argparse.Namespace) -> int:
    try:
        mapping = FeishuMapping.load(args.mapping)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    print(format_official_status_machine(mapping))
    problems = validate_official_status_machine(mapping)
    if problems:
        print("Status mapping problems:")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print("Status mapping OK.")
    return 0


def _official_next(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = FeishuMapping.load(args.mapping)
        client = build_feishu_client(settings)
        if args.material_record_id:
            plan = plan_official_material_next(
                client=client,
                mapping=mapping,
                material_record_id=args.material_record_id,
            )
            if args.execute and plan.action == "create-candidates":
                settings.require_model()
            result = (
                run_official_material_next(
                    client=client,
                    mapping=mapping,
                    settings=settings,
                    material_record_id=args.material_record_id,
                )
                if args.execute
                else plan
            )
        else:
            plan = plan_official_topic_next(
                client=client,
                mapping=mapping,
                topic_record_id=args.topic_record_id,
            )
            if args.execute and plan.action == "write-topic":
                settings.require_model()
            result = (
                run_official_topic_next(
                    client=client,
                    mapping=mapping,
                    settings=settings,
                    topic_record_id=args.topic_record_id,
                )
                if args.execute
                else plan
            )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    mode = "Executed" if result.executed else "Planned"
    print(f"{mode} next official-account step for {result.target_kind} {result.record_id}.")
    print(f"Action: {result.action}")
    print(f"Reason: {result.reason}")
    if result.result_ids:
        print("Result ids:")
        for result_id in result.result_ids:
            print(f"- {result_id}")
    return 0


def _next_batch(args: argparse.Namespace) -> int:
    if args.limit < 1:
        print("Error: --limit must be at least 1.")
        return 2
    settings = Settings.load()
    plans: list[dict[str, str]] = []
    failures: list[tuple[str, str]] = []

    try:
        settings.require_feishu()
        if args.execute:
            settings.require_model()
            if args.upload_to_feishu:
                settings.require_image_generation()
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    if args.scope in {"all", "official"}:
        try:
            plans.extend(
                _collect_official_batch_plans(
                    settings=settings,
                    mapping_path=args.official_mapping,
                    limit=args.limit - len(plans),
                )
            )
        except (ValueError, FeishuApiError) as exc:
            failures.append(("official", str(exc)))

    if args.scope in {"all", "ip"} and len(plans) < args.limit:
        try:
            plans.extend(
                _collect_ip_batch_plans(
                    settings=settings,
                    mapping_path=args.ip_mapping,
                    limit=args.limit - len(plans),
                )
            )
        except (ValueError, FeishuApiError) as exc:
            failures.append(("ip", str(exc)))

    mode = "Executing" if args.execute else "Planning"
    print(f"{mode} next batch: scope={args.scope}, limit={args.limit}")
    if not plans:
        print("No executable actions found.")
        _print_failures(failures)
        return 1 if failures else 0

    if not args.execute:
        for index, plan in enumerate(plans, start=1):
            print(
                f"{index}. {plan['scope']} {plan['target_kind']} {plan['record_id']}: "
                f"{plan['action']} - {plan['reason']}"
            )
        _print_failures(failures)
        return 1 if failures else 0

    for plan in plans:
        try:
            executed = _execute_batch_plan(
                settings=settings,
                plan=plan,
                official_mapping_path=args.official_mapping,
                ip_mapping_path=args.ip_mapping,
                upload_to_feishu=args.upload_to_feishu,
            )
        except (ValueError, FeishuApiError, ImageGenerationError) as exc:
            failures.append((f"{plan['scope']}:{plan['record_id']}", str(exc)))
            continue
        result_ids = ", ".join(executed.get("result_ids", [])) or "<none>"
        print(
            f"- OK {executed['scope']} {executed['target_kind']} "
            f"{executed['record_id']}: {executed['action']}; result_ids={result_ids}"
        )

    _print_failures(failures)
    return 1 if failures else 0


def _collect_official_batch_plans(
    settings: Settings, mapping_path: str, limit: int
) -> list[dict[str, str]]:
    if limit <= 0:
        return []
    mapping = FeishuMapping.load(mapping_path)
    client = build_feishu_client(settings)
    plans: list[dict[str, str]] = []

    for record in client.list_records(mapping.materials.table_id):
        record_id = _record_id(record)
        if not record_id:
            continue
        plan = plan_official_material_next(client, mapping, record_id)
        if plan.action == "wait":
            continue
        plans.append(_official_plan_dict(plan))
        if len(plans) >= limit:
            return plans

    for record in client.list_records(mapping.topics.table_id):
        record_id = _record_id(record)
        if not record_id:
            continue
        plan = plan_official_topic_next(client, mapping, record_id)
        if plan.action == "wait":
            continue
        plans.append(_official_plan_dict(plan))
        if len(plans) >= limit:
            return plans

    return plans


def _collect_ip_batch_plans(
    settings: Settings, mapping_path: str, limit: int
) -> list[dict[str, str]]:
    if limit <= 0:
        return []
    mapping = IPMapping.load(mapping_path)
    client = build_ip_feishu_client(settings, mapping)
    plans: list[dict[str, str]] = []

    for record in scan_ip_story_materials(client, mapping, limit=limit):
        record_id = _record_id(record)
        if not record_id:
            continue
        plans.append(
            {
                "scope": "ip",
                "target_kind": "material",
                "record_id": record_id,
                "action": "seed",
                "reason": "Story material is waiting for seed generation.",
            }
        )
        if len(plans) >= limit:
            return plans

    remaining = limit - len(plans)
    for record in scan_ip_story_seeds(client, mapping, limit=remaining):
        record_id = _record_id(record)
        if not record_id:
            continue
        plans.append(
            {
                "scope": "ip",
                "target_kind": "seed",
                "record_id": record_id,
                "action": "script",
                "reason": "Story seed is confirmed for script generation.",
            }
        )
        if len(plans) >= limit:
            return plans

    for record in client.list_records(mapping.scripts.table_id):
        record_id = _record_id(record)
        if not record_id:
            continue
        plan = plan_ip_script_pipeline(client, mapping, record_id)
        if plan.action == "wait":
            continue
        plans.append(
            {
                "scope": "ip",
                "target_kind": "script",
                "record_id": record_id,
                "action": plan.action,
                "reason": plan.reason,
            }
        )
        if len(plans) >= limit:
            return plans

    return plans


def _execute_batch_plan(
    settings: Settings,
    plan: dict[str, str],
    official_mapping_path: str,
    ip_mapping_path: str,
    upload_to_feishu: bool,
) -> dict[str, Any]:
    if plan["scope"] == "official":
        mapping = FeishuMapping.load(official_mapping_path)
        client = build_feishu_client(settings)
        if plan["target_kind"] == "material":
            result = run_official_material_next(
                client=client,
                mapping=mapping,
                settings=settings,
                material_record_id=plan["record_id"],
            )
        else:
            result = run_official_topic_next(
                client=client,
                mapping=mapping,
                settings=settings,
                topic_record_id=plan["record_id"],
            )
        return {**plan, "result_ids": list(result.result_ids)}

    mapping = IPMapping.load(ip_mapping_path)
    client = build_ip_feishu_client(settings, mapping)
    skill_runner = make_ip_skill_runner(settings)
    if plan["target_kind"] == "material":
        result = create_ip_story_seeds(
            client=client,
            mapping=mapping,
            material_record_id=plan["record_id"],
            skill_runner=skill_runner,
        )
        return {**plan, "result_ids": result.seed_ids}
    if plan["target_kind"] == "seed":
        result = create_ip_comic_script(
            client=client,
            mapping=mapping,
            seed_record_id=plan["record_id"],
            skill_runner=skill_runner,
        )
        return {**plan, "result_ids": result.script_ids}

    result = run_ip_script_pipeline_next(
        client=client,
        mapping=mapping,
        settings=settings,
        script_record_id=plan["record_id"],
        upload_to_feishu=upload_to_feishu,
    )
    return {**plan, "result_ids": list(result.result_ids)}


def _official_plan_dict(plan: Any) -> dict[str, str]:
    return {
        "scope": "official",
        "target_kind": str(plan.target_kind),
        "record_id": str(plan.record_id),
        "action": str(plan.action),
        "reason": str(plan.reason),
    }


def _inspect_base(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
    except ValueError as exc:
        print(f"Config error: {exc}")
        return 1

    auth = FeishuAuthClient(
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
        api_base_url=settings.feishu_api_base_url,
    )
    try:
        token = auth.get_tenant_access_token()
        client = FeishuBaseClient(
            app_token=settings.feishu_base_app_token,
            tenant_access_token=token,
            api_base_url=settings.feishu_api_base_url,
        )
        schema = client.inspect_schema(include_views=not args.no_views)
    except FeishuApiError as exc:
        print(f"Feishu API error: {exc}")
        return 1

    schema["inspected_at"] = datetime.now(timezone.utc).isoformat()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    _print_schema_summary(schema)
    print(f"Saved schema snapshot: {output_path}")
    return 0


def _scan(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = FeishuMapping.load(args.mapping)
        client = build_feishu_client(settings)
        if args.all:
            topics = client.list_records(mapping.topics.table_id)[: args.limit]
        else:
            topics = scan_confirmed_topics(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    title_field = mapping.topics.fields["title"]
    template_field = mapping.topics.fields["canva_template"]
    status_field = mapping.topics.fields["status"]
    label = "topic" if args.all else "confirmed topic"
    print(f"Found {len(topics)} {label}(s).")
    for topic in topics:
        fields = topic.get("fields", {})
        print(
            f"- {topic.get('record_id')}: "
            f"{_field_for_display(fields.get(title_field))} "
            f"[status={_field_for_display(fields.get(status_field))}; "
            f"template={_field_for_display(fields.get(template_field))}]"
        )
    return 0


def _run_topic(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = FeishuMapping.load(args.mapping)
        client = build_feishu_client(settings)
        result = run_topic(
            client=client,
            mapping=mapping,
            topic_record_id=args.topic_record_id,
            runs_dir=settings.runs_dir,
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Generated Canva Excel for: {result.topic_title}")
    print(f"Task ID: {result.task_id}")
    print(f"Materials: {result.materials_count}")
    print(f"Columns: {result.headers_count}")
    print(f"Run directory: {result.run_dir}")
    print(f"Excel file: {result.excel_path}")
    return 0


def _run_scan(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = FeishuMapping.load(args.mapping)
        client = build_feishu_client(settings)
        topics = scan_confirmed_topics(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Found {len(topics)} confirmed topic(s).")
    if not topics:
        return 0

    successes = []
    failures = []
    for topic in topics:
        record_id = topic.get("record_id") or topic.get("id")
        if not record_id:
            failures.append(("<missing-record-id>", "Topic record has no record_id."))
            continue
        try:
            result = run_topic(
                client=client,
                mapping=mapping,
                topic_record_id=record_id,
                runs_dir=settings.runs_dir,
            )
        except (ValueError, FeishuApiError) as exc:
            failures.append((record_id, str(exc)))
            continue
        successes.append(result)
        print(f"- OK {record_id}: {result.excel_path}")

    if failures:
        print("Failures:")
        for record_id, message in failures:
            print(f"- FAIL {record_id}: {message}")

    print(f"Completed: {len(successes)} succeeded, {len(failures)} failed.")
    return 1 if failures else 0


def _write_topic(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = FeishuMapping.load(args.mapping)
        client = build_feishu_client(settings)
        if args.dry_run:
            topic = _find_cli_record(client, mapping.topics.table_id, args.topic_record_id)
            fields = topic.get("fields", {})
            print("Dry run. No Feishu writes performed.")
            print(f"Topic: {_field_for_display(fields.get(mapping.topics.fields['title']))}")
            print(f"Current status: {_field_for_display(fields.get(mapping.topics.fields['status']))}")
            print(f"Next status: {args.next_status or mapping.topics.status_values['pending_canva']}")
            template_id = _field_for_display(fields.get(mapping.topics.fields["canva_template"])) or "001"
            print(f"Target export table: {mapping.canva_export_for_template(template_id).name}")
            return 0
        result = write_topic_to_feishu(
            client=client,
            mapping=mapping,
            topic_record_id=args.topic_record_id,
            next_status=args.next_status,
            skill_runner=SkillRunner(ModelClient.from_settings(settings)),
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Wrote topic to Feishu: {result.topic_title}")
    print(f"Topic record: {result.topic_record_id}")
    print(f"Canva export table: {result.export_table_name}")
    print(f"Canva export record: {result.export_record_id}")
    print(f"Fields written: {result.fields_count}")
    print(f"Topic status updated to: {result.next_status}")
    return 0


def _write_scan(args: argparse.Namespace) -> int:
    settings = Settings.load()
    try:
        settings.require_feishu()
        mapping = FeishuMapping.load(args.mapping)
        client = build_feishu_client(settings)
        topics = scan_confirmed_topics(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Found {len(topics)} confirmed topic(s).")
    if args.dry_run:
        for topic in topics:
            fields = topic.get("fields", {})
            print(
                f"- DRY {topic.get('record_id') or topic.get('id')}: "
                f"{_field_for_display(fields.get(mapping.topics.fields['title']))}"
            )
        print("Dry run. No Feishu writes performed.")
        return 0

    successes = []
    failures = []
    for topic in topics:
        record_id = topic.get("record_id") or topic.get("id")
        if not record_id:
            failures.append(("<missing-record-id>", "Topic record has no record_id."))
            continue
        try:
            result = write_topic_to_feishu(
                client=client,
                mapping=mapping,
                topic_record_id=record_id,
                next_status=args.next_status,
                skill_runner=SkillRunner(ModelClient.from_settings(settings)),
            )
        except (ValueError, FeishuApiError) as exc:
            failures.append((record_id, str(exc)))
            continue
        successes.append(result)
        print(
            f"- OK {record_id}: table={result.export_table_name}; "
            f"export_record={result.export_record_id}"
        )

    if failures:
        print("Failures:")
        for record_id, message in failures:
            print(f"- FAIL {record_id}: {message}")

    print(f"Completed: {len(successes)} succeeded, {len(failures)} failed.")
    return 1 if failures else 0


def _scan_materials(args: argparse.Namespace) -> int:
    settings, mapping, client = _load_runtime(args.mapping)
    del settings
    if args.status == "pending":
        records = scan_pending_materials(client, mapping, limit=args.limit)
    elif args.status == "pending-adoption":
        records = scan_parsed_materials_pending_adoption(client, mapping, limit=args.limit)
    else:
        records = scan_parsed_materials(client, mapping, limit=args.limit)
    print(f"Found {len(records)} {args.status} material(s).")
    for record in records:
        fields = record.get("fields", {})
        print(
            f"- {record.get('record_id') or record.get('id')}: "
            f"{_field_for_display(fields.get(mapping.materials.fields['name']))} "
            f"[status={_field_for_display(fields.get(mapping.materials.fields['parse_status']))}; "
            f"adoption={_field_for_display(fields.get(mapping.materials.fields.get('adoption_status')))}]"
        )
    return 0


def _show_material(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        del settings
        material = _find_cli_record(
            client, mapping.materials.table_id, args.material_record_id
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    fields = material.get("fields", {})
    for key in ("name", "parse_status", "summary", "core_points", "evidence", "temporary_text"):
        field_name = mapping.materials.fields[key]
        value = _field_for_display(fields.get(field_name))
        if key in {"summary", "core_points", "evidence", "temporary_text"}:
            print(f"{field_name}: {len(value)} chars")
        else:
            print(f"{field_name}: {value}")
    return 0


def _parse_material(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        del settings
        material = _find_cli_record(
            client, mapping.materials.table_id, args.material_record_id
        )
        fields = material.get("fields", {})
        if args.dry_run:
            print("Dry run. No Feishu writes performed.")
            print(f"Material: {_field_for_display(fields.get(mapping.materials.fields['name']))}")
            print(f"Current status: {_field_for_display(fields.get(mapping.materials.fields['parse_status']))}")
            print(f"Next status: {mapping.materials.status_values['parsed']}")
            return 0
        result = parse_material_to_feishu(client, mapping, args.material_record_id)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Parsed material: {result.material_name}")
    print(f"Material record: {result.material_record_id}")
    print(f"Material status updated to: {result.next_status}")
    return 0


def _parse_materials(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        del settings
        materials = scan_pending_materials(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Found {len(materials)} pending material(s).")
    if args.dry_run:
        for material in materials:
            fields = material.get("fields", {})
            print(
                f"- DRY {material.get('record_id') or material.get('id')}: "
                f"{_field_for_display(fields.get(mapping.materials.fields['name']))}"
            )
        print("Dry run. No Feishu writes performed.")
        return 0

    successes = []
    failures = []
    for material in materials:
        record_id = material.get("record_id") or material.get("id")
        if not record_id:
            failures.append(("<missing-record-id>", "Material record has no record_id."))
            continue
        try:
            result = parse_material_to_feishu(client, mapping, record_id)
            successes.append(result)
            print(f"- OK {record_id}: {result.material_name}")
        except (ValueError, FeishuApiError) as exc:
            failures.append((record_id, str(exc)))

    _print_failures(failures)
    print(f"Completed: {len(successes)} succeeded, {len(failures)} failed.")
    return 1 if failures else 0


def _create_candidates(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        materials = scan_parsed_materials(client, mapping, limit=args.limit)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Found {len(materials)} parsed material(s).")
    if args.dry_run:
        for material in materials:
            fields = material.get("fields", {})
            print(
                f"- DRY {material.get('record_id') or material.get('id')}: "
                f"{_field_for_display(fields.get(mapping.materials.fields['name']))}"
            )
        print("Dry run. No Feishu writes performed.")
        return 0

    successes = []
    failures = []
    for material in materials:
        record_id = material.get("record_id") or material.get("id")
        if not record_id:
            failures.append(("<missing-record-id>", "Material record has no record_id."))
            continue
        try:
            result = create_candidate_topic_from_material(
                client,
                mapping,
                record_id,
                skill_runner=SkillRunner(ModelClient.from_settings(settings)),
            )
            successes.append(result)
            if result.skipped:
                print(f"- SKIP {record_id}: no qualified candidate")
            else:
                topic_ids = ", ".join(
                    candidate.topic_record_id for candidate in result.candidates
                )
                print(
                    f"- OK {record_id}: {len(result.candidates)} candidate(s); "
                    f"topic_records={topic_ids}"
                )
        except (ValueError, FeishuApiError) as exc:
            failures.append((record_id, str(exc)))

    _print_failures(failures)
    print(f"Completed: {len(successes)} succeeded, {len(failures)} failed.")
    return 1 if failures else 0


def _test_model(args: argparse.Namespace) -> int:
    del args
    settings = Settings.load()
    try:
        content = test_model_connection(settings)
    except Exception as exc:
        print(f"Error: {exc}")
        return 1
    print(content)
    return 0


def _setup_scout_schema(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        del settings
        existing_names = {
            field.get("field_name") for field in client.list_fields(mapping.materials.table_id)
        }
        needed = mapping.material_discovery_fields
        created = []
        skipped = []
        for key, field_name in needed.items():
            if field_name in existing_names:
                skipped.append(field_name)
                continue
            client.create_field(mapping.materials.table_id, field_name, field_type=1)
            created.append(field_name)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    for field_name in created:
        print(f"- CREATED {field_name}")
    for field_name in skipped:
        print(f"- SKIP existing {field_name}")
    print(f"Completed: {len(created)} created, {len(skipped)} already existed.")
    return 0


def _setup_task_log_schema(args: argparse.Namespace) -> int:
    try:
        settings = Settings.load()
        settings.require_feishu()
        client = build_feishu_client(settings)
        result = ensure_task_log_table(client)
        _write_task_log_mapping(args.mapping, result.to_json_block())
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Task log table ready: {result.name} ({result.table_id})")
    print(f"Updated mapping: {args.mapping}")
    return 0


def _backfill_topic_generation_status(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        del settings
        updated, skipped = backfill_material_topic_generation_status(client, mapping)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Backfill completed: {updated} updated, {skipped} skipped.")
    return 0


def _scout_materials(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        profile = CompanyProfile.load(args.profile)
        result = scout_materials_to_feishu(
            client=client,
            mapping=mapping,
            skill_runner=SkillRunner(ModelClient.from_settings(settings)),
            brief=args.brief,
            max_materials=args.limit,
            source=args.source,
            company_profile=profile,
            max_queries=args.queries,
        )
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1
    print("Scout queries:")
    for query in result.scout_queries:
        print(f"- {query}")
    print(f"Created {len(result.material_record_ids)} scouted material(s).")
    for record_id in result.material_record_ids:
        print(f"- {record_id}")
    if result.skipped_duplicates:
        print(f"Skipped duplicate material(s): {result.skipped_duplicates}")
    return 0


def _run_pipeline(args: argparse.Namespace) -> int:
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        model_client = ModelClient.from_settings(settings)
        skill_runner = SkillRunner(model_client)
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        return 1

    failures: list[tuple[str, str]] = []
    print("Step 1/4: parse pending materials")
    parsed_count = 0
    try:
        pending_materials = scan_pending_materials(
            client, mapping, limit=args.parse_limit
        )
        print(f"Found {len(pending_materials)} pending material(s).")
        for material in pending_materials:
            record_id = str(material.get("record_id") or material.get("id") or "")
            if not record_id:
                failures.append(("<missing-material-id>", "Material record has no id."))
                continue
            try:
                result = parse_material_to_feishu(client, mapping, record_id)
                parsed_count += 1
                print(f"- PARSED {record_id}: {result.material_name}")
            except Exception as exc:
                failures.append((record_id, f"parse failed: {exc}"))
    except Exception as exc:
        failures.append(("parse-materials", str(exc)))

    print("Step 2/4: proactive external scout")
    scouted_count = 0
    if args.with_scout:
        try:
            profile = CompanyProfile.load(args.profile)
            scout_result = scout_materials_to_feishu(
                client=client,
                mapping=mapping,
                skill_runner=skill_runner,
                max_materials=args.scout_limit,
                source="last30days",
                company_profile=profile,
                max_queries=args.scout_queries,
            )
            print("Scout queries:")
            for query in scout_result.scout_queries:
                print(f"- {query}")
            scouted_count = len(scout_result.material_record_ids)
            print(f"Created {scouted_count} scouted material(s).")
            for record_id in scout_result.material_record_ids:
                print(f"- SCOUTED {record_id}")
            if scout_result.skipped_duplicates:
                print(f"Skipped duplicate material(s): {scout_result.skipped_duplicates}")
        except Exception as exc:
            failures.append(("scout-materials", str(exc)))
    else:
        print("Skipped. Pass --with-scout to create external discovered materials.")

    print("Step 3/4: create candidate topics")
    candidate_batches = 0
    candidate_count = 0
    try:
        parsed_materials = scan_parsed_materials(
            client, mapping, limit=args.candidate_limit
        )
        print(f"Found {len(parsed_materials)} parsed/adopted material(s).")
        for material in parsed_materials:
            record_id = str(material.get("record_id") or material.get("id") or "")
            if not record_id:
                failures.append(("<missing-material-id>", "Material record has no id."))
                continue
            try:
                result = create_candidate_topic_from_material(
                    client,
                    mapping,
                    record_id,
                    skill_runner=skill_runner,
                )
                candidate_batches += 1
                if result.skipped:
                    print(f"- SKIP {record_id}: no qualified candidate")
                    continue
                candidate_count += len(result.candidates)
                topic_ids = ", ".join(
                    candidate.topic_record_id for candidate in result.candidates
                )
                print(
                    f"- CANDIDATES {record_id}: {len(result.candidates)} "
                    f"topic(s); {topic_ids}"
                )
            except Exception as exc:
                failures.append((record_id, f"candidate generation failed: {exc}"))
    except Exception as exc:
        failures.append(("create-candidates", str(exc)))

    print("Step 4/4: write confirmed topics to Canva export")
    written_count = 0
    try:
        confirmed_topics = scan_confirmed_topics(client, mapping, limit=args.write_limit)
        print(f"Found {len(confirmed_topics)} confirmed topic(s).")
        for topic in confirmed_topics:
            record_id = str(topic.get("record_id") or topic.get("id") or "")
            if not record_id:
                failures.append(("<missing-topic-id>", "Topic record has no id."))
                continue
            try:
                result = write_topic_to_feishu(
                    client,
                    mapping,
                    record_id,
                    skill_runner=skill_runner,
                )
                written_count += 1
                print(
                    f"- WROTE {record_id}: {result.export_table_name}; "
                    f"export_record={result.export_record_id}"
                )
            except Exception as exc:
                failures.append((record_id, f"Canva write failed: {exc}"))
    except Exception as exc:
        failures.append(("write-scan", str(exc)))

    _print_failures(failures)
    print("Pipeline summary:")
    print(f"- Parsed materials: {parsed_count}")
    print(f"- Scout materials: {scouted_count}")
    print(f"- Candidate batches processed: {candidate_batches}")
    print(f"- Candidate topics created/updated: {candidate_count}")
    print(f"- Canva rows written: {written_count}")
    print(f"- Failures: {len(failures)}")
    return 1 if failures else 0


def _schedule_scout(args: argparse.Namespace) -> int:
    if args.limit < 5 or args.limit > 10:
        print("Error: --limit must be between 5 and 10.")
        return 2
    try:
        target_hour, target_minute = _parse_hhmm(args.time)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    print(
        "Daily scout scheduler started: "
        f"time={target_hour:02d}:{target_minute:02d}, "
        f"limit={args.limit}, queries={args.queries}"
    )
    if args.once:
        return 0 if _run_scheduled_scout_once(args) else 1

    last_run_date = None
    if args.run_on_start:
        ok = _run_scheduled_scout_once(args)
        last_run_date = datetime.now().date() if ok else None

    while True:
        now = datetime.now()
        should_run = (
            now.hour == target_hour
            and now.minute == target_minute
            and last_run_date != now.date()
        )
        if should_run:
            ok = _run_scheduled_scout_once(args)
            if ok:
                last_run_date = now.date()
        time.sleep(30)


def _run_scheduled_scout_once(args: argparse.Namespace) -> bool:
    started_at = datetime.now().isoformat(timespec="seconds")
    print(f"[{started_at}] Starting scheduled scout.")
    log_record_id = ""
    store = None
    try:
        settings, mapping, client = _load_runtime(args.mapping)
        store = task_log_store(client, mapping)
        today = datetime.now().date()
        if store and store.has_success("daily_scout", today):
            print(f"Daily scout already succeeded for {today.isoformat()}; skipped.")
            return True
        if store and store.has_recent_running(
            "daily_scout", today, args.running_lock_minutes
        ):
            print(f"Daily scout is already running for {today.isoformat()}; skipped.")
            return True
        if not store:
            print("Task log is not configured. Run setup-task-log-schema to enable daily lock.")
        profile = CompanyProfile.load(args.profile)
        params = {
            "limit": args.limit,
            "queries": args.queries,
            "profile": args.profile,
        }
        if store:
            log_record_id = store.create_running(
                task_type="daily_scout",
                trigger="schedule",
                lock_date=today,
                params=params,
            )
        result = scout_materials_to_feishu(
            client=client,
            mapping=mapping,
            skill_runner=SkillRunner(ModelClient.from_settings(settings)),
            max_materials=args.limit,
            source="last30days",
            company_profile=profile,
            max_queries=args.queries,
        )
    except Exception as exc:
        print(f"[{datetime.now().isoformat(timespec='seconds')}] Scheduled scout failed: {exc}")
        if log_record_id:
            try:
                store.mark_failed(log_record_id, str(exc))
            except Exception as log_exc:
                print(f"Could not update task log failure: {log_exc}")
        return False

    print("Scout queries:")
    for query in result.scout_queries:
        print(f"- {query}")
    print(f"Created {len(result.material_record_ids)} scouted material(s).")
    for record_id in result.material_record_ids:
        print(f"- {record_id}")
    if result.skipped_duplicates:
        print(f"Skipped duplicate material(s): {result.skipped_duplicates}")
    if log_record_id:
        try:
            store.mark_success(
                log_record_id,
                materials_created=len(result.material_record_ids),
                result={
                    "scout_queries": result.scout_queries,
                    "material_record_ids": result.material_record_ids,
                    "skipped_duplicates": result.skipped_duplicates,
                },
            )
        except Exception as log_exc:
            print(f"Could not update task log success: {log_exc}")
    print(f"[{datetime.now().isoformat(timespec='seconds')}] Scheduled scout finished.")
    return True


def _parse_hhmm(value: str) -> tuple[int, int]:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError("--time must be in HH:MM format.")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ValueError("--time must contain numeric hour and minute.") from exc
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise ValueError("--time must be a valid 24-hour local time.")
    return hour, minute


def _write_task_log_mapping(mapping_path: str, task_log_block: dict[str, Any]) -> None:
    path = Path(mapping_path)
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    raw.setdefault("tables", {})["task_logs"] = task_log_block
    path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")


def _print_schema_summary(schema: dict[str, Any]) -> None:
    tables = schema.get("tables", [])
    print(f"Found {len(tables)} table(s).")
    for table in tables:
        fields = table.get("fields", [])
        views = table.get("views", [])
        view_note = f", {len(views)} view(s)" if views else ""
        print(
            f"- {table.get('name')} ({table.get('table_id')}): "
            f"{len(fields)} field(s){view_note}"
        )


def _field_for_display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ", ".join(filter(None, (_field_for_display(item) for item in value)))
    if isinstance(value, dict):
        for key in ("text", "name", "link", "url"):
            if key in value:
                return _field_for_display(value[key])
    return str(value)


def _find_cli_record(client: FeishuBaseClient, table_id: str, record_id: str) -> dict[str, Any]:
    for record in client.list_records(table_id):
        if record.get("record_id") == record_id or record.get("id") == record_id:
            return record
    raise ValueError(f"Record not found: table_id={table_id}, record_id={record_id}")


def _record_id(record: dict[str, Any]) -> str:
    return str(record.get("record_id") or record.get("id") or "")


def _load_runtime(mapping_path: str) -> tuple[Settings, FeishuMapping, FeishuBaseClient]:
    settings = Settings.load()
    settings.require_feishu()
    mapping = FeishuMapping.load(mapping_path)
    client = build_feishu_client(settings)
    return settings, mapping, client


def _print_failures(failures: list[tuple[str, str]]) -> None:
    if not failures:
        return
    print("Failures:")
    for record_id, message in failures:
        print(f"- FAIL {record_id}: {message}")


if __name__ == "__main__":
    raise SystemExit(main())
