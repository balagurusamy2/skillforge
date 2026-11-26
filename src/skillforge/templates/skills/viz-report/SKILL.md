---
name: viz-report
description: Create diagrams and charts for reports, including Mermaid flow, sequence, C4 and ER diagrams, and HTML/Plotly or matplotlib charts from data. Use when a report, analysis or README needs a visual.
---
# Visual reports

## Pick the form
| Content | Use |
| --- | --- |
| Flow, states, branching | Mermaid `flowchart` / `stateDiagram-v2` |
| Calls over time | Mermaid `sequenceDiagram` |
| System structure | Mermaid C4 (`C4Context`, `C4Container`) |
| Data model | Mermaid `erDiagram` |
| One measure over time | Line chart |
| One measure across items | Bar chart (sorted) |
| Parts of a whole (≤ 5 parts) | Stacked bar, not pie |

## Rules
- One message per visual; title states the finding ("p95 latency doubled after v2.3"), not the topic.
- Label axes with units. Start bar axes at zero. Max 6 colours; same colour = same meaning across charts.
- Mermaid goes inline in Markdown (renders on GitHub/Confluence). Charts: write a script under `reports/scripts/` that reads data from CSV and saves `reports/<name>.html` (Plotly) or `.png` (matplotlib) so it can be re-run.
- Check the render before finishing.
