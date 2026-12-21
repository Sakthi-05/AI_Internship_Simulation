# Automated test observations

These are the completion summaries captured from the runs, not reconstructed full logs.

- Backend: `python -m pytest tests -q --tb=short --disable-warnings` against a dedicated disposable PostgreSQL cluster. **784 passed, 3768 warnings in 250.00 seconds**. No skips were reported.
- Frontend: `node --test` over the `src` JavaScript test files. **39 passed, 0 failed, 0 skipped**, 1.28 seconds reported by Node.
- Frontend production build: `npm run build` completed successfully. Vite reported build time **2.14 seconds** and warned about a JavaScript chunk larger than 500 KB.
- After adding the experiment tools: `python -m pytest tests/test_evaluation_revalidation.py tests/test_phase82_evidence.py -q --tb=short --disable-warnings`. **14 passed in 0.43 seconds**. Experiment scripts also passed `py_compile`.

The full suite was run after the production prompt and compatibility changes and before the subsequent experiment-only scripts and tests were added. The focused run covers those later additions. Full console logs were not captured to files; these summaries should not be represented as complete logs.
