# Phase 1 · Step 1.2 — Domain and role catalogue

## Objective and repository verification

Publish a deterministic, versioned catalogue for internship technical domains and roles, with exact-ID validation and separate historical lookup.

- Root — `C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final`.
- Branch — `multi-agent-system`.
- HEAD — `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`, matching the Step 1.1 inspected commit.
- Initial status — only the untracked `docs/implementation/phase_01/STEP_1_1_EXISTING_CODE_INSPECTION.md`. The tracked tree matched the inspected commit, confirming Step 1.1 introduced no application source changes.
- Reviewed the Step 1.1 findings, catalogue, students router, technical-profile and assessment consumers, recommendation and generation handoff, onboarding helpers and relevant tests. The existing profile flow depends on the legacy catalogue and its technology payload.

## Implemented catalogue

Catalogue version **1.0.0**. Domain and role IDs are explicitly declared. Orders are global within each entry type.

| Order | Domain ID | Display name | Description |
|---|---|---|---|
| 1 | `web_development` | Web Development | Design and development of web-based applications, including user interfaces, server-side services, databases and integrated full-stack solutions. |
| 2 | `data_analytics` | Data Analytics | Collection, preparation, transformation, exploration, analysis and visualization of data to derive meaningful findings and support decisions. |
| 3 | `mobile_app_development` | Mobile Application Development | Design and development of mobile applications, including user interfaces, navigation, application state, data persistence and API integration. |

| Order | Role ID | Parent domain | Display name | Description |
|---|---|---|---|---|
| 1 | `frontend_developer` | `web_development` | Frontend Developer | Develops responsive and interactive web interfaces, reusable UI components, client-side application logic and API integrations. |
| 2 | `backend_developer` | `web_development` | Backend Developer | Develops server-side application logic, APIs, database interactions, authentication, authorization and reliable backend services. |
| 3 | `full_stack_developer` | `web_development` | Full Stack Developer | Develops integrated web applications by connecting frontend interfaces, backend services and persistent databases. |
| 4 | `data_analyst` | `data_analytics` | Data Analyst | Prepares, analyzes and visualizes datasets, identifies patterns and communicates evidence-based findings. |
| 5 | `mobile_app_developer` | `mobile_app_development` | Mobile Application Developer | Develops mobile application interfaces, navigation, state management, data persistence and integrated application features. |

```mermaid
flowchart LR
    W[web_development] --> F[frontend_developer]
    W --> B[backend_developer]
    W --> S[full_stack_developer]
    D[data_analytics] --> A[data_analyst]
    M[mobile_app_development] --> P[mobile_app_developer]
```

## Architecture and lookup contracts

`backend/app/services/technical_domain_catalog.py` stores the canonical entries in tuples of frozen dataclasses. Role parent IDs define membership and drive the API's domain-to-role links. Active listing is sorted by display order.

| Function | Contract |
|---|---|
| `list_active_domains()`, `list_active_roles()` | Ordered tuples of immutable active entries. |
| `get_domain(domain_id)`, `get_role(role_id)` | Exact canonical ID lookup, or `None`. |
| `list_roles_for_domain(domain_id)` | Ordered active roles for an active domain. Empty tuple for unknown or inactive domain IDs. |
| `validate_domain_role_pair(domain_id, role_id)` | Returns normally for valid pairs. Raises `DomainRoleValidationError` with a domain, role or membership failure otherwise. |
| `is_valid_domain_role_pair(domain_id, role_id)` | Boolean view of the same validator. |
| `resolve_historical_domain(domain_id)` | Original legacy domain metadata with `active=False`, or `None`. |
| `resolve_historical_role(role_label)` | Original input label and optional canonical `role_id`. Historical matching trims and case-folds the label. Active ID validation requires exact IDs. |

## Backend API

`GET /api/technical-catalogue` uses the same bearer authentication dependency as `GET /api/technical-domains`. Authenticated requests return HTTP 200 and requests without a bearer token return HTTP 401. The typed response has three keys.

- `catalogue_version` is the string `"1.0.0"`.
- `domains` contains three objects in display order, each with string `id`, `name`, `description`, Boolean `active`, integer `display_order` and ordered string array `role_ids`.
- `roles` contains five objects in display order, each with string `id`, `domain_id`, `name`, `description`, Boolean `active` and integer `display_order`.

