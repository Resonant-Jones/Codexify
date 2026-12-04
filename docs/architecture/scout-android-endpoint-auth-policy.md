# Scout Android endpoint and request authentication policy

The Android connection package implements the client-side selection rules of the [Scout endpoint contract](scout-endpoint-configuration-contract.md) and [Scout/Vault remote contract](ios-scout-vault-remote-contract.md). It operates on in-memory inputs and returns either prepared headers bound to the supplied target or a typed rejection. Guardian owns server authentication and durable user state.

## Endpoint and request identity

A profile carries a stable UUID, display name, HTTPS base URL, explicit transport label and explicit authentication mode. The labels `tailscale`, `localNetwork` and `custom` are descriptive. The caller supplies the selected mode and the UUID for which the request was created so a profile or mode switch can invalidate stale work.

Identity validation parses an absolute server URI, checks the host and port, and rejects userinfo. Base URLs also exclude query and fragment components. The credential scope combines the profile UUID and canonical origin, lowercasing the host and omitting port 443. Non-default ports remain distinct. The identity retains the personal endpoint's raw base path for route construction. As in Swift request preparation, credential binding compares origins. The fixed hosted remote composition additionally requires a root base URL at `https://preview.codexify.space`.

## Selection matrix

| Explicit selection | Required local evidence | Prepared headers |
| --- | --- | --- |
| Local API key, any transport | Matching request binding. Key is optional. | A nonblank scoped key produces `X-API-Key`. An absent or blank key produces an empty header set. |
| Personal remote session | Scoped Guardian account session with a subject, valid token and future expiry | `Authorization: Bearer <account-session>` |
| Hosted remote session, protected request | Scoped live account session and independently scoped live Access admission | `Authorization: Bearer <access>` and `X-Guardian-Account-Session: <account-session>` |
| Hosted remote session, /health | Same two credentials | Only `Authorization: Bearer <access>` |

The hosted health comparison uses the decoded path with trailing slashes removed, matching Swift's Foundation path comparison. A query does not change classification. Other health routes such as `/api/health/llm` use the protected-request row.

The Kotlin arguments represent credentials offered for this request. A caller with multiple credential classes available must offer only those selected for the profile's mode. Mixed selectors or Access offered for a personal node produce a rejection. This keeps the Swift wire header contract while making incompatible input inspectable at the Kotlin call boundary. Personal local-key use requires no hosted account.

## Failure and evidence boundaries

`Rejected` contains only a `ScoutAuthFailure` enum. Invalid endpoints or targets, request or credential scope mismatches, stale mode selection, malformed credential fields, missing or expired remote credentials and unsupported hosted compositions produce no headers. Expiry is exclusive and compared with the caller's Unix epoch time in milliseconds. The policy reads no clock, store or global credentials. A future dispatcher must use the prepared target and replace its authentication selectors with the supplied set. Prepared headers contain secrets and must stay out of logs.

The existing Android toolchain built the debug APK and ran 13 connection-policy JVM tests plus the two bootstrap theme tests. The connection suite exercises canonicalization, same-origin/profile binding, transport independence, optional keys, selector conflicts, account subject and expiry, hosted scope and health behavior, and secret-free result diagnostics. Generator verification passed. This evidence covers deterministic local preparation only.

Device launch, secure credential storage, endpoint configuration UI, OAuth/PKCE, personal session provisioning, live reachability, Guardian authentication and conversation continuity remain unverified or deferred. The Activity performs no dispatch. ADR-051 governs explicit client mode selection, ADR-091/092 govern account admission and authority, and ADR-069 governs release scope. Android remains internal development and the Beta gate remains HOLD.
