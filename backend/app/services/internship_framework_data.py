"""Fixed objectives and evidence opportunities for each role's ordered slots."""

FRONTEND_SLOTS = """
Set up the frontend project|A runnable application shell|project_readme source_code|TC08
Build semantic page structure|A page with meaningful landmarks and controls|ui_component|TC01
Implement reusable UI components|Components with clear responsibilities and interfaces|ui_component|TC01|component_architecture ui_implementation
Implement responsive layouts|A layout that works across supported viewport sizes|ui_component|TC03|responsive_design
Integrate navigation and initial views|Connected views with working client routes|source_code|TC02|client_side_routing
Implement application state management|Consistent shared state and appropriate browser persistence|source_code|TC02|state_management browser_storage
Handle forms and user input|A form with validation and actionable feedback|ui_component|TC03|form_handling
Integrate an API|A client feature wired to the documented service contract|source_code|TC02|api_integration
Render dynamic data|Views that render data and empty states correctly|ui_component|TC07|ui_implementation
Build an integrated frontend feature|A complete user workflow spanning components and state|source_code|TC01|state_management
Handle failures and loading|Clear loading, failure and recovery behavior|ui_component|TC07|api_integration
Improve accessibility|Keyboard-accessible controls and accessible labels|ui_component|TC03|web_accessibility
Resolve a frontend defect|A documented diagnosis, fix and reproduction check|test_artifact|TC04
Test frontend behavior|Tests covering representative user interactions|test_artifact|TC03
Refine maintainability and performance|Simpler components and evidence of reduced avoidable work|source_code|TC06|component_architecture
Integrate frontend features|Coherent user flows across integrated views|source_code|TC02
Verify state and navigation consistency|Predictable route and state behavior across transitions|test_artifact|TC03|client_side_routing
Handle interface edge cases|Safe rendering and state recovery for atypical input|source_code|TC05 TC07
Refine the final interface|A consistent, responsive and accessible interface|ui_component|TC01|web_accessibility responsive_design
Document the frontend handoff|Instructions for setup, operation and known limitations|project_readme|TC08
""".strip().splitlines()

BACKEND_SLOTS = """
Set up backend architecture|A runnable service with clear module boundaries|project_readme source_code|TC08
Design the data model|A schema with explicit entities and constraints|database_schema|TC02|database_design
Set up persistence|A reproducible database setup and working data access|configuration|TC01|data_access
Implement an initial API|A working endpoint with predictable responses|source_code|TC01|api_development
Validate input and implement persistent operations|Validated writes that preserve data integrity|source_code|TC03|data_validation database_transactions
Implement core CRUD|Endpoints supporting the resource lifecycle|source_code|TC02|data_access
Implement business rules|Consistent service logic for domain constraints|source_code|TC02|business_logic
Implement authentication|Identity checks and secure credential handling|source_code|TC05|authentication
Enforce authorization|Ownership and permissions enforced at service boundaries|source_code|TC05|authorization
Integrate the backend feature|A service workflow that combines routes, rules and persistence|source_code|TC01
Implement error handling and logging|Consistent failure responses and sanitized diagnostics|source_code|TC07
Improve security and data protection|Evidence of protected data and access boundaries|test_artifact|TC05|authorization
Resolve a backend defect|A documented diagnosis, fix and reproduction check|test_artifact|TC04
Test API behavior|Tests covering success paths, validation and service errors|test_artifact|TC03|api_development
Improve efficiency and reliability|Evidence of less avoidable work and predictable failure behavior|source_code|TC06
Integrate backend modules|A coherent service spanning the required modules|source_code|TC02
Enforce data integrity and business constraints|Reliable constraints for coordinated changes|database_schema|TC03|database_transactions business_logic
Handle backend edge cases|Stable behavior for atypical requests or data|source_code|TC07|data_validation
Refine the backend|Reviewable service code and reproducible configuration|source_code|TC01
Document the backend API|Documented endpoints, authentication and operational setup|api_contract|TC08|api_documentation
""".strip().splitlines()

FULL_STACK_SLOTS = """
Set up full stack architecture|Runnable client, service and documented project boundaries|architecture_description source_code|TC08
Build the database foundation|A schema that supports required application workflows|database_schema|TC02|database_design
Implement an initial backend API|A working service contract for the client|source_code|TC01|api_development
Implement the initial frontend|A usable interface structured into reusable components|ui_component|TC01|ui_implementation component_architecture
Connect frontend and backend|A client view that exchanges data with the service|source_code|TC02|client_server_integration
Implement backend features|Server-side rules supporting the project feature|source_code|TC02|business_logic
Build an interactive frontend feature|A responsive interface that captures and validates user input|ui_component|TC03|form_handling responsive_design
Implement end-to-end data operations|Updates that persist and appear consistently in the client|source_code|TC03|state_management client_server_integration
Integrate authentication and sessions|Sign-in, sign-out, access enforcement and session expiry behavior|source_code|TC05|authentication_and_authorization session_management
Integrate full stack features|A workflow spanning navigation, service and persistence|source_code|TC02|client_side_routing
Handle cross-layer validation and errors|Shared input contracts and actionable failure feedback|source_code|TC07|data_validation
Improve security and access control|Evidence of enforcement across client and server boundaries|test_artifact|TC05|authentication_and_authorization
Resolve a cross-layer defect|A documented diagnosis and fix traced across the application|test_artifact|TC04
Test integrated workflows|Tests covering representative client and service behavior|test_artifact|TC03
Refine reliability and efficiency|Evidence of reduced unnecessary operations and stable behavior|source_code|TC06
Integrate the complete application|A cohesive application spanning the required workflows|source_code|TC01
Verify cross-layer data consistency|Consistent handling of state and persistence across updates|test_artifact|TC03|state_management
Handle end-to-end edge cases|Predictable behavior when representative workflows fail|source_code|TC07
Refine the final application|A coherent and maintainable final interface and service|source_code|TC01
Document the full stack handoff|Instructions for setup, application use, and known limits|project_readme|TC08
""".strip().splitlines()

