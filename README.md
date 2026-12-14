# AgentMesh

Fault-tolerant, multi-provider AI agent infrastructure with intelligent routing, context optimization, secure MCP execution, quota-aware failover and isolated agent environments.

AgentMesh keeps local evidence retrieval and recovery separate from provider inference. The initial repository contains independently testable routing, project search and selective recovery components, with a description of the Windows and WSL deployment. The live service profiles and protected launcher environment are provisioned separately.

| Boundary | Verified behavior |
| --- | --- |
| Local production pilot | An opt-in Windows launcher scoped operations to three approved evidence tools in an isolated WSL2 guest. A real project session cited five sources, recovered a retained 2,214-byte result exactly and made zero provider requests. |
| Isolated live provider acceptance | One controlled test injected a primary HTTP 429 and made one actual OpenRouter Free alternate request using a synthetic image and tool receipt. It measured 809 input and 10 output tokens, zero reasoning tokens and zero reported cost. |
| Repository tests | Read-only fallback selection using a temporary synthetic quota ledger, cited retrieval over synthetic files, and local CCR recovery from synthetic structured logs. |
| Deferred | Stock Claude Desktop secure failover requires a supported conversation-specific credential handoff. General tool discovery, unpublished deployment adapters, direct full-window 500K/1M inference, and broader private-project cloud routing require separate qualification. |

## Architecture

```mermaid
flowchart LR
    Launcher[Opt-in local launcher] --> Broker[Conversation and turn broker]
    Broker --> WSL[Isolated CLI and scoped MCP]
    WSL --> Index[Local evidence index]
    WSL --> CCR[Exact retained-content store]
    Canary[Synthetic isolated canary] --> FCC[Quota-aware inference gateway]
    FCC --> Provider[Qualified free alternate]
```

- `fallback_policy.py` admits bounded first-turn text on tested route shapes. The caller provides cost and health evidence, current policy, and a read-only SQLite quota view. The transport owns atomic reservation and retry behavior.
- `context_index.py` uses SQLite FTS5, digest-based re-indexing and bounded cited packets. The 500K and 1M reference-token results measure local searchable corpora. The model received a bounded packet in the historical test.
- `selective_ccr.py` provides a lossy preview of selected structured logs and an exact original under a retained locator. Recovery requires available retained bytes. Host custody, authorization and expiry still apply.

## Run the offline checks

Use Python 3.12 or later with SQLite FTS5. Install the pinned optional dependency in an isolated environment to include the CCR test.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ccr.txt -r requirements-monitoring.txt
python -B verify_fallback_policy.py
python -B -m unittest discover -s tests
python -B verify_selective_ccr.py
```

In Windows PowerShell activate the environment with `./.venv/Scripts/Activate.ps1`. The checks use only synthetic fixtures and local temporary files. Start with an expressly approved project root if you adapt the index. Provider rate limits, compatible models and account entitlements change. Confirm actual limits and price before turning on an external candidate.

[Security and threat model](SECURITY.md) · [Deployment, evidence and recovery](docs/OPERATIONS.md) · [Third-party attribution](THIRD_PARTY.md) · [Contributing](CONTRIBUTING.md)

## Phase 2 previews

- The offline alternate ranker uses measured observations supplied by its caller and refuses unverified prices, inadequate context, unavailable quota and unsafe replay. Tool scope must be explicitly allowed. The ranker makes no requests and owns no quota state.
- The authenticated monitoring application factory renders allowlisted readiness and reservation fields. Its synthetic tests cover invalid or ambiguous authentication, an unexpected Host, redacted failure output and unapproved fields. Integrators own listener binding and key custody. The preview has no production launcher in this repository.

The private development project separately verified a byte-for-byte off-device recovery round trip. Recovery artifacts and operational evidence remain in the protected recovery workspace. A clean-system service cutover has separate acceptance.
