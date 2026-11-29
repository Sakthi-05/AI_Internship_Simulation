# Bugfix 01 · Gemini authentication

## Confirmed cause

Google rejected the configured Gemini authorization key on the Generative Language API. The metadata probe returned HTTP 401, `UNAUTHENTICATED`, and `ACCESS_TOKEN_TYPE_UNSUPPORTED`. Google also rejected a minimal native generation request. This identifies a provider-side credential acceptance issue. The response does not establish why Google rejected this specific key or whether a project or service-account setting is involved.

In the backend-directory probe, the loaded key matched `backend/.env`. No key or model process override was set in that shell, and the key had no outer whitespace or example-placeholder match. No listener was present on port 8000, so the environment of the process that originally produced the log could not be inspected. The existing launcher switches to `backend/`. Independently, the old settings used a relative dotenv path, which could miss `backend/.env` from a repository-root launch. The captured live 401 was reproduced with the file key loaded.

At committed HEAD `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`, the transport already sent the key in `x-goog-api-key` to the same native endpoint. Phase 1 changed generation payload, budget and logging. It retained authentication. The read-only metadata request rejected the same credential without the Phase 1 generation payload. Google lists `gemini-3.5-flash-lite` as valid. Access for this key cannot be verified until authentication succeeds. [Google API keys](https://aistudio.google.com/docs/api-key), [Google model catalogue](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)

## Changes

- `backend/app/core/config.py` resolves the backend dotenv file independently of working directory. Direct process variables retain precedence.
- `backend/app/services/ai/ai_service.py` recognizes v2 HTTP 401 as a sanitized authentication failure without retrying it. The cached Gemini client now also respects changes to the resolved key.
- `backend/app/services/baseline_generation.py` returns the recoverable `provider_authentication_failed` reason from either generation or independent verification. Publication still requires both successful operations.
- `backend/tests/test_gemini_configuration.py`, `test_baseline_generation.py` and `test_phase1_baseline_e2e.py` cover file discovery, overrides, client cache, stage-specific 401s without secret logging or publication, and persisted failure followed by controlled recovery.

## Verification

| Check | Result |
|---|---|
| Live configured model metadata | HTTP 401, `UNAUTHENTICATED`, `ACCESS_TOKEN_TYPE_UNSUPPORTED` |
| Live minimal generation with Phase 1 request shape | HTTP 401 before a candidate was returned |
| Actual baseline service after fix, launched from repository root | Loaded the backend dotenv key. One failed generation cycle returned `provider_authentication_failed`. No snapshot was produced. |
| Live independent verification | Blocked at authentication before generation, so the verifier received no live request |
| Focused backend suite including disposable PostgreSQL | 153 passed. Covered both authentication failure stages and a persisted failure with same-attempt retry. |
| Existing Gemini overload retry suite | 4 passed against mocked HTTP |

Tests used the existing virtual environment, with `GEMINI_API_KEY` explicitly empty for fixture runs.

```powershell
$env:PHASE16_TEST_DATABASE_URL = 'postgresql+psycopg://phase16@127.0.0.1:56418/aiwse_phase16_test'
$env:GEMINI_API_KEY = ''
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --tb=short backend/tests/test_gemini_configuration.py backend/tests/test_baseline_generation.py backend/tests/test_baseline_allocation.py backend/tests/test_baseline_scoring.py backend/tests/test_baseline_lifecycle_unit.py backend/tests/test_technology_stacks.py backend/tests/test_phase1_baseline_e2e.py
exit $LASTEXITCODE
```

```powershell
$env:TEST_DATABASE_URL = 'postgresql+psycopg://phase16@127.0.0.1:56418/aiwse_gemini_retry_test'
$env:GEMINI_API_KEY = ''
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --tb=short tests/test_gemini_overload_retry.py
exit $LASTEXITCODE
```

The configured credential and model were left unchanged. Live generation and independent verification remain blocked until Google accepts a credential authorized for this project's Gemini API. If the credential configuration changes, restart the backend to reload settings before retrying the same assessment.


## Subsequent regression verification

The same credential was rejected again with a sanitized HTTP 401 during the later versioned-workflow transport smoke test. The final backend run passed 674 tests, including the authentication regressions and controlled five-role workflow checks. Three existing legacy dynamic-task fixture failures were outside this bugfix. The separate Gemini overload suite passed all four cases again. No credential or model was changed.
