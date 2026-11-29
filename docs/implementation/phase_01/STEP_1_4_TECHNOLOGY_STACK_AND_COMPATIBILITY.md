# Phase 1 · Step 1.4 — Technology stack catalogue and compatibility

## Repository and scope

- Root — `C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final`.
- Branch — `multi-agent-system`. HEAD — `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`.
- Initial Git status — modified `backend/app/api/routes/students.py` and `backend/app/services/technical_domain_catalog.py`. Untracked `backend/app/schemas/technical_catalogue.py`, `backend/app/services/technical_skill_catalogue.py`, the Step 1.2/1.3 catalogue test files, and the Step 1.1–1.3 reports. Those existing changes were preserved.

Reviewed the Step 1.1–1.3 reports, technical domain and skill catalogues, students routes and schemas, technical profile and assessment services, recommendation and internship-generation handoff, and the Gemini and mock provider implementations. Reused exact domain/role matching, strict self-rating semantics and notices, the immutable skill definition and derived weights, the applicable capacity validator, bearer authentication, and Gemini JSON transport with its bounded transient retry mechanism.

## Design decisions and implementation files

The independent technology catalogue version is **1.0.0**. It contains 38 active technologies and 14 immutable templates. A technology has one canonical identity across roles and can serve multiple purposes. Purpose assignments, capabilities and operational prerequisites determine supported combinations. Ratings affect preference eligibility and warnings while role and skill definitions determine assessment scope.

**Created**

- `backend/app/services/technology_catalogue.py` defines technologies, aliases, purpose/role relationships, dependencies, skill mappings and templates.
- `backend/app/services/technology_stack_service.py` recommends templates, normalizes and checks custom candidates, and assembles applicable skills.
- `backend/app/services/technology_stack_validation.py` coordinates deterministic checks, contextual review, independent correction checks and the confirmation handoff.
- `backend/app/schemas/technology_stacks.py` defines typed requests, results, candidate and provider envelopes.
- `backend/app/api/routes/technology_stacks.py` exposes the four authenticated, read-only endpoints.
- `backend/tests/test_technology_stacks.py` covers the new scope with isolated deterministic, mocked-provider and router tests.
- This implementation report.

**Modified** `backend/app/main.py` registers the new router.

## Complete technology master catalogue

The order below is the catalogue order. IDs and display names also resolve case-insensitively after trimming. Alias lookup never merges different technology IDs. Categories describe what a technology is, while purposes describe what it does in a specific stack. Each non-complementary purpose is an exclusive primary responsibility in the supported architecture.