DATA_SLOTS = """
Understand the problem and dataset|A data inventory and clear analytical questions|dataset_metadata|TC02
Load and inspect the data|A repeatable import with an initial data profile|data_preparation_script|TC01|data_preparation
Assess data quality|An inventory of quality issues and validation criteria|technical_document|TC03|data_quality_validation
Clean the dataset|A repeatable cleaning process with recorded decisions|data_preparation_script|TC01|data_cleaning
Prepare structured data|A documented analysis-ready dataset structure|data_preparation_script|TC08|data_preparation
Explore data with SQL|Queries that retrieve and characterize relevant records|source_code|TC02|data_querying
Transform the data|Reproducible derived fields and standardized values|data_preparation_script|TC01|data_transformation
Merge and aggregate datasets|Validated joins and summaries at the intended granularity|analytical_notebook|TC03|data_aggregation
Perform statistical analysis|Results from appropriate methods with stated assumptions|analytical_notebook|TC02|statistical_analysis
Develop analytical metrics|Defined measures with checked calculation rules|analytical_notebook|TC03|data_aggregation
Treat missing values and outliers|Documented treatment and evidence of its effects|data_preparation_script|TC07|data_cleaning
Correct data validation errors|Reproducible checks and a verified correction|test_artifact|TC04|data_quality_validation
Explore and visualize patterns|Charts backed by exploratory findings|visualization|TC02|exploratory_data_analysis data_visualization
Protect data and improve reproducibility|Documented data safeguards and repeatable analysis|technical_document|TC05 TC08
Refine analysis efficiency|Evidence of less avoidable processing while preserving results|analytical_notebook|TC06
Integrate the analytical workflow|A reproducible pipeline from source to findings|analytical_notebook|TC01
Visualize the findings|Accurate charts matched to the analytical questions|visualization|TC01|data_visualization
Interpret findings and limitations|Evidence-based conclusions with explicit uncertainty|technical_document|TC02|analytical_interpretation
Make evidence-based recommendations|Recommendations traceable to the analyses|technical_document|TC02|analytical_interpretation
Document the reproducible analysis|A report with methods, findings and reproduction instructions|technical_document|TC08|analytical_reporting
""".strip().splitlines()

MOBILE_SLOTS = """
Set up mobile application architecture|A runnable app with documented local setup|project_readme source_code|TC08
Implement the initial screen|A touch-friendly screen that presents required content|ui_component|TC01|mobile_ui_implementation
Build reusable mobile UI components|Components with reusable layouts and inputs|ui_component|TC01|mobile_ui_implementation
Implement screen navigation|Predictable routes, parameters and back behavior|source_code|TC02|screen_navigation
Implement initial application state|Consistent state across screen interactions|source_code|TC02|state_management
Build an interactive mobile feature|A complete touch-driven feature flow|source_code|TC01
Handle forms and input|Mobile controls with validation and actionable feedback|ui_component|TC03|form_handling
Implement local persistence|App-local data that survives appropriate lifecycle transitions|source_code|TC03|local_data_persistence
Integrate an API|A mobile feature with documented service integration|source_code|TC02|api_integration
Integrate mobile features|A workflow across screens and local or remote data|source_code|TC01
Handle asynchronous work and errors|Responsive UI with predictable network failure behavior|source_code|TC07|asynchronous_operations
Improve mobile authentication and security|Protected session data and safe permission behavior where relevant|source_code|TC05|application_permissions
Resolve a mobile defect|A documented diagnosis, fix and reproduction check|test_artifact|TC04
Test mobile behavior|Evidence for representative UI and lifecycle behavior|test_artifact|TC03|application_lifecycle
Refine responsive layouts and resource use|Usable layouts across sizes with evidence of efficient resource use|ui_component|TC06|responsive_mobile_layouts
Integrate cross-screen features|Coherent flows that span screens and navigation|source_code|TC02|screen_navigation
Verify state consistency|Stable state across navigation, backgrounding and resume|test_artifact|TC03|state_management application_lifecycle
Handle mobile edge cases|Predictable behavior under representative device or network failures|source_code|TC07
Refine the mobile application|Consistent layouts, feedback and feature behavior|ui_component|TC01|responsive_mobile_layouts
Document the mobile handoff|Instructions for local setup, feature use and known limitations|project_readme|TC08
""".strip().splitlines()
