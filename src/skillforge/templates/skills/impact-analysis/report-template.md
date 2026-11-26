# Impact analysis — <change title>

| Field | Value |
| --- | --- |
| Request | <ticket / one line> |
| Mode | Planned change / Local changes / Branch changes vs <base> |
| Analysed commit | <git rev-parse --short HEAD> (+ uncommitted changes: yes/no) |
| Stack | <from detect_stack.py> |
| Overall risk | High / Medium / Low |

## Summary
<3 lines: what changes, how far it reaches, the main risk>

## Seeds
| Seed | Kind | File |
| --- | --- | --- |

## Affected code
| Distance | Item | File | Found by | Risk | Has tests |
| --- | --- | --- | --- | --- | --- |
| 1 | | | tracer | | yes/no |

```mermaid
flowchart LR
  seed[Seed] --> d1a[Direct dependent]
  d1a --> d2a[Indirect dependent]
```

## Features touched
| Feature | Acceptance criteria to re-check | Tasks |
| --- | --- | --- |
<!-- from changes.py "Features whose plan/tasks name these files" -->

## External contracts touched
| Contract | Type (REST / DB / topic / config / file) | Consumers | Owner |
| --- | --- | --- | --- |

## Hidden coupling (git history)
| File | Co-changed with seed | Ratio |
| --- | --- | --- |

## Tests
- Run:
- Add:

## Not traceable / open questions
- [ ]
