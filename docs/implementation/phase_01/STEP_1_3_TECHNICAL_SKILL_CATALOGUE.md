# Phase 1 · Step 1.3 — Technical skill catalogue

## Objective and repository verification

Implement immutable, versioned predefined technical skills for the five canonical internship roles, plus reusable rating and applicable-catalogue validation.

- Repository root — `C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final`.
- Branch — `multi-agent-system`.
- HEAD — `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`, matching Steps 1.1 and 1.2.
- Initial working tree — modified `backend/app/api/routes/students.py` and `backend/app/services/technical_domain_catalog.py`. Untracked `backend/app/schemas/technical_catalogue.py`, `backend/tests/test_technical_catalogue_routes.py`, and the Step 1.1 and 1.2 reports. These were the existing Step 1.2 changes and inspection documentation.

## Existing code inspected

Reviewed the Step 1.1 and 1.2 reports and the canonical/legacy interfaces in `backend/app/services/technical_domain_catalog.py`. Reused its exact-ID role lookup and immutable entry pattern. Checked the technical profile service, ORM `Skill` and `StudentSkill` models, existing student skill schemas and routes, assessment service skill persistence calls, catalogue response models and relevant tests. Legacy routes use 1–5 ratings and have their own storage and validation. The new route follows Step 1.2 bearer authentication and response modelling.

## Implementation decisions and files

- The brief lists **52** named entries (28 Critical, 24 Intermediate). Its stated total of 53 (28 Critical, 25 Intermediate) differs by one Intermediate entry. The implementation follows the named list, with no inferred entry or seeded Optional skill.
- The independent version is `SKILL_CATALOGUE_VERSION = "1.0.0"`, published as `skill_catalogue_version`. The domain/role catalogue has its own `catalogue_version`.
- IDs are explicit, role-scoped strings. Definitions are frozen and ordered by role, then by the listed skill order. Within each role, display order starts at 1.
- `SkillDefinition` represents all three sources independently of importance, with weight derived from importance. Only `ROLE_SPECIFIC` entries are populated.
- **Created** `backend/app/services/technical_skill_catalogue.py` for catalogue data and validators, `backend/tests/test_technical_skill_catalogue.py` for isolated tests, and this report.
- **Modified** `backend/app/schemas/technical_catalogue.py` to add typed responses and `backend/app/api/routes/students.py` to register the authenticated read-only role skills endpoint. Both files already carried Step 1.2 changes.

## Role-wise and importance-wise counts

| Canonical role | Critical | Intermediate | Optional | Total |
|---|---:|---:|---:|---:|
| `frontend_developer` | 4 | 5 | 0 | 9 |
| `backend_developer` | 5 | 4 | 0 | 9 |
| `full_stack_developer` | 8 | 5 | 0 | 13 |
| `data_analyst` | 6 | 5 | 0 | 11 |
| `mobile_app_developer` | 5 | 5 | 0 | 10 |
| Total | 28 | 24 | 0 | 52 |

## Complete predefined catalogue

All entries below are active and have source `ROLE_SPECIFIC`. The listed order is the API display order. Critical, Intermediate and Optional carry weights 3, 2 and 1 respectively.

### frontend_developer

| Order | ID | Display name | Importance | Description |
|---:|---|---|---|---|
| 1 | `frontend_component_architecture` | Component architecture | Critical | Organize reusable UI components with clear responsibilities and interfaces. |
| 2 | `frontend_ui_implementation` | UI implementation | Critical | Build browser interfaces from designs using semantic markup and styling. |
| 3 | `frontend_state_management` | State management | Critical | Model and update client state consistently across interacting components. |
| 4 | `frontend_api_integration` | API integration | Critical | Connect browser features to APIs and handle loading, success and failure states. |
| 5 | `frontend_responsive_design` | Responsive design | Intermediate | Adapt web layouts and controls to different viewport sizes. |
| 6 | `frontend_form_handling` | Form handling | Intermediate | Capture, validate and submit user input with clear feedback. |
| 7 | `frontend_client_side_routing` | Client-side routing | Intermediate | Map browser URLs to views and handle navigation in the client. |
| 8 | `frontend_browser_storage` | Browser storage | Intermediate | Persist appropriate client data using browser storage and manage its lifetime. |
| 9 | `frontend_web_accessibility` | Web accessibility | Intermediate | Build interfaces usable with keyboards, screen readers and other assistive tools. |

