"""Trusted technology definitions and curated stack templates."""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from app.services.technical_domain_catalog import get_role
from app.services.technical_skill_catalogue import SkillImportance


TECHNOLOGY_CATALOGUE_VERSION = "1.1.0"

FRONTEND = "frontend_developer"
BACKEND = "backend_developer"
FULL_STACK = "full_stack_developer"
ANALYTICS = "data_analyst"
MOBILE = "mobile_app_developer"


class Category(StrEnum):
    PROGRAMMING_LANGUAGE = "programming_language"
    MARKUP_LANGUAGE = "markup_language"
    STYLING_LANGUAGE = "styling_language"
    RUNTIME = "runtime_environment"
    FRONTEND_FRAMEWORK = "frontend_framework_or_library"
    BACKEND_FRAMEWORK = "backend_framework"
    MOBILE_FRAMEWORK = "mobile_framework"
    DATABASE = "database"
    QUERY_LANGUAGE = "query_language"
    DATA_PROCESSING = "data_processing_library"
    DATA_VISUALIZATION = "data_visualization_library"
    ENVIRONMENT = "development_or_analysis_environment"
    SUPPORT = "supporting_library_or_tool"


class Purpose(StrEnum):
    MARKUP = "web_markup"
    STYLE = "web_styling"
    BROWSER_LANGUAGE = "browser_language"
    WEB_UI = "web_ui"
    WEB_STYLE_SUPPORT = "web_style_support"
    SERVER_LANGUAGE = "server_language"
    SERVER_RUNTIME = "server_runtime"
    SERVER_API = "server_api"
    SERVER_STORE = "server_persistence"
    QUERY = "relational_query"
    ANALYSIS_LANGUAGE = "analysis_language"
    ANALYSIS_DATA = "analysis_data_processing"
    NUMERICS = "numerical_analysis"
    VISUALIZATION = "analysis_visualization"
    VISUALIZATION_SUPPORT = "visualization_support"
    NOTEBOOK = "analysis_notebook"
    LOCAL_QUERY_STORE = "local_query_store"
    MOBILE_LANGUAGE = "mobile_language"
    MOBILE_SDK = "mobile_sdk"
    MOBILE_UI = "mobile_ui"
    MOBILE_STORE = "mobile_persistence"


_WEB = (FRONTEND, FULL_STACK)
_SERVER = (BACKEND, FULL_STACK)
PURPOSE_ROLES = MappingProxyType({
    **dict.fromkeys((Purpose.MARKUP, Purpose.STYLE, Purpose.BROWSER_LANGUAGE, Purpose.WEB_UI, Purpose.WEB_STYLE_SUPPORT), _WEB),
    **dict.fromkeys((Purpose.SERVER_LANGUAGE, Purpose.SERVER_RUNTIME, Purpose.SERVER_API, Purpose.SERVER_STORE), _SERVER),
    Purpose.QUERY: (*_SERVER, ANALYTICS),
    **dict.fromkeys((Purpose.ANALYSIS_LANGUAGE, Purpose.ANALYSIS_DATA, Purpose.NUMERICS, Purpose.VISUALIZATION,
                     Purpose.VISUALIZATION_SUPPORT, Purpose.NOTEBOOK, Purpose.LOCAL_QUERY_STORE), (ANALYTICS,)),
    **dict.fromkeys((Purpose.MOBILE_LANGUAGE, Purpose.MOBILE_SDK, Purpose.MOBILE_UI, Purpose.MOBILE_STORE), (MOBILE,)),
})


@dataclass(frozen=True, slots=True)
class Dependency:
    purpose: Purpose
    any_of: tuple[str, ...]
    operational: bool = False


@dataclass(frozen=True, slots=True)
class AssessmentMapping:
    purpose: Purpose
    importance: SkillImportance
    description: str


@dataclass(frozen=True, slots=True)
class Technology:
    id: str
    name: str
    description: str
    category: Category
    purposes: tuple[Purpose, ...]
    display_order: int
    aliases: tuple[str, ...] = ()
    dependencies: tuple[Dependency, ...] = ()
    assessment_mappings: tuple[AssessmentMapping, ...] = ()
    active: bool = True

    @property
    def supported_roles(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(role for purpose in self.purposes for role in PURPOSE_ROLES[purpose]))

    @property
    def exclusive_purposes(self) -> tuple[Purpose, ...]:
        return tuple(purpose for purpose in self.purposes if purpose not in COMPLEMENTARY_PURPOSES)


