# Official Writing Reference

This reference combines useful patterns from Chinese writing-pipeline and
Rednote-style post checks, adapted for MindSight official-account Canva cards.
Use `platform-checks.md` for the final public-account, carousel, and brand-fit pass.

## Positioning

Before filling fields, decide:

- purpose: what the reader should understand or be able to do
- audience: brand team, product team, consumer research, or marketing lead
- tone: expert-to-reader, restrained, practical
- density: card text should be compact but not slogan-like

## Field Sequence

Build the card flow as:

1. opening tension: name the change, contradiction, or user problem
2. insight: explain the mechanism using source evidence
3. implication: turn the insight into a brand/product/research takeaway

Each section should carry one job. Do not repeat the same point across sections.

## Evidence Discipline

- Preserve concrete numbers, examples, source phrases, and frameworks from materials.
- Distinguish source facts from interpretation.
- If a claim lacks evidence, soften it or move it to risk notes.
- Do not add fake examples or invented market facts.

## Polish Checks

Remove:

- generic AI transitions such as "值得注意的是", "综上所述", "不可否认"
- empty intensifiers such as "至关重要", "深远影响", "全面赋能"
- formulaic structures such as repeated "不是 X，而是 Y"
- headline overpromises, absolute claims, and extreme words

Prefer:

- concrete nouns and verbs
- short transitions driven by logic
- restrained but memorable phrasing
- one clear idea per field

## Platform Safety

For public-facing output, avoid:

- absolute advertising claims: 最好, 第一, 唯一, 100%, 保证
- unverifiable performance promises
- sensitive or private client details
- unsupported financial, medical, or legal advice

## Completion Criterion

Return `content_fields` only after every `canva_fields` key is present, text is
within provided limits where possible, and `source_trace` covers the main claims.

## Template DNA

For template-specific examples, use the matching template reference file. These
references define field intent, example rhythm, and completion checks. They are
not generic copy libraries; adapt the pattern to the current topic and source
materials.

Template DNA means preserving the template's reasoning pattern, not copying its
surface topic. Extract:

- the structural moves the template makes
- the type of tension each section names
- the density and rhythm of body copy
- the concrete examples or personas each section expects
- the source and layout constraints that must remain stable
