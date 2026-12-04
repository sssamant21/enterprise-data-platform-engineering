# Chapter editorial and validation standard

## Chapter structure

1. Learning objectives, prerequisites and estimated duration.
2. Definitions and first principles; separate conceptual guarantees from product behavior.
3. Architecture, trade-offs and alternatives, including when not to use the pattern.
4. Synthetic worked example with explicit assumptions, units and expected outcomes.
5. Reproducible lab: pinned versions where applicable, setup, commands, expected outputs, cleanup.
6. Production guardrails: security, ownership, availability, failure behavior, performance and cost.
7. Exercises, worked answers and knowledge checks.
8. Primary sources with publication or access dates and version applicability.
9. Validation record and known limitations.

## Acceptance stages

| Gate | Requirement |
|---|---|
| V01 | Structure, links, consistent terminology and navigation |
| V02 | Conceptual and architectural correctness; authoritative source review |
| V03 | Static checks of SQL, shell, Python and configuration, where applicable |
| V04 | Isolated runtime execution with reproducible evidence |
| V05 | Failure, recovery, security and cleanup verification where applicable |
| V06 | Independent technical review and approval for publication |

Use `Not applicable` with rationale where a gate does not apply. Never mark a runtime test passed based on static inspection. Never describe an example as production-certified solely because it passes a lab. Record tested versions, dates, commands, outputs, evidence references and known issues. Production deletion examples require explicit scope, dry-run defaults, authorization, recovery evidence, bounded operations and reconciliation. Real PHI, credentials and production endpoints are prohibited in labs.

## Chapter statuses

Planned → Draft → Technically reviewed → Runtime validated (if applicable) → Publication approved.

The progress tracker records both manuscript and validation status. Automation, if separately enabled, must operate within the manuscript directory, preserve existing work, and avoid marking unexecuted checks as passed.