COMPLEMENTARY_PURPOSES = frozenset({Purpose.VISUALIZATION_SUPPORT, Purpose.MOBILE_STORE})

C = Category
P = Purpose
D = Dependency
CRITICAL = SkillImportance.CRITICAL
INTERMEDIATE = SkillImportance.INTERMEDIATE


def _assessment(purpose: Purpose, description: str, importance: SkillImportance = CRITICAL) -> tuple[AssessmentMapping, ...]:
    return (AssessmentMapping(purpose, importance, description),)


def _technology(
    technology_id: str, name: str, description: str, category: Category, purposes: tuple[Purpose, ...],
    order: int, *, aliases: tuple[str, ...] = (), dependencies: tuple[Dependency, ...] = (),
    assessments: tuple[AssessmentMapping, ...] = (),
) -> Technology:
    if category == C.PROGRAMMING_LANGUAGE:
        assessments = tuple(
            AssessmentMapping(purpose, CRITICAL, f"Use {name} syntax, semantics, data structures and control flow independently of frameworks.")
            for purpose in purposes
        )
    return Technology(technology_id, name, description, category, purposes, order, aliases, dependencies, assessments)


TECHNOLOGIES = (
    _technology("html", "HTML", "Structure and semantics for web pages.", C.MARKUP_LANGUAGE, (P.MARKUP,), 1),
    _technology("css", "CSS", "Styles and responsive layouts for web pages.", C.STYLING_LANGUAGE, (P.STYLE,), 2),
    _technology("javascript", "JavaScript", "Language for browser, server and React Native application logic.", C.PROGRAMMING_LANGUAGE,
                (P.BROWSER_LANGUAGE, P.SERVER_LANGUAGE, P.MOBILE_LANGUAGE), 3, aliases=("JS",)),
    _technology("typescript", "TypeScript", "Typed JavaScript for browser, server and React Native applications.", C.PROGRAMMING_LANGUAGE,
                (P.BROWSER_LANGUAGE, P.SERVER_LANGUAGE, P.MOBILE_LANGUAGE), 4, aliases=("TS",)),
    _technology("react", "React", "Component-based browser UI library.", C.FRONTEND_FRAMEWORK, (P.WEB_UI,), 5,
                aliases=("React.js", "ReactJS"), dependencies=(D(P.BROWSER_LANGUAGE, ("javascript", "typescript")),),
                assessments=_assessment(P.WEB_UI, "Build React component composition, state and interface behavior.")),
    _technology("angular", "Angular", "TypeScript application framework for web interfaces.", C.FRONTEND_FRAMEWORK, (P.WEB_UI,), 6,
                dependencies=(D(P.BROWSER_LANGUAGE, ("typescript",)),),
                assessments=_assessment(P.WEB_UI, "Implement Angular components, templates and dependency injection.")),
    _technology("vue", "Vue.js", "Reactive component framework for browser interfaces.", C.FRONTEND_FRAMEWORK, (P.WEB_UI,), 7,
                aliases=("Vue", "VueJS"), dependencies=(D(P.BROWSER_LANGUAGE, ("javascript", "typescript")),),
                assessments=_assessment(P.WEB_UI, "Implement Vue components, reactivity and application state.")),
    _technology("bootstrap", "Bootstrap", "Responsive CSS components and layout utilities.", C.SUPPORT, (P.WEB_STYLE_SUPPORT,), 8),
    _technology("tailwind_css", "Tailwind CSS", "Utility classes for responsive web styling.", C.SUPPORT, (P.WEB_STYLE_SUPPORT,), 9, aliases=("Tailwind",)),
    _technology("python", "Python", "Language for API services and data analytics.", C.PROGRAMMING_LANGUAGE, (P.SERVER_LANGUAGE, P.ANALYSIS_LANGUAGE), 10),
    _technology("java", "Java", "JVM language for server-side development.", C.PROGRAMMING_LANGUAGE, (P.SERVER_LANGUAGE,), 11),
    _technology("node_js", "Node.js", "JavaScript runtime for server-side applications.", C.RUNTIME, (P.SERVER_RUNTIME,), 12, aliases=("NodeJS", "Node"),
                dependencies=(D(P.SERVER_LANGUAGE, ("javascript", "typescript")),)),
    _technology("fastapi", "FastAPI", "Python framework for typed HTTP APIs.", C.BACKEND_FRAMEWORK, (P.SERVER_API,), 13,
                dependencies=(D(P.SERVER_LANGUAGE, ("python",)),),
                assessments=_assessment(P.SERVER_API, "Implement FastAPI routes, dependency injection and request models.")),
    _technology("django", "Django", "Python web framework with ORM and authentication facilities.", C.BACKEND_FRAMEWORK, (P.SERVER_API,), 14,
                dependencies=(D(P.SERVER_LANGUAGE, ("python",)),),
                assessments=_assessment(P.SERVER_API, "Implement Django views, model integration and request handling.")),
    _technology("flask", "Flask", "Python framework for lightweight HTTP applications.", C.BACKEND_FRAMEWORK, (P.SERVER_API,), 15,
                dependencies=(D(P.SERVER_LANGUAGE, ("python",)),),
                assessments=_assessment(P.SERVER_API, "Implement Flask routing, request handling and service structure.")),
    _technology("express_js", "Express.js", "Node.js framework for routing and middleware.", C.BACKEND_FRAMEWORK, (P.SERVER_API,), 16,
                aliases=("Express", "ExpressJS"), dependencies=(D(P.SERVER_RUNTIME, ("node_js",)), D(P.SERVER_LANGUAGE, ("javascript", "typescript"))),
                assessments=_assessment(P.SERVER_API, "Implement Express routes, middleware and error handling.")),
    _technology("nestjs", "NestJS", "Structured TypeScript server framework for Node.js.", C.BACKEND_FRAMEWORK, (P.SERVER_API,), 17,
                aliases=("Nest.js",), dependencies=(D(P.SERVER_RUNTIME, ("node_js",)), D(P.SERVER_LANGUAGE, ("typescript",))),
                assessments=_assessment(P.SERVER_API, "Implement NestJS modules, controllers and injectable services.")),
    _technology("spring_boot", "Spring Boot", "Java framework for service configuration and HTTP APIs.", C.BACKEND_FRAMEWORK, (P.SERVER_API,), 18,
                aliases=("SpringBoot",), dependencies=(D(P.SERVER_LANGUAGE, ("java",)),),
                assessments=_assessment(P.SERVER_API, "Implement Spring Boot controllers, service wiring and request validation.")),
    _technology("postgresql", "PostgreSQL", "Relational database server for persistence and SQL querying.", C.DATABASE, (P.SERVER_STORE, P.LOCAL_QUERY_STORE), 19,
                aliases=("Postgres",), assessments=_assessment(P.SERVER_STORE, "Implement relational persistence with PostgreSQL queries, constraints and transactions.")),
    _technology("mysql", "MySQL", "Relational database server for persistent application data and SQL queries.", C.DATABASE, (P.SERVER_STORE, P.LOCAL_QUERY_STORE), 20,
                assessments=_assessment(P.SERVER_STORE, "Implement relational persistence with MySQL queries, constraints and transactions.")),
    _technology("sqlite", "SQLite", "Embedded relational database for local SQL and application data.", C.DATABASE, (P.SERVER_STORE, P.LOCAL_QUERY_STORE, P.MOBILE_STORE), 21,
                assessments=_assessment(P.SERVER_STORE, "Implement embedded relational persistence with SQLite queries and transactions.")),
    _technology("mongodb", "MongoDB", "Document database for persistent application data.", C.DATABASE, (P.SERVER_STORE,), 22, aliases=("Mongo",),
                assessments=_assessment(P.SERVER_STORE, "Implement MongoDB document access, indexing and aggregation.")),
    _technology("sql", "SQL", "Declarative language for relational querying and aggregation.", C.QUERY_LANGUAGE, (P.QUERY,), 23,
                assessments=_assessment(P.QUERY, "Query and aggregate data with SQL joins, predicates and grouping.")),
    _technology("r", "R", "Language for statistical computing and analysis.", C.PROGRAMMING_LANGUAGE, (P.ANALYSIS_LANGUAGE,), 24),
    _technology("pandas", "Pandas", "Python library for tabular data preparation and analysis.", C.DATA_PROCESSING, (P.ANALYSIS_DATA,), 25,
                dependencies=(D(P.ANALYSIS_LANGUAGE, ("python",)),),
                assessments=_assessment(P.ANALYSIS_DATA, "Use Pandas indexing, joins and transformations to prepare tabular data.")),
    _technology("numpy", "NumPy", "Python library for array operations and numerical analysis.", C.DATA_PROCESSING, (P.NUMERICS,), 26,
                dependencies=(D(P.ANALYSIS_LANGUAGE, ("python",)),),
                assessments=_assessment(P.NUMERICS, "Apply NumPy array shapes, vectorization and numerical operations.", INTERMEDIATE)),
    _technology("matplotlib", "Matplotlib", "Python library for plotting analytical results.", C.DATA_VISUALIZATION, (P.VISUALIZATION,), 27,
                dependencies=(D(P.ANALYSIS_LANGUAGE, ("python",)),),
                assessments=_assessment(P.VISUALIZATION, "Build and interpret Matplotlib figures using axes, labels and plot types.")),
    _technology("seaborn", "Seaborn", "Python statistical visualization library built on Matplotlib.", C.DATA_VISUALIZATION,
                (P.VISUALIZATION, P.VISUALIZATION_SUPPORT), 28,
                dependencies=(D(P.ANALYSIS_LANGUAGE, ("python",)), D(P.VISUALIZATION, ("matplotlib",), operational=True)),
                assessments=_assessment(P.VISUALIZATION, "Build and interpret Seaborn statistical visualizations.")),
    _technology("plotly", "Plotly", "Library for interactive figures in Python or R.", C.DATA_VISUALIZATION,
                (P.VISUALIZATION, P.VISUALIZATION_SUPPORT), 29, dependencies=(D(P.ANALYSIS_LANGUAGE, ("python", "r")),),
                assessments=_assessment(P.VISUALIZATION, "Build interactive Plotly visualizations and configure their encodings.")),
    _technology("tidyverse", "tidyverse", "R package suite for structured data preparation and exploration.", C.DATA_PROCESSING, (P.ANALYSIS_DATA,), 30,
                dependencies=(D(P.ANALYSIS_LANGUAGE, ("r",)),),
                assessments=_assessment(P.ANALYSIS_DATA, "Prepare and transform tabular data with tidyverse manipulation tools.")),
    _technology("ggplot2", "ggplot2", "R visualization library based on layered graphics.", C.DATA_VISUALIZATION, (P.VISUALIZATION,), 31,
                dependencies=(D(P.ANALYSIS_LANGUAGE, ("r",)),),
                assessments=_assessment(P.VISUALIZATION, "Create ggplot2 graphics using aesthetics, geometries and facets.")),
    _technology("jupyter_notebook", "Jupyter Notebook", "Local notebook environment for running and explaining analyses.", C.ENVIRONMENT, (P.NOTEBOOK,), 32,
                aliases=("Jupyter",), dependencies=(D(P.ANALYSIS_LANGUAGE, ("python", "r")),)),
    _technology("react_native", "React Native", "Framework for building mobile screens with React components.", C.MOBILE_FRAMEWORK, (P.MOBILE_UI,), 33,
                aliases=("ReactNative",), dependencies=(D(P.MOBILE_LANGUAGE, ("javascript", "typescript")),),
                assessments=_assessment(P.MOBILE_UI, "Implement React Native components, navigation and mobile state.")),
    _technology("dart", "Dart", "Programming language used by Flutter.", C.PROGRAMMING_LANGUAGE, (P.MOBILE_LANGUAGE,), 34),
    _technology("flutter", "Flutter", "Mobile UI toolkit with widgets and Dart application logic.", C.MOBILE_FRAMEWORK, (P.MOBILE_UI,), 35,
                dependencies=(D(P.MOBILE_LANGUAGE, ("dart",)),),
                assessments=_assessment(P.MOBILE_UI, "Implement Flutter widgets, navigation and application state.")),
    _technology("kotlin", "Kotlin", "Programming language for native Android applications.", C.PROGRAMMING_LANGUAGE, (P.MOBILE_LANGUAGE,), 36),
    _technology("android_sdk", "Android SDK", "Toolchain and platform APIs for local Android development.", C.ENVIRONMENT, (P.MOBILE_SDK,), 37,
                dependencies=(D(P.MOBILE_LANGUAGE, ("kotlin",)),)),
    _technology("jetpack_compose", "Jetpack Compose", "Declarative Kotlin toolkit for native Android UI.", C.MOBILE_FRAMEWORK, (P.MOBILE_UI,), 38,
                aliases=("Compose",), dependencies=(D(P.MOBILE_LANGUAGE, ("kotlin",)), D(P.MOBILE_SDK, ("android_sdk",))),
                assessments=_assessment(P.MOBILE_UI, "Implement Compose screens, navigation and observable state.")),
)