| ID | Display name and description | Category | Roles | Purposes | Additional aliases | Technology dependencies by purpose |
|---|---|---|---|---|---|---|
| `html` | HTML. Structure and semantics for web pages. | markup_language | Frontend, Full Stack | `web_markup` | — | — |
| `css` | CSS. Styles and responsive layouts for web pages. | styling_language | Frontend, Full Stack | `web_styling` | — | — |
| `javascript` | JavaScript. Language for browser, server and React Native application logic. | programming_language | Frontend, Full Stack, Backend, Mobile | `browser_language`, `server_language`, `mobile_language` | JS | — |
| `typescript` | TypeScript. Typed JavaScript for browser, server and React Native applications. | programming_language | Frontend, Full Stack, Backend, Mobile | `browser_language`, `server_language`, `mobile_language` | TS | — |
| `react` | React. Component-based browser UI library. | frontend_framework_or_library | Frontend, Full Stack | `web_ui` | React.js, ReactJS | JavaScript or TypeScript (browser_language) |
| `angular` | Angular. TypeScript application framework for web interfaces. | frontend_framework_or_library | Frontend, Full Stack | `web_ui` | — | TypeScript (browser_language) |
| `vue` | Vue.js. Reactive component framework for browser interfaces. | frontend_framework_or_library | Frontend, Full Stack | `web_ui` | Vue, VueJS | JavaScript or TypeScript (browser_language) |
| `bootstrap` | Bootstrap. Responsive CSS components and layout utilities. | supporting_library_or_tool | Frontend, Full Stack | `web_style_support` | — | — |
| `tailwind_css` | Tailwind CSS. Utility classes for responsive web styling. | supporting_library_or_tool | Frontend, Full Stack | `web_style_support` | Tailwind | — |
| `python` | Python. Language for API services and data analytics. | programming_language | Backend, Full Stack, Analytics | `server_language`, `analysis_language` | — | — |
| `java` | Java. JVM language for server-side development. | programming_language | Backend, Full Stack | `server_language` | — | — |
| `node_js` | Node.js. JavaScript runtime for server-side applications. | runtime_environment | Backend, Full Stack | `server_runtime` | NodeJS, Node | JavaScript or TypeScript (server_language) |
| `fastapi` | FastAPI. Python framework for typed HTTP APIs. | backend_framework | Backend, Full Stack | `server_api` | — | Python (server_language) |
| `django` | Django. Python web framework with ORM and authentication facilities. | backend_framework | Backend, Full Stack | `server_api` | — | Python (server_language) |
| `flask` | Flask. Python framework for lightweight HTTP applications. | backend_framework | Backend, Full Stack | `server_api` | — | Python (server_language) |
| `express_js` | Express.js. Node.js framework for routing and middleware. | backend_framework | Backend, Full Stack | `server_api` | Express, ExpressJS | Node.js (server_runtime). JavaScript or TypeScript (server_language) |
| `nestjs` | NestJS. Structured TypeScript server framework for Node.js. | backend_framework | Backend, Full Stack | `server_api` | Nest.js | Node.js (server_runtime). TypeScript (server_language) |
| `spring_boot` | Spring Boot. Java framework for service configuration and HTTP APIs. | backend_framework | Backend, Full Stack | `server_api` | SpringBoot | Java (server_language) |
| `postgresql` | PostgreSQL. Relational database server for persistence and SQL querying. | database | Backend, Full Stack, Analytics | `server_persistence`, `local_query_store` | Postgres | — |
| `mysql` | MySQL. Relational database server for persistent application data and SQL queries. | database | Backend, Full Stack, Analytics | `server_persistence`, `local_query_store` | — | — |
| `sqlite` | SQLite. Embedded relational database for local SQL and application data. | database | Backend, Full Stack, Analytics, Mobile | `server_persistence`, `local_query_store`, `mobile_persistence` | — | — |
| `mongodb` | MongoDB. Document database for persistent application data. | database | Backend, Full Stack | `server_persistence` | Mongo | — |
| `sql` | SQL. Declarative language for relational querying and aggregation. | query_language | Backend, Full Stack, Analytics | `relational_query` | — | — |
| `r` | R. Language for statistical computing and analysis. | programming_language | Analytics | `analysis_language` | — | — |
| `pandas` | Pandas. Python library for tabular data preparation and analysis. | data_processing_library | Analytics | `analysis_data_processing` | — | Python (analysis_language) |
| `numpy` | NumPy. Python library for array operations and numerical analysis. | data_processing_library | Analytics | `numerical_analysis` | — | Python (analysis_language) |
| `matplotlib` | Matplotlib. Python library for plotting analytical results. | data_visualization_library | Analytics | `analysis_visualization` | — | Python (analysis_language) |
| `seaborn` | Seaborn. Python statistical visualization library built on Matplotlib. | data_visualization_library | Analytics | `analysis_visualization`, `visualization_support` | — | Python (analysis_language). Matplotlib (analysis_visualization, operational) |
| `plotly` | Plotly. Library for interactive figures in Python or R. | data_visualization_library | Analytics | `analysis_visualization`, `visualization_support` | — | Python or R (analysis_language) |
| `tidyverse` | tidyverse. R package suite for structured data preparation and exploration. | data_processing_library | Analytics | `analysis_data_processing` | — | R (analysis_language) |
| `ggplot2` | ggplot2. R visualization library based on layered graphics. | data_visualization_library | Analytics | `analysis_visualization` | — | R (analysis_language) |
| `jupyter_notebook` | Jupyter Notebook. Local notebook environment for running and explaining analyses. | development_or_analysis_environment | Analytics | `analysis_notebook` | Jupyter | Python or R (analysis_language) |
| `react_native` | React Native. Framework for building mobile screens with React components. | mobile_framework | Mobile | `mobile_ui` | ReactNative | JavaScript or TypeScript (mobile_language) |
| `dart` | Dart. Programming language used by Flutter. | programming_language | Mobile | `mobile_language` | — | — |
| `flutter` | Flutter. Mobile UI toolkit with widgets and Dart application logic. | mobile_framework | Mobile | `mobile_ui` | — | Dart (mobile_language) |
| `kotlin` | Kotlin. Programming language for native Android applications. | programming_language | Mobile | `mobile_language` | — | — |
| `android_sdk` | Android SDK. Toolchain and platform APIs for local Android development. | development_or_analysis_environment | Mobile | `mobile_sdk` | — | Kotlin (mobile_language) |
| `jetpack_compose` | Jetpack Compose. Declarative Kotlin toolkit for native Android UI. | mobile_framework | Mobile | `mobile_ui` | Compose | Kotlin (mobile_language). Android SDK (mobile_sdk) |

