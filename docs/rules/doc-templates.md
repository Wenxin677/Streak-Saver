# Documentation Templates

Use when creating a file in the docs tree (see [documentation-system.md](documentation-system.md)).

## Change (`changes/YYYY/YYYY-MM-DD-<slug>.md`)
```md
# <Title>
- Date: YYYY-MM-DD
- Type: feat | fix | refactor | perf | security | chore
- Related: ADR-NNNN, failures/..., testing/runs/...
## Problem
## Approach (and alternatives rejected)
## Files touched
## Verification (commands run + results)
## Follow-ups
```

## Failure (`failures/YYYY-MM-DD-<slug>.md`)
```md
# <What failed>
- Date: YYYY-MM-DD
- Severity: low | medium | high | critical
## Symptom
## Root cause
## Fix
## Prevention (test, guard, or process change added)
```

## ADR (`decisions/ADR-NNNN-<slug>.md`)
```md
# ADR-NNNN: <Decision>
- Status: proposed | accepted | superseded by ADR-XXXX
- Date: YYYY-MM-DD
## Context
## Decision
## Alternatives considered
## Consequences (good and bad)
```

## Test run (`testing/runs/YYYY-MM-DD-<slug>.md`)
```md
# <What was tested>
- Date: YYYY-MM-DD
- Type: unit | integration | e2e | load | security
## Setup
## Results (numbers, pass/fail)
## Conclusion
```