TECHNOLOGIES_BY_ID = MappingProxyType({item.id: item for item in TECHNOLOGIES})
_ALIASES = {
    label.casefold(): item.id
    for item in TECHNOLOGIES
    for label in (item.id, item.name, *item.aliases)
}


def resolve_technology(value: str) -> Technology | None:
    return TECHNOLOGIES_BY_ID.get(_ALIASES.get(value.strip().casefold()))


def technologies_for_role(role_id: str) -> tuple[Technology, ...]:
    return tuple(item for item in TECHNOLOGIES if item.active and role_id in item.supported_roles)


def domain_id_for_role(role_id: str) -> str | None:
    role = get_role(role_id)
    return role.domain_id if role and role.active else None


WEB_CAPABILITIES = ("browser_ui", "reusable_ui", "interactive_state", "api_integration", "navigation", "responsive_interfaces")
SERVER_CAPABILITIES = ("server_implementation", "api_development", "data_persistence", "business_logic", "authentication", "authorization")
ROLE_CAPABILITIES = MappingProxyType({
    FRONTEND: WEB_CAPABILITIES,
    BACKEND: SERVER_CAPABILITIES,
    FULL_STACK: (*WEB_CAPABILITIES, *SERVER_CAPABILITIES, "client_server_integration"),
    ANALYTICS: ("data_preparation", "data_cleaning", "querying", "data_transformation", "statistical_analysis", "exploration", "visualization", "reporting"),
    MOBILE: ("mobile_ui", "screen_navigation", "state_management", "api_integration", "local_data_persistence"),
})


