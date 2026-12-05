# Contributing

Start with [development instructions](docs/DEVELOPMENT.md). Submit focused changes with synthetic regression fixtures. Keep parser, provider permission and freshness assumptions explicit. Avoid live network access in tests.

Never attach real options files, API keys, broker passwords or unrestricted database exports to public issues. Include the add-on version, affected source, sanitized error category and a small synthetic example. For a newly permitted provider, document the contract and rate limits before implementation.

Changes must preserve the distinction between missing, stale, failed and zero. Do not turn unknown data into an all-clear, infer fire danger categories from numerical FBI, or substitute an incident point for a warning perimeter.
