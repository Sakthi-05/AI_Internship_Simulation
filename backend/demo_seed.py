"""Offline, guarded demo data builder. Run from the backend directory."""
from argparse import ArgumentParser
from getpass import getpass
from ipaddress import ip_interface
import json
import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


DATABASE = "ai_internship_demo"
TRACKS = (
    "full_stack_developer", "frontend_developer", "backend_developer",
    "data_analyst", "mobile_app_developer",
)


def target():
    value = os.environ.get("DEMO_DATABASE_URL")
    if not value:
        raise SystemExit("Set DEMO_DATABASE_URL explicitly to the dedicated demo database.")
    return validate_target(make_url(value))


def validate_target(url):
    if (url.drivername != "postgresql+psycopg" or url.host not in {"127.0.0.1", "::1"}
            or url.database != DATABASE or url.query or not url.username):
        raise SystemExit("Refusing target. Use postgresql+psycopg on a loopback IP with database ai_internship_demo and no URL options.")
    return url


def verify_server(connection, url):
    database, server, client, port = connection.execute(text(
        "select current_database(), inet_server_addr()::text, inet_client_addr()::text, inet_server_port()"
    )).one()
    if database != DATABASE or not server or not client:
        raise RuntimeError("Connected PostgreSQL identity does not match the authorized local demo database.")
    server_ip, client_ip = (ip_interface(address).ip for address in (server, client))
    if server_ip.is_loopback and client_ip.is_loopback:
        return

    # Docker Desktop publishes a local TCP port but PostgreSQL sees the
    # container address and bridge gateway. Confirm that exact mapping.
    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, stderr=subprocess.DEVNULL, timeout=5).strip()

    try:
        endpoint = os.environ.get("DOCKER_HOST") or docker(
            "context", "inspect", "--format", "{{.Endpoints.docker.Host}}",
        )
        if not endpoint.startswith(("npipe://", "unix://")):
            raise ValueError("Docker endpoint is not local.")
        containers = docker("ps", "--filter", f"publish={port}", "--format", "{{.ID}}").splitlines()
        for container in containers:
            network = json.loads(docker("inspect", "--format", "{{json .NetworkSettings}}", container))
            bindings = network["Ports"].get(f"{port}/tcp") or []
            published = any(binding["HostPort"] == str(url.port or 5432)
                            and binding["HostIp"] in {url.host, "0.0.0.0", "::"} for binding in bindings)
            if published and any(values.get("IPAddress") == str(server_ip) and values.get("Gateway") == str(client_ip)
                                 for values in network["Networks"].values()):
                return
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        pass
    raise RuntimeError("PostgreSQL is neither loopback nor a verified locally published container.")


def run(url, track, student_password, admin_password, verify_only=False):
    validate_target(url)
    if track not in TRACKS:
        raise ValueError("Track is not enabled for this phase.")
    # Configure before importing any application module or Alembic environment.
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False), GEMINI_API_KEY="", LIVE_INTERNSHIP_GEMINI="0")
    if any(name in sys.modules for name in ("app.core.config", "app.core.database", "app.main")):
        raise RuntimeError("Run the seeder in a fresh Python process.")
    engine = create_engine(url, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as guard:
            verify_server(guard, url)
            if not guard.scalar(text("select pg_try_advisory_lock(7319852026)")):
                raise RuntimeError("Another demo seeder is already running.")
            guard.commit()
            from alembic.config import Config
            from alembic.script import ScriptDirectory
            from app.core.config import settings

            if settings.GEMINI_API_KEY or make_url(settings.DATABASE_URL) != url:
                raise RuntimeError("Effective application settings do not match the offline demo target.")
            config = Config(str(Path(__file__).with_name("alembic.ini")))
            config.set_main_option("script_location", str(Path(__file__).with_name("alembic")))
            expected = ScriptDirectory.from_config(config).get_current_head()
            if not guard.scalar(text("select to_regclass('alembic_version') is not null")) or (
                    guard.execute(text("select version_num from alembic_version")).scalars().all() != [expected]):
                raise RuntimeError("Apply Alembic head to the guarded demo database before seeding.")
            guard.commit()
            sys.path.insert(0, str(Path(__file__).with_name("tests")))
            from demo_seed_lifecycle import seed
            seed(engine, track, student_password, admin_password, verify_only)
    finally:
        engine.dispose()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--track", choices=TRACKS, default=TRACKS[0])
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--migrate", action="store_true", help="Apply Alembic head to the guarded demo database and exit.")
    args = parser.parse_args()
    url = target()
    if args.migrate:
        if args.verify_only:
            parser.error("Choose either migration or verification.")
        migrate(url)
        return
    def password(label):
        value = getpass(f"{label} password: ")
        if not 16 <= len(value.encode("utf-8")) <= 72 or value != getpass(f"Confirm {label.lower()} password: "):
            parser.error("Use matching private passwords of 16–72 UTF-8 bytes.")
        return value
    if args.verify_only:
        run(url, args.track, None, None, True)
    else:
        if not sys.stdin.isatty():
            parser.error("Run interactive seeding from a terminal.")
        student = password("Demo student")
        admin = password("Demo administrator") if args.track == TRACKS[0] else None
        if admin is not None and student == admin:
            parser.error("Use different student and administrator passwords.")
        run(url, args.track, student, admin)


def migrate(url):
    validate_target(url)
    from alembic import command
    from alembic.config import Config

    engine = create_engine(url, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as guard:
            verify_server(guard, url)
            if not guard.scalar(text("select pg_try_advisory_lock(7319852026)")):
                raise RuntimeError("Another demo database operation is running.")
            guard.commit()
            os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False), GEMINI_API_KEY="", LIVE_INTERNSHIP_GEMINI="0")
            config = Config(str(Path(__file__).with_name("alembic.ini")))
            config.set_main_option("script_location", str(Path(__file__).with_name("alembic")))
            command.upgrade(config, "head")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