SQL is a query language and requires a supported relational store when used with server persistence. Analytics requires a local SQL store and dataset fixtures. React, Angular and Vue are alternative web UI frameworks for a single implementation. Vanilla web JavaScript or compiled TypeScript can fulfill the same Web objectives through DOM APIs, modules, routing and fetch. JavaScript can be assigned both browser and server responsibilities in MERN. Ambiguous mixed JavaScript/TypeScript responsibilities require explicit assignments. Express.js and NestJS use the Node.js runtime. Spring Boot uses Java. Django's supported configuration requires a relational store. Seaborn complements Matplotlib. Plotly can be a primary or supporting visualizer, depending on its assignment. Flutter, React Native and Compose are competing implementations for a single mobile project. Mobile persistence is supported by local platform storage or a compatible adapter. SQLite is optional for mobile. CSV and JSON can be dataset formats and carry no separate assessment skill.

## Required role capabilities

- `frontend_developer` — browser ui, reusable ui, interactive state, api integration, navigation, responsive interfaces.
- `backend_developer` — server implementation, api development, data persistence, business logic, authentication, authorization.
- `full_stack_developer` — browser ui, reusable ui, interactive state, api integration, navigation, responsive interfaces, server implementation, api development, data persistence, business logic, authentication, authorization, client server integration.
- `data_analyst` — data preparation, data cleaning, querying, data transformation, statistical analysis, exploration, visualization, reporting.
- `mobile_app_developer` — mobile ui, screen navigation, state management, api integration, local data persistence.

Web capability gates require markup, styling and a browser language. Backend adds a server language, API framework and persistent store. A full-stack candidate meets both sets and separates implementation responsibilities. Analytics requires an analysis language, preparation library, SQL, local query store and visualization. Mobile requires a compatible language and UI framework plus applicable platform and local persistence prerequisites. Frameworks and libraries can satisfy several objectives together.

## Recommended stack catalogue and capacity analysis

Every template below passed the same deterministic checks used for custom stacks. The capacity columns are based on the proposed applicable skills, using the existing no-Optional limits of 17 Critical and 7 Intermediate for these templates. Prerequisites state the local resources the implementation assumes. They do not add separate baseline skills.

