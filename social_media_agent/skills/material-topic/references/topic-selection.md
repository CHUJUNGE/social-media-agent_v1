# Topic Selection Reference

Adapted for MindSight from a Chinese writing-pipeline topic-selection pattern.

## Material Topology

First identify the material shape:

- single thesis: most claims support one central judgment
- parallel topics: several independent topics with weak hierarchy
- multi-angle: one topic viewed through several lenses
- timeline: claims unfold as a process or evolution

Use the topology to avoid flattening a rich material into a shallow summary.

## Content Unit Extraction

Before selecting topics, list the material's candidate content units:

- product matrix: each product, module, workflow step, use case, or proof case
- trend report: each named trend word, consumer tension, scene, persona, or behavior mechanism
- methodology material: each method step, diagnostic lens, or decision framework
- case material: each brand case, business problem, action path, or result mechanism
- timeline material: each turning point or stage with a distinct implication

Only after this extraction should you select candidate topics. A candidate should usually map to one unit, not the entire material.

## Five Lenses

Generate candidate angles through five lenses, then keep only the strongest:

1. Audience demand: what decision, anxiety, or question would brand/product/research readers bring?
2. Material strength: where does the source have the densest evidence, original framework, or strongest reasoning?
3. Differentiation: what does this source say that a generic public discussion would not?
4. Depth: which angle can support more than a headline and still have evidence by the third card?
5. Takeaway: what can the reader carry away as a framework, counterintuitive fact, or action prompt?

## Adversarial Checks

Reject or revise a candidate if:

- it sounds interesting but has weak source evidence
- it ignores the material's strongest part
- the title promises more than the source can support
- another candidate already covers the same angle
- it is only a report summary, not an insight
- it summarizes the whole material when the material clearly contains multiple separable products, trend words, methods, or cases
- it cannot naturally become a Canva card sequence with a hook, analytical lens, and 2-3 distinct sections

## Template Fit

When the default template is `001`, prefer topics that can be expressed as:

1. a broad phenomenon
2. one analytical lens
3. three parallel tensions or scripts
4. observable expression signals, such as behavior, language, design, occasion, ritual, or persona

If a material is strong but does not fit Template 001, still create the candidate and put the template-fit concern in `risk_notes`.

## Completion Criterion

Return only candidates that pass all checks and have source material IDs.
If no candidate passes, return an empty `candidates` array and explain the gap in risk notes.