The response includes the exact entries above and is identical across authenticated students. The route acquires no database session and uses no AI provider.

## Historical compatibility

The legacy catalogue still resolves and serializes `software_development` (Software Development), `debugging_code_review` (Debugging and Code Review), `devops_cloud_operations` (DevOps / Cloud Operations), `cybersecurity_incident_response` (Cybersecurity Incident Response) and `data_analysis_qa_testing` (Data Analysis / QA Testing). The historical resolver returns original IDs, labels and technology metadata. Existing `get_technical_domain()`, `list_technical_domains()` and the `GET /api/technical-domains` response retain their old contract for the technical profile and baseline. The canonical endpoint excludes these retired entries.

Canonical display names resolve to their equivalent role IDs. The existing onboarding label Mobile Developer also resolves to `mobile_app_developer`. AI Engineer, Data Engineer, Cybersecurity, DevOps Engineer and unrecognized labels retain their original text with no role ID. Historical domain resolution never assigns a role. There are no changes to stored profiles, ratings, snapshots, or the separate industry-context `domain` field.

## Files

**Created**

- `backend/app/schemas/technical_catalogue.py` defines the typed domain, role and response contract.
- `backend/tests/test_technical_catalogue_routes.py` covers catalogue integrity, all 15 pairs, historical compatibility and both HTTP catalogue contracts.
- `docs/implementation/phase_01/STEP_1_2_DOMAIN_ROLE_CATALOGUE.md` records implementation and verification.

**Modified**

- `backend/app/services/technical_domain_catalog.py` adds canonical definitions, versioning, exact-ID validation and read-only historical resolution.
- `backend/app/api/routes/students.py` publishes the authenticated typed catalogue endpoint.

## Automated verification

The completed suite ran with this PowerShell command from the repository root.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider backend/tests/test_technical_catalogue_routes.py backend/tests/test_technical_domain_catalog.py backend/tests/test_technical_profile_service.py backend/tests/test_technical_profile_routes.py backend/tests/test_domain_aware_baseline.py backend/tests/test_assessment_snapshots.py backend/tests/test_assessment_history_projection.py
```

While diagnosing the initial sandbox stall, this command reproduced the halt in Windows asyncio's loopback socket setup and emitted a traceback before interruption.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -o faulthandler_timeout=8 -vv backend/tests/test_technical_catalogue_routes.py -k bearer
```

The initial full run and the diagnostic run were interrupted. With Windows loopback available, the full run completed with **125 passed**, comprising **48 new cases and 77 existing regressions**, in 1.83 seconds. Pytest reported six dependency warnings and a pytest-asyncio configuration deprecation warning at startup. Existing regression coverage included legacy catalogue (5), technical-profile service (19), technical-profile routes (21), domain-aware assessment (23), snapshots (5) and history projection (4). The API test mounts only the students router, uses local signed bearer tokens, and fails on database session acquisition or provider-factory use. No live database or Gemini verification was required.

## Integration dependencies and limitations

Existing onboarding and write paths continue using legacy selections until the planned persistence, profile validation and frontend integration steps. The new endpoint is the source for the role-specific skill catalogue in Step 1.3. Technology compatibility, profile persistence, baseline use and frontend selection integration belong to later steps. Deployment and database-backed workflows were outside this isolated suite.

## Final Git status

The tracked diff is limited to the catalogue service and students router. The new response schema, tests and Step 1.2 report are untracked. The pre-existing untracked Step 1.1 report remains present. No commit or push was made.

## Acceptance checklist

- [x] Three active domains and five active roles use the approved stable IDs and descriptions.
- [x] Version and deterministic display order are published.
- [x] Reusable validation enforces membership. Tests cover all 15 pairs, including five valid and ten invalid.
- [x] All five legacy IDs remain readable. Historical labels stay separate from active eligibility.
- [x] Industry context and legacy profile, assessment and catalogue contracts are preserved.
- [x] Authenticated canonical and legacy API tests passed, including response purity and ordering.
- [x] The isolated catalogue and regression suites passed.
- [x] The implementation adds no migration, historical data rewrite or AI calls.
- [x] The implementation report is complete. Step 1.3 awaits explicit approval.