### backend_developer

| Order | ID | Display name | Importance | Description |
|---:|---|---|---|---|
| 1 | `backend_api_development` | API development | Critical | Implement service endpoints with predictable contracts, status codes and errors. |
| 2 | `backend_database_design` | Database design | Critical | Model entities and relationships with appropriate database constraints. |
| 3 | `backend_business_logic` | Business logic | Critical | Translate application rules into consistent server-side behavior. |
| 4 | `backend_authentication` | Authentication | Critical | Verify user identity and handle credentials and sessions securely. |
| 5 | `backend_authorization` | Authorization | Critical | Enforce ownership and permissions when accessing protected resources. |
| 6 | `backend_data_validation` | Data validation | Intermediate | Check incoming data against schemas and application invariants. |
| 7 | `backend_database_transactions` | Database transactions | Intermediate | Group related writes so they commit or roll back together. |
| 8 | `backend_data_access` | Data access | Intermediate | Retrieve and update persisted records using appropriate queries and mappings. |
| 9 | `backend_api_documentation` | API documentation | Intermediate | Describe endpoint inputs, responses, errors and authentication requirements. |

### full_stack_developer

| Order | ID | Display name | Importance | Description |
|---:|---|---|---|---|
| 1 | `full_stack_ui_implementation` | UI implementation | Critical | Build web views that present service data and support user workflows. |
| 2 | `full_stack_component_architecture` | Component architecture | Critical | Structure reusable interface components around application responsibilities. |
| 3 | `full_stack_state_management` | State management | Critical | Coordinate client state with server responses and user interactions. |
| 4 | `full_stack_api_development` | API development | Critical | Design and implement service contracts used by the web application. |
| 5 | `full_stack_database_design` | Database design | Critical | Design persistent models that support end-to-end application workflows. |
| 6 | `full_stack_client_server_integration` | Client-server integration | Critical | Connect views, APIs and persistence into complete application workflows. |
| 7 | `full_stack_authentication_and_authorization` | Authentication and authorization | Critical | Integrate identity checks and permissions across client and server boundaries. |
| 8 | `full_stack_business_logic` | Business logic | Critical | Implement domain rules consistently across application layers. |
| 9 | `full_stack_responsive_design` | Responsive design | Intermediate | Adapt integrated web interfaces to differing viewport sizes. |
| 10 | `full_stack_form_handling` | Form handling | Intermediate | Submit validated form data and present service validation errors in the interface. |
| 11 | `full_stack_client_side_routing` | Client-side routing | Intermediate | Coordinate browser navigation with route state and application views. |
| 12 | `full_stack_data_validation` | Data validation | Intermediate | Validate shared input contracts and enforce server-side constraints. |
| 13 | `full_stack_session_management` | Session management | Intermediate | Maintain authenticated application state through sign-in, expiry and sign-out. |

### data_analyst

| Order | ID | Display name | Importance | Description |
|---:|---|---|---|---|
| 1 | `data_analyst_data_preparation` | Data preparation | Critical | Collect and structure source data for analysis. |
| 2 | `data_analyst_data_cleaning` | Data cleaning | Critical | Address inconsistent formats, missing values and duplicate records. |
| 3 | `data_analyst_data_querying` | Data querying | Critical | Retrieve relevant records using filters, joins and query expressions. |
| 4 | `data_analyst_exploratory_data_analysis` | Exploratory data analysis | Critical | Examine distributions, relationships and anomalies before drawing conclusions. |
| 5 | `data_analyst_statistical_analysis` | Statistical analysis | Critical | Apply statistical methods that fit the question and available data. |
| 6 | `data_analyst_data_visualization` | Data visualization | Critical | Choose and build charts that communicate data patterns accurately. |
| 7 | `data_analyst_data_transformation` | Data transformation | Intermediate | Reshape, derive and standardize fields for analytical use. |
| 8 | `data_analyst_data_aggregation` | Data aggregation | Intermediate | Group records and compute summaries at the required level of detail. |
| 9 | `data_analyst_data_quality_validation` | Data quality validation | Intermediate | Check data completeness, consistency and validity against explicit criteria. |
| 10 | `data_analyst_analytical_interpretation` | Analytical interpretation | Intermediate | Explain findings in context, including uncertainty and limitations. |
| 11 | `data_analyst_analytical_reporting` | Analytical reporting | Intermediate | Communicate evidence-backed findings in a clear report for decision-makers. |

