from __future__ import annotations

from dataclasses import dataclass

from social_media_agent.mapping import FeishuMapping


@dataclass(frozen=True)
class StatusTransition:
    table: str
    field: str
    from_key: str
    to_key: str
    actor: str
    trigger: str
    notes: str


OFFICIAL_STATUS_TRANSITIONS: tuple[StatusTransition, ...] = (
    StatusTransition(
        table="materials",
        field="parse_status",
        from_key="pending",
        to_key="processing",
        actor="agent",
        trigger="material parser starts",
        notes="Used as an in-flight parse lock.",
    ),
    StatusTransition(
        table="materials",
        field="parse_status",
        from_key="processing",
        to_key="parsed",
        actor="agent",
        trigger="material text extraction succeeds",
        notes="Topic generation can start after adoption rules pass.",
    ),
    StatusTransition(
        table="materials",
        field="parse_status",
        from_key="processing",
        to_key="failed",
        actor="agent",
        trigger="material text extraction fails",
        notes="Error field should explain the failure.",
    ),
    StatusTransition(
        table="materials",
        field="parse_status",
        from_key="failed",
        to_key="processing",
        actor="agent",
        trigger="material parser is retried",
        notes="Retry is allowed after the source file or parser issue is fixed.",
    ),
    StatusTransition(
        table="materials",
        field="topic_generation_status",
        from_key="topic_pending",
        to_key="topic_generating",
        actor="agent",
        trigger="candidate topic generation starts",
        notes="Only adopted parsed materials should enter this step.",
    ),
    StatusTransition(
        table="materials",
        field="topic_generation_status",
        from_key="topic_generating",
        to_key="topic_generated",
        actor="agent",
        trigger="candidate topics are created",
        notes="Created candidates wait for human confirmation in the Topics table.",
    ),
    StatusTransition(
        table="materials",
        field="topic_generation_status",
        from_key="topic_generating",
        to_key="topic_failed",
        actor="agent",
        trigger="candidate topic generation fails",
        notes="Error field should explain the failure.",
    ),
    StatusTransition(
        table="materials",
        field="topic_generation_status",
        from_key="topic_failed",
        to_key="topic_generating",
        actor="agent",
        trigger="candidate topic generation is retried",
        notes="Retry is allowed after prompt/model/config issues are fixed.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="candidate",
        to_key="pending_confirm",
        actor="human",
        trigger="editor starts review or selection",
        notes="Optional manual review state.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="pending_confirm",
        to_key="confirmed",
        actor="human",
        trigger="editor approves production",
        notes="Approved topic is ready to write into the Canva export table.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="confirmed",
        to_key="generating",
        actor="agent",
        trigger="official-canva generation starts",
        notes="Used as an in-flight generation lock.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="generating",
        to_key="pending_canva",
        actor="agent",
        trigger="Canva export row is written",
        notes="Canva can consume the export table row.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="generating",
        to_key="failed",
        actor="agent",
        trigger="official-canva generation fails",
        notes="Error field should explain the failure.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="failed",
        to_key="generating",
        actor="agent",
        trigger="official-canva generation is retried",
        notes="Retry is allowed after prompt/model/config issues are fixed.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="pending_canva",
        to_key="pending_review",
        actor="human",
        trigger="Canva draft is ready for review",
        notes="Human checks the generated Canva draft.",
    ),
    StatusTransition(
        table="topics",
        field="status",
        from_key="pending_review",
        to_key="published",
        actor="human",
        trigger="content is approved and published",
        notes="Final lifecycle state.",
    ),
)


def validate_official_status_machine(mapping: FeishuMapping) -> list[str]:
    problems: list[str] = []
    for transition in OFFICIAL_STATUS_TRANSITIONS:
        table = getattr(mapping, transition.table)
        if transition.field not in table.fields:
            problems.append(f"{transition.table}.fields.{transition.field} is missing")
        if transition.from_key not in table.status_values:
            problems.append(f"{transition.table}.{transition.from_key} is missing")
        if transition.to_key not in table.status_values:
            problems.append(f"{transition.table}.{transition.to_key} is missing")
    return problems


def format_official_status_machine(mapping: FeishuMapping) -> str:
    lines = ["Official-account status machine:"]
    for transition in OFFICIAL_STATUS_TRANSITIONS:
        table = getattr(mapping, transition.table)
        from_value = table.status_values.get(transition.from_key, f"<{transition.from_key}>")
        to_value = table.status_values.get(transition.to_key, f"<{transition.to_key}>")
        field_name = table.fields.get(transition.field, transition.field)
        lines.append(
            f"- {transition.table}.{field_name}: {from_value} -> {to_value} "
            f"[{transition.actor}; {transition.trigger}]"
        )
    return "\n".join(lines)
