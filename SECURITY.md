# Security and threat model

Treat client-supplied session IDs, model input, tool arguments and project documents as untrusted. The deployed Windows launcher owns conversation grants, binds one authorized turn and verifies the scoped operation receipt. The WSL boundary restricts execution and exposes only approved tools. A repeated or interrupted operation must be reconciled before any retry. A stream that has already delivered output cannot silently restart on another provider.

Use least-privilege bindings, redact diagnostics, keep provider-specific reasoning at its origin and require fresh compatibility, entitlement and quota evidence before dispatch. Distinguish private local project work from isolated synthetic cloud qualification. Keep legacy services and the protected ingress in separate trust domains.

Report security defects privately to the repository owner through an approved channel. Supply a minimal synthetic description and affected revision. Keep account information, raw requests, private tool output and secrets out of issues and CI artifacts.