### mobile_app_developer

| Order | ID | Display name | Importance | Description |
|---:|---|---|---|---|
| 1 | `mobile_mobile_ui_implementation` | Mobile UI implementation | Critical | Build touch-friendly screens and reusable mobile interface components. |
| 2 | `mobile_screen_navigation` | Screen navigation | Critical | Manage screen transitions, parameters and back navigation. |
| 3 | `mobile_state_management` | State management | Critical | Keep mobile application and screen state consistent across interactions. |
| 4 | `mobile_api_integration` | API integration | Critical | Connect mobile features to remote services and handle network failures. |
| 5 | `mobile_local_data_persistence` | Local data persistence | Critical | Store and retrieve device data across application sessions. |
| 6 | `mobile_form_handling` | Form handling | Intermediate | Collect and validate input with mobile-appropriate controls and feedback. |
| 7 | `mobile_asynchronous_operations` | Asynchronous operations | Intermediate | Handle background work and asynchronous responses without blocking the interface. |
| 8 | `mobile_responsive_mobile_layouts` | Responsive mobile layouts | Intermediate | Adapt screens to device sizes, orientations and safe areas. |
| 9 | `mobile_application_lifecycle` | Application lifecycle | Intermediate | Handle launch, backgrounding and resume events without losing required state. |
| 10 | `mobile_application_permissions` | Application permissions | Intermediate | Request, explain and handle access to protected device capabilities. |

## Self-rating semantics and compatibility

| Rating | Meaning |
|---:|---|
| 0 | Student does not want to work with the skill or technology. |
| 1 | Student wants to work with it but has no prior knowledge. |
| 2 | Basic theoretical knowledge. |
| 3 | Basic implementation ability. |
| 4 | Independent working ability. |
| 5 | High confidence and proficiency. |

Rating 0 means no willingness for future automatic technology recommendations. Ratings 1–5 express willingness regardless of experience. For an active mandatory role-specific skill, 0 returns `MANDATORY_PREFERENCE_CONFLICT` and preserves the skill. A Critical skill rated 1 returns informational `CRITICAL_KNOWLEDGE_GAP`. Notices leave skill importance, weight and eligibility intact. Existing persistence, historical ratings and score interpretation retain their prior contracts.

## Catalogue service functions

- `list_active_role_skills()`, `list_skills_for_role(role_id)` return deterministic immutable tuples. An unknown or inactive role raises `SkillCatalogueValidationError`.
- `get_skill(skill_id)` requires an exact predefined skill ID. `validate_skill_ownership(role_id, skill_id)` additionally requires active ownership by the specified canonical role.
- `filter_skills_by_importance(skills, importance)` maintains input order. `resolve_assessment_weight(importance)` returns the central weight. Each definition's read-only `assessment_weight` uses it.
- `validate_self_rating(rating)` accepts only integers 0–5, rejecting Booleans and coerced strings or floats. `is_willing_to_use_technology(rating)` derives willingness. `get_skill_rating_notice(skill, rating)` returns an optional typed notice.
- `validate_applicable_catalogue_capacity(role_id, skills)` checks a finalized catalogue's tier capacity and ownership, rejects inactive skills and duplicate IDs, and does not create question slots.

## Applicable capacity