@dataclass(frozen=True, slots=True)
class StackTemplate:
    id: str
    name: str
    role_id: str
    description: str
    assignments: tuple[tuple[str, Purpose], ...]
    optional_technology_ids: tuple[str, ...]
    display_order: int
    supporting_prerequisites: tuple[str, ...] = ()
    active: bool = True

    @property
    def required_technology_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(technology_id for technology_id, _ in self.assignments))

    @property
    def supported_capabilities(self) -> tuple[str, ...]:
        return ROLE_CAPABILITIES[self.role_id]


def _web(language: str, framework: str) -> tuple[tuple[str, Purpose], ...]:
    return (("html", P.MARKUP), ("css", P.STYLE), (language, P.BROWSER_LANGUAGE), (framework, P.WEB_UI))


def _server(language: str, framework: str, database: str, runtime: str | None = None) -> tuple[tuple[str, Purpose], ...]:
    runtime_assignments = ((runtime, P.SERVER_RUNTIME),) if runtime else ()
    return ((language, P.SERVER_LANGUAGE), *runtime_assignments, (framework, P.SERVER_API), (database, P.SERVER_STORE))


_WEB_SUPPORT = ("bootstrap", "tailwind_css")
_MOBILE_PREREQUISITES = ("Local Android toolchain and emulator or an available Android device.",)
TEMPLATES = (
    StackTemplate("react_frontend", "React frontend", FRONTEND, "Component-based frontend in JavaScript.", _web("javascript", "react"), _WEB_SUPPORT, 1),
    StackTemplate("angular_frontend", "Angular frontend", FRONTEND, "Structured TypeScript frontend.", _web("typescript", "angular"), _WEB_SUPPORT, 2),
    StackTemplate("vue_frontend", "Vue frontend", FRONTEND, "Reactive JavaScript frontend.", _web("javascript", "vue"), _WEB_SUPPORT, 3),
    StackTemplate("python_backend", "Python backend", BACKEND, "FastAPI services with relational persistence.", _server("python", "fastapi", "postgresql"), ("sql",), 1),
    StackTemplate("java_backend", "Java backend", BACKEND, "Spring Boot services with relational persistence.", _server("java", "spring_boot", "mysql"), ("sql",), 2),
    StackTemplate("javascript_backend", "JavaScript backend", BACKEND, "Express services with document persistence.", _server("javascript", "express_js", "mongodb", "node_js"), (), 3),
    StackTemplate("react_python", "React and Python", FULL_STACK, "React UI and a separate FastAPI service.",
                  _web("javascript", "react") + _server("python", "fastapi", "postgresql"), (*_WEB_SUPPORT, "sql"), 1),
    StackTemplate("mern", "MERN", FULL_STACK, "React UI and Express service with MongoDB.",
                  _web("javascript", "react") + _server("javascript", "express_js", "mongodb", "node_js"), _WEB_SUPPORT, 2),
    StackTemplate("angular_java", "Angular and Java", FULL_STACK, "Angular UI and Spring Boot service.",
                  _web("typescript", "angular") + _server("java", "spring_boot", "mysql"), (*_WEB_SUPPORT, "sql"), 3),
    StackTemplate("python_analytics", "Python analytics", ANALYTICS, "Tabular and statistical analysis with local SQLite queries.",
                  (("python", P.ANALYSIS_LANGUAGE), ("sql", P.QUERY), ("pandas", P.ANALYSIS_DATA), ("numpy", P.NUMERICS),
                   ("matplotlib", P.VISUALIZATION), ("sqlite", P.LOCAL_QUERY_STORE)), ("seaborn", "plotly", "jupyter_notebook"), 1,
                  ("Load local dataset fixtures into SQLite for SQL activities.",)),
    StackTemplate("r_analytics", "R analytics", ANALYTICS, "R analysis and visualization with local SQLite queries.",
                  (("r", P.ANALYSIS_LANGUAGE), ("sql", P.QUERY), ("tidyverse", P.ANALYSIS_DATA), ("ggplot2", P.VISUALIZATION),
                   ("sqlite", P.LOCAL_QUERY_STORE)), ("plotly", "jupyter_notebook"), 2,
                  ("Use a local SQLite client or R SQLite adapter to query dataset fixtures.",)),
    StackTemplate("react_native_mobile", "React Native", MOBILE, "Mobile UI and API workflows in JavaScript.",
                  (("javascript", P.MOBILE_LANGUAGE), ("react_native", P.MOBILE_UI)), ("sqlite",), 1,
                  (*_MOBILE_PREREQUISITES, "Use a local React Native persistence adapter such as AsyncStorage.")),
    StackTemplate("flutter_mobile", "Flutter", MOBILE, "Dart widgets and local app data.",
                  (("dart", P.MOBILE_LANGUAGE), ("flutter", P.MOBILE_UI)), ("sqlite",), 2,
                  (*_MOBILE_PREREQUISITES, "Use app-sandbox file storage or an explicitly selected local database adapter.")),
    StackTemplate("native_android", "Native Android", MOBILE, "Kotlin Android application with Compose UI.",
                  (("kotlin", P.MOBILE_LANGUAGE), ("android_sdk", P.MOBILE_SDK), ("jetpack_compose", P.MOBILE_UI)), ("sqlite",), 3,
                  (*_MOBILE_PREREQUISITES, "Use Android app-local files or preferences for persistence.")),
)


def templates_for_role(role_id: str) -> tuple[StackTemplate, ...]:
    return tuple(template for template in TEMPLATES if template.active and template.role_id == role_id)