| Template and role | Required technologies | Optional technologies | Supporting dependencies and local prerequisites | Role skills | Stack skills | Critical | Intermediate | Optional | Capacity |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `react_frontend` (Frontend) | `html`, `css`, `javascript`, `react` | `bootstrap`, `tailwind_css` | React uses JavaScript for browser_language. | 9 | 1 | 5 | 5 | 0 | Pass |
| `angular_frontend` (Frontend) | `html`, `css`, `typescript`, `angular` | `bootstrap`, `tailwind_css` | Angular uses TypeScript for browser_language. | 9 | 1 | 5 | 5 | 0 | Pass |
| `vue_frontend` (Frontend) | `html`, `css`, `javascript`, `vue` | `bootstrap`, `tailwind_css` | Vue.js uses JavaScript for browser_language. | 9 | 1 | 5 | 5 | 0 | Pass |
| `python_backend` (Backend) | `python`, `fastapi`, `postgresql` | `sql` | FastAPI uses Python for server_language. Run the database locally and use the framework's supported database driver, authentication and authorization libraries. | 9 | 2 | 7 | 4 | 0 | Pass |
| `java_backend` (Backend) | `java`, `spring_boot`, `mysql` | `sql` | Spring Boot uses Java for server_language. Run the database locally and use the framework's supported database driver, authentication and authorization libraries. | 9 | 2 | 7 | 4 | 0 | Pass |
| `javascript_backend` (Backend) | `javascript`, `node_js`, `express_js`, `mongodb` | — | Node.js uses JavaScript for server_language. Express.js uses Node.js for server_runtime. Express.js uses JavaScript for server_language. Run the database locally and use the framework's supported database driver, authentication and authorization libraries. | 9 | 2 | 7 | 4 | 0 | Pass |
| `react_python` (Full Stack) | `html`, `css`, `javascript`, `react`, `python`, `fastapi`, `postgresql` | `bootstrap`, `tailwind_css`, `sql` | React uses JavaScript for browser_language. FastAPI uses Python for server_language. Run the database locally and use the framework's supported database driver, authentication and authorization libraries. | 13 | 3 | 11 | 5 | 0 | Pass |
| `mern` (Full Stack) | `html`, `css`, `javascript`, `react`, `node_js`, `express_js`, `mongodb` | `bootstrap`, `tailwind_css` | React uses JavaScript for browser_language. Node.js uses JavaScript for server_language. Express.js uses Node.js for server_runtime. Express.js uses JavaScript for server_language. Run the database locally and use the framework's supported database driver, authentication and authorization libraries. | 13 | 3 | 11 | 5 | 0 | Pass |
| `angular_java` (Full Stack) | `html`, `css`, `typescript`, `angular`, `java`, `spring_boot`, `mysql` | `bootstrap`, `tailwind_css`, `sql` | Angular uses TypeScript for browser_language. Spring Boot uses Java for server_language. Run the database locally and use the framework's supported database driver, authentication and authorization libraries. | 13 | 3 | 11 | 5 | 0 | Pass |
| `python_analytics` (Analytics) | `python`, `sql`, `pandas`, `numpy`, `matplotlib`, `sqlite` | `seaborn`, `plotly`, `jupyter_notebook` | Pandas uses Python for analysis_language. NumPy uses Python for analysis_language. Matplotlib uses Python for analysis_language. Load local dataset fixtures into SQLite for SQL activities. | 11 | 4 | 9 | 6 | 0 | Pass |
| `r_analytics` (Analytics) | `r`, `sql`, `tidyverse`, `ggplot2`, `sqlite` | `plotly`, `jupyter_notebook` | tidyverse uses R for analysis_language. ggplot2 uses R for analysis_language. Use a local SQLite client or R SQLite adapter to query dataset fixtures. | 11 | 3 | 9 | 5 | 0 | Pass |
| `react_native_mobile` (Mobile) | `javascript`, `react_native` | `sqlite` | React Native uses JavaScript for mobile_language. Local Android toolchain and emulator or an available Android device. Use a local React Native persistence adapter such as AsyncStorage. | 10 | 1 | 6 | 5 | 0 | Pass |
| `flutter_mobile` (Mobile) | `dart`, `flutter` | `sqlite` | Flutter uses Dart for mobile_language. Local Android toolchain and emulator or an available Android device. Use app-sandbox file storage or an explicitly selected local database adapter. | 10 | 1 | 6 | 5 | 0 | Pass |
| `native_android` (Mobile) | `kotlin`, `android_sdk`, `jetpack_compose` | `sqlite` | Android SDK uses Kotlin for mobile_language. Jetpack Compose uses Kotlin for mobile_language. Jetpack Compose uses Android SDK for mobile_sdk. Local Android toolchain and emulator or an available Android device. Use Android app-local files or preferences for persistence. | 10 | 1 | 6 | 5 | 0 | Pass |