With one or more Optional skills, the maxima are 16 Critical, 6 Intermediate and 2 Optional. With zero Optional skills, they are 17 Critical and 7 Intermediate. Validation reports the exceeded tier, count and number of available slots. These checks apply to one student's finalized applicable catalogue and assume one primary skill per question. The master catalogue spans all roles and is independent of these limits. Identity-level duplicate detection applies here. Semantic equivalence and alias validation belong to later steps.

## API contract

`GET /api/technical-catalogue/roles/{role_id}/skills` uses the existing bearer dependency. It returns 200 for an authenticated canonical role, 401 for missing or invalid credentials, and 404 for an unknown role. No database session or provider is needed. The typed response includes `skill_catalogue_version`, `role_id`, ordered `skills`, `importance_weights` and the `self_rating_scale`. Existing technical catalogue and legacy skills routes retain their contracts.

Example excerpt for `backend_developer` (the actual response includes all nine skills and levels 0–5).

```json
{
  "skill_catalogue_version": "1.0.0",
  "role_id": "backend_developer",
  "skills": [
    {
      "id": "backend_api_development",
      "name": "API development",
      "description": "Implement service endpoints with predictable contracts, status codes and errors.",
      "active": true,
      "display_order": 1,
      "role_id": "backend_developer",
      "source": "ROLE_SPECIFIC",
      "importance": "CRITICAL",
      "assessment_weight": 3
    }
  ],
  "importance_weights": { "CRITICAL": 3, "INTERMEDIATE": 2, "OPTIONAL": 1 },
  "self_rating_scale": [
    { "value": 0, "description": "Student does not want to work with the skill or technology." },
    { "value": 1, "description": "Student wants to work with it but has no prior knowledge." }
  ]
}
```

## Automated verification

Exact PowerShell command from the repository root:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider backend/tests/test_technical_skill_catalogue.py backend/tests/test_technical_catalogue_routes.py backend/tests/test_technical_domain_catalog.py backend/tests/test_technical_profile_service.py backend/tests/test_technical_profile_routes.py backend/tests/test_student_skill_validation.py backend/tests/test_domain_aware_baseline.py backend/tests/test_assessment_snapshots.py backend/tests/test_assessment_history_projection.py
```

**183 passed in 1.83s**, comprising 50 new tests and 133 regressions. New tests cover stable IDs, exact membership and ordering, immutable definitions, source/weight independence, invalid identities and ratings, rating notices and willingness, capacity boundaries, duplicate and ownership rejection, authentication and HTTP errors, and database/provider-independent retrieval for all five roles. Existing domain/role catalogue, technical profile, legacy student skill validation, assessment generation, snapshot and history projection tests passed. Pytest reported 12 dependency deprecation warnings (Starlette, AnyIO and python-jose) and a pytest-asyncio configuration deprecation warning before collection. The isolated tests ran with Windows loopback available for the in-process test event loop. No live database or Gemini calls were made.

## Limitations and deferred work

The approved named list is implemented. A 53rd Intermediate entry requires an explicit definition if the stated count is still intended. The other skill sources are representable but unpopulated. The API exposes the catalogue and rating scale. Stack compatibility, recommendations, additional-skill validation and persistence, profile enforcement, warning presentation and baseline allocation remain deferred.

## Final Git status

Modified tracked files are `backend/app/api/routes/students.py` (Steps 1.2–1.3) and `backend/app/services/technical_domain_catalog.py` (Step 1.2 only). Untracked files are the catalogue schema (Steps 1.2–1.3), skill service and new test, existing Step 1.2 test, and the three Phase 1 reports. No commit or push was made.

## Acceptance checklist

- [x] Every named skill is implemented with a stable role-scoped ID, definition, order and derived weight.
- [x] All three sources are representable. The predefined catalogue contains only specified role skills.
- [x] Self-rating, willingness, mandatory preference conflict and Critical knowledge-gap rules are reusable.
- [x] Applicable capacity and duplicate checks enforce both baseline matrices without performing allocation.
- [x] The authenticated versioned endpoint and all tested existing routes retain their contracts.
- [x] Isolated tests and regressions passed. No database migration, historical rewrite, frontend change or Gemini call was introduced.
- [x] The supplied total discrepancy is documented. Step 1.4 awaits review.

