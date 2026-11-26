# Links that live outside the code graph

Large monoliths break most often through these. Grep for every seed's identifiers.

| Link | How to find it |
| --- | --- |
| DB tables / columns | `rg -n -i "\b<table_name>\b" --glob '*.{sql,java,py,ts,xml,yml}'`; check views, stored procedures, triggers, reports, ETL jobs |
| Config keys | key in `*.properties, *.yml, *.json, .env.example`, Helm values, pipeline variables |
| REST / SOAP contracts | path strings, OpenAPI/WSDL files, API gateway config; consumers in other repos (ask owners) |
| Messages / events | topic/queue names, event class names, schema registry (Avro/JSON schema) |
| Batch / schedules | cron expressions, Quartz/Control-M/Autosys job definitions, shell scripts |
| Files / interfaces | file name patterns, FTP/SFTP paths, fixed-width or CSV layouts |
| Feature flags | flag keys in code and flag service |
| Reflection / DI by name | bean names, class names in strings, `Class.forName`, plugin registries |
| Docs / runbooks | ADRs, Confluence pages linked from README |

For each hit record: file, line, what depends on it, and whether it's owned by another team.
