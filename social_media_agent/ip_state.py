from __future__ import annotations

from dataclasses import dataclass

from social_media_agent.ip_mapping import IPMapping


@dataclass(frozen=True)
class StatusTransition:
    table: str
    from_key: str
    to_key: str
    actor: str
    trigger: str
    notes: str


IP_STATUS_TRANSITIONS: tuple[StatusTransition, ...] = (
    StatusTransition(
        table="story_materials",
        from_key="pending_seed",
        to_key="pending_seed_selection",
        actor="agent",
        trigger="ip-seed writes a story seed",
        notes="Human reviews the generated seed next.",
    ),
    StatusTransition(
        table="story_seeds",
        from_key="confirmed_for_script",
        to_key="pending_script_review",
        actor="agent",
        trigger="ip-script writes a script",
        notes="Human reviews the script next.",
    ),
    StatusTransition(
        table="scripts",
        from_key="confirmed_for_comic",
        to_key="pending_image_generation",
        actor="agent",
        trigger="ip-brief writes page records",
        notes="Comic page records are ready for image generation.",
    ),
    StatusTransition(
        table="comic_panels",
        from_key="pending_image_generation",
        to_key="image_generating",
        actor="agent",
        trigger="image worker starts a page",
        notes="Used as an in-flight lock when enabled.",
    ),
    StatusTransition(
        table="comic_panels",
        from_key="image_generating",
        to_key="pending_human_retouch",
        actor="agent",
        trigger="image worker uploads or writes page image",
        notes="Human checks image quality and retouches if needed.",
    ),
    StatusTransition(
        table="comic_panels",
        from_key="pending_human_retouch",
        to_key="ready_for_publish",
        actor="human",
        trigger="editor approves the generated page",
        notes="All pages for the same script must be ready before packaging.",
    ),
    StatusTransition(
        table="xhs_publishing",
        from_key="pending_packaging",
        to_key="pending_review",
        actor="agent",
        trigger="ip-package writes title/body/hashtags",
        notes="One script becomes one XHS multi-image post.",
    ),
    StatusTransition(
        table="xhs_publishing",
        from_key="pending_review",
        to_key="ready_to_publish",
        actor="human",
        trigger="editor approves packaging copy",
        notes="Ready for manual platform publishing.",
    ),
    StatusTransition(
        table="xhs_publishing",
        from_key="ready_to_publish",
        to_key="published",
        actor="human",
        trigger="post is published on Xiaohongshu",
        notes="Final lifecycle state.",
    ),
)


def validate_ip_status_machine(mapping: IPMapping) -> list[str]:
    problems: list[str] = []
    for transition in IP_STATUS_TRANSITIONS:
        table = getattr(mapping, transition.table)
        if transition.from_key not in table.status_values:
            problems.append(f"{transition.table}.{transition.from_key} is missing")
        if transition.to_key not in table.status_values:
            problems.append(f"{transition.table}.{transition.to_key} is missing")
    return problems


def format_ip_status_machine(mapping: IPMapping) -> str:
    lines = ["IP status machine:"]
    for transition in IP_STATUS_TRANSITIONS:
        table = getattr(mapping, transition.table)
        from_value = table.status_values.get(transition.from_key, f"<{transition.from_key}>")
        to_value = table.status_values.get(transition.to_key, f"<{transition.to_key}>")
        lines.append(
            f"- {transition.table}: {from_value} -> {to_value} "
            f"[{transition.actor}; {transition.trigger}]"
        )
    return "\n".join(lines)
