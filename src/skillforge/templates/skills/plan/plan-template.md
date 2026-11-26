# Plan: <Feature title>

| Field | Value |
| --- | --- |
| Spec | [spec.md](spec.md) |
| Status | Draft |
| Impact report | docs/impact/<slug>.md |

## Approach
**Architecture fit:** L? (<change in place | new component | new module | new service/project>), placed in `<module/package or repo>`. Report: docs/architecture/fit-<slug>.md

<Design in a few paragraphs. Options considered → choice → why. ADR links.>

## Files to change
<!-- One per line, path in backticks, then the AC/NFR IDs it serves. spec-verify parses this list. -->
- `path/to/File.java`: AC-1.1, AC-1.2 (modify)
- `path/to/NewThing.java`: AC-2.1 (new)
- `path/to/FileTest.java`: AC-1.1, AC-1.2 (test)

## Contracts
### API
| Method | Path | Request | Response | Consumers |
| --- | --- | --- | --- | --- |

### Data
| Change | Migration step | Backward compatible? |
| --- | --- | --- |

### Messages / config
| Name | Change | Owner |
| --- | --- | --- |

## Impact summary
| Item | Risk | How handled |
| --- | --- | --- |

## Principles check
| Principle (AGENTS.md) | Result | Note |
| --- | --- | --- |

## Test approach
| Requirement | Level | Test (class / file) |
| --- | --- | --- |
| AC-1.1 | unit | |

## Risks and rollback
-
