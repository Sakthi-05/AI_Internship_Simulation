# FastAPI backend foundation

This beginner project separates configuration, database sessions and routes. Its health endpoint reports that the process can respond; it does not check PostgreSQL connectivity.

Create and activate a virtual environment, then install dependencies with `python -m pip install -r requirements.txt`. Configure PostgreSQL with the `APP_DATABASE_URL` environment variable, for example `postgresql+psycopg://USER:PASSWORD@localhost:5432/internship`. Supply actual credentials through your environment, never in the submitted archive. Configure browser origins with `APP_ALLOWED_ORIGINS` as a JSON array when necessary.

Run `uvicorn app.main:app --reload` from this directory and open `/health`. The database module supplies a SQLAlchemy engine, session factory and dependency. Import it when a route needs database access; the health check does not open a database connection. PostgreSQL and the target database must be provisioned separately.

Run `python -m pytest tests -q` to check the health route. If setup fails, verify the active virtual environment and installed dependencies. Do not commit environment files or credentials.

Verification in the supplied Python environment: `1 passed` for the health endpoint test. The test uses FastAPI's in-process test client and does not connect to PostgreSQL.