Template definitions also carry a description, deterministic role-relative order, functional assignments and capability list. They are curated starting points. The analytics recommendations explicitly include SQLite to make local SQL activities feasible.

## Recommendations and preferences

Preference aliases normalize to canonical IDs, and duplicate aliases for the same preference are rejected. Ratings 0–5 keep Step 1.3 meanings. An explicitly unwanted required technology excludes its template. Optional technologies rated 0 are identified without excluding the template. An unrated required technology is a clarification, and rating 1 remains eligible and is reported as willingness to learn. Fully rated, compatible templates precede clarification candidates, using catalogue order within each group. If no template qualifies, the result explains exclusions and permits custom entry. No template or rating is selected on the student's behalf. Mandatory preference notices and applicable Critical knowledge-gap notices do not change assessment importance.

## Custom validation and AI authority

1. Validate a supplied domain–role pair, or resolve the role's canonical domain when omitted. Normalize known identities and keep unknown choices as unverified. Check roles, purposes, duplicates, dependencies, primary conflicts, capabilities, preferences and capacity. Issues identify required changes. A complete deterministic correction is supplied when the known missing pieces can be added and revalidated. Alternatives that require a design choice remain explicit findings.
2. Definitive deterministic failures skip AI. An exact predefined template with no new contextual input skips AI. Other candidates can receive contextual review. An unknown identity can warrant review, but cannot become an approved canonical technology through that review.
3. Send only the stack, preferences and relevant input text in a JSON data envelope, excluding bearer identity, profile and contact fields. The system prompt treats names and explanations as untrusted. Review covers technical identity, role relevance, assignments, feasibility for four sprints and static evaluation, resource and infrastructure access, student preferences and assessment suitability.
4. Validate the provider envelope with Pydantic. It includes one of `ACCEPTED`, `MODIFICATION_REQUIRED`, `REJECTED`, `CLARIFICATION_REQUIRED`, a summary, per-technology findings, compatibility and missing requirements, a complete suggested correction, feasibility concerns, unresolved identities, and advisory skill findings. Acceptance requires findings for each selected known technology. Referenced IDs must belong to the candidate or applicable skill context. Corrections are normalized and checked again; incompatible suggestions are withheld. AI cannot replace the submitted stack, approve an unverified technology, promote a skill, or bypass a capacity conflict.
5. Distinguish completed and inconclusive reviews from provider failure. The call has a 25-second outer deadline and uses Gemini transport retry handling inside that deadline. The contextual prompt uses existing uncached assessment review behavior. A timeout, invalid structured response or provider outage results in an explicitly retryable 503 with a sanitized code. Mock providers are refused for contextual approval. There is no automatic AI correction loop.
6. Validated results carry a content fingerprint covering the normalized candidate, catalogue versions, skills and contextual inputs, and require student confirmation. The endpoint accepts no client approval flag. Later persistence must bind an authenticated confirmation to a server-owned validated candidate and use it to create any immutable internship lock. A fingerprint alone confers no authority.

## Technology-to-skill mappings and capacity enforcement

Every canonically owned predefined role skill is retained. For each mapped, independently assessed technology, the service creates a stable `{role_id}_stack_{technology_id}` skill with source `STACK_SPECIFIC` and the mapped importance. The result exposes its canonical technology link. Ratings leave the importance and derived weight unchanged.

| Technology | Assessment purpose | Importance and scope |
|---|---|---|
| `javascript` | browser_language | CRITICAL. Implement interactive browser behavior with JavaScript and the DOM. |
| `typescript` | browser_language | CRITICAL. Implement typed browser behavior and compile it to JavaScript. |
| `react` | web_ui | CRITICAL. Build React component composition, state and interface behavior. |
| `angular` | web_ui | CRITICAL. Implement Angular components, templates and dependency injection. |
| `vue` | web_ui | CRITICAL. Implement Vue components, reactivity and application state. |
| `fastapi` | server_api | CRITICAL. Implement FastAPI routes, dependency injection and request models. |
| `django` | server_api | CRITICAL. Implement Django views, model integration and request handling. |
| `flask` | server_api | CRITICAL. Implement Flask routing, request handling and service structure. |
| `express_js` | server_api | CRITICAL. Implement Express routes, middleware and error handling. |
| `nestjs` | server_api | CRITICAL. Implement NestJS modules, controllers and injectable services. |
| `spring_boot` | server_api | CRITICAL. Implement Spring Boot controllers, service wiring and request validation. |
| `postgresql` | server_persistence | CRITICAL. Implement relational persistence with PostgreSQL queries, constraints and transactions. |
| `mysql` | server_persistence | CRITICAL. Implement relational persistence with MySQL queries, constraints and transactions. |
| `sqlite` | server_persistence | CRITICAL. Implement embedded relational persistence with SQLite queries and transactions. |
| `mongodb` | server_persistence | CRITICAL. Implement MongoDB document access, indexing and aggregation. |
| `sql` | relational_query | CRITICAL. Query and aggregate data with SQL joins, predicates and grouping. |
| `pandas` | analysis_data_processing | CRITICAL. Use Pandas indexing, joins and transformations to prepare tabular data. |
| `numpy` | numerical_analysis | INTERMEDIATE. Apply NumPy array shapes, vectorization and numerical operations. |
| `matplotlib` | analysis_visualization | CRITICAL. Build and interpret Matplotlib figures using axes, labels and plot types. |
| `seaborn` | analysis_visualization | CRITICAL. Build and interpret Seaborn statistical visualizations. |
| `plotly` | analysis_visualization | CRITICAL. Build interactive Plotly visualizations and configure their encodings. |
| `tidyverse` | analysis_data_processing | CRITICAL. Prepare and transform tabular data with tidyverse manipulation tools. |
| `ggplot2` | analysis_visualization | CRITICAL. Create ggplot2 graphics using aesthetics, geometries and facets. |
| `react_native` | mobile_ui | CRITICAL. Implement React Native components, navigation and mobile state. |
| `flutter` | mobile_ui | CRITICAL. Implement Flutter widgets, navigation and application state. |
| `jetpack_compose` | mobile_ui | CRITICAL. Implement Compose screens, navigation and observable state. |

Browser language is independently assessed for vanilla web UI, and represented through the framework task when a web UI framework is selected. Server SQL is assessed through the selected relational persistence skill. The SQL query skill is independent in analytics. Complementary visualization, the SQLite analytics query environment, Jupyter, Node.js, Android SDK, CSS aids, and mobile local adapters do not consume standalone slots. The Python analytics template receives a separate NumPy Intermediate skill. For R, ggplot2 visualization and tidyverse data transformation have distinct mappings despite ggplot2 being distributed with the suite.

Future server-validated additional skill definitions can be passed to assembly. Assembly rejects duplicate normalized names, aliases of trusted technologies, and non-additional definitions in that input. Applicable capacity validation checks role, active status and duplicate IDs and enforces 16/6/2 with Optional, or 17/7 without Optional. Results retain the mandatory skill definitions, and capacity failures report the contributing IDs and removable stack contributors where available. Contextual additional-skill findings classify recognized aliases, role and stack skills, supporting technology, distinct additional skills, unknown technology, and irrelevant or conflicting input. AI findings are advisory and never add an applicable or persisted skill.

## API contracts and examples

All endpoints under `/api/technical-catalogue` require existing bearer auth. Retrieval returns 404 for an unknown role, malformed bodies produce 422, processed decisions return 200, and retryable contextual failures produce 503. Business rejections and clarification are explicit result statuses. No route accesses a database session.

| Method and suffix | Contract |
|---|---|
| GET `/roles/{role_id}/technologies` | Technology version, role, ordered definitions with aliases, category, purposes, supported roles, dependencies and assessment mappings, plus self-rating metadata. |
| GET `/roles/{role_id}/recommended-stacks` | Versioned templates for the role, purpose assignments, required and optional technology definitions, prerequisites and capability list. |
| POST `/stack-recommendations` | Role, preference map and optional role-skill ratings. Returns ordered recommendations, clarification IDs, willingness-to-learn IDs, optional conflicts, excluded templates and explanations, rating notices, issues and versions. |
| POST `/validate-stack` | Role, optional domain, ordered technology choices with optional purpose assignments, preferences, optional skill ratings, explanation and additional skill inputs. Returns normalized candidate, deterministic issues/capacity, contextual state, overall status, any independently checked correction, applicable skill preview and mappings where valid, versions and confirmation requirement. |

For example, submitting `{"role_id":"backend_developer","technologies":[{"technology":"Python"},{"technology":"FastAPI"},{"technology":"Postgres"}],"preferences":{"Python":1,"FastAPI":1,"Postgres":1}}` normalizes `Postgres` to `postgresql`, recognizes template `python_backend`, and returns `status: ACCEPTED`, `contextual.state: NOT_REQUIRED`, `deterministic.capacity_valid: true`, and `confirmation_required: true`, with an 11-skill preview. Omitting the PostgreSQL preference yields `CLARIFICATION_REQUIRED` with `missing_preferences: ["postgresql"]`. A provider outage returns HTTP 503 with a detail object such as `{"code":"PROVIDER_UNAVAILABLE","message":"Contextual review is temporarily unavailable. Retry the same candidate.","retryable":true}`.

## Test execution and regression results

Exact PowerShell command run from the repository root:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider backend/tests/test_technology_stacks.py backend/tests/test_technical_skill_catalogue.py backend/tests/test_technical_catalogue_routes.py backend/tests/test_technical_domain_catalog.py backend/tests/test_technical_profile_service.py backend/tests/test_technical_profile_routes.py backend/tests/test_student_skill_validation.py backend/tests/test_domain_aware_baseline.py backend/tests/test_assessment_snapshots.py backend/tests/test_assessment_history_projection.py
```

The initial run reported 248 passes and one failure because the mismatched-domain fixture supplied Web Development, the valid domain for Backend Developer. Corrected that fixture to Data Analytics and added a stalled-provider deadline test. The final run completed with **250 passed** (67 new Step 1.4 tests and 183 regressions) in 3.15 seconds. Pytest reported 29 dependency deprecation warnings and a pytest-asyncio fixture scope startup warning. The isolated HTTP tests used Windows loopback for the in-process event loop. Tests covered catalogue integrity, all templates, preferences, constraint conflicts, complementary technologies, provider outcomes and errors, untrusted input, correction revalidation, capacity and assembled skills, authentication and legacy route contracts. No live database or Gemini calls ran.

## Limitations, design conflicts and deferred work

All 14 templates fit the finalized matrices, with no recommended template capacity conflict. Resource prerequisites are catalogue assumptions about local installations, not probes of a student's environment. Custom combinations outside the curated set need live contextual review when deterministic requirements are met. Live Gemini behavior remains unverified. Unknown technology approval requires new trusted deterministic support. Advisory additional-skill findings await a later validated selection and persistence flow. No migrations, stored profiles or ratings, frontend, baseline allocation or scoring, internship generation, or stack locking were changed.

## Final Git working tree

Tracked modifications are `backend/app/main.py` for this step and the previously modified `backend/app/api/routes/students.py` and `backend/app/services/technical_domain_catalog.py`. New untracked Step 1.4 files are the route, schema, three technology services, tests and this report. Earlier untracked catalogue schemas/services, tests and reports remain present. No commit or push was made.

## Acceptance checklist

- [x] Independent versioned technology master and role templates.
- [x] Deterministic recommendations, normalization, dependency and role compatibility validation.
- [x] Independent contextual review contract and recoverable provider failures, tested with doubles.
- [x] Stable applicable skill assembly with unchanged baseline capacities and verified template feasibility.
- [x] Authenticated catalogue, recommendation and validation endpoints, with prior APIs preserved.
- [x] Isolated tests and regressions executed; full catalogue, capacities and limitations recorded.
- [x] Step 1.4 ends here. Step 1.5 awaits review.

