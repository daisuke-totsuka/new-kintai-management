"""Launch real browser checks or the six live DB support tests with explicit isolation."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
DISABLED_DB = "http://127.0.0.1:1"
NEEDED = ("KINTAI_TEST_SUPABASE_URL", "SUPABASE_KEY", "SECRET_KEY")


def configuration(path):
    env = dict(os.environ, DB_TYPE="supabase", IS_PROD="false", PYTHONIOENCODING="utf-8")
    for name in tuple(env):
        if name.startswith("KINTAI_TEST_"):
            del env[name]
    if not path:
        env.update(SUPABASE_URL=DISABLED_DB, SUPABASE_KEY="offline",
                   SECRET_KEY=secrets.token_hex(32), RUN_BACKEND_INTEGRATION_TESTS="0")
        return env
    settings = dotenv_values(path, interpolate=False)
    if any(not settings.get(name) for name in NEEDED):
        raise ValueError("専用DBのURL、DBアクセス、アプリの開発認証設定が必要です。")
    url = settings["KINTAI_TEST_SUPABASE_URL"].rstrip("/")
    parts = urlsplit(url)
    loopback = parts.hostname in {"127.0.0.1", "localhost", "::1"}
    if (not parts.hostname or parts.username or parts.password or parts.query or parts.fragment
            or (parts.scheme != "https" and not (parts.scheme == "http" and loopback))
            or settings.get("IS_PROD", "false").lower() != "false"
            or settings.get("SUPABASE_URL", url).rstrip("/") != url):
        raise ValueError("専用DBの接続先と開発設定が一致しません。")
    env.update({k: v for k, v in settings.items() if v and (k in NEEDED or k.startswith("KINTAI_TEST_"))})
    env["SUPABASE_URL"] = url
    env["RUN_BACKEND_INTEGRATION_TESTS"] = "1"
    return env


def serve(out, browser_port):
    # This child inherits only the launcher-selected DB configuration.
    if os.environ.get("SUPABASE_URL") not in (
        DISABLED_DB, os.environ.get("KINTAI_TEST_SUPABASE_URL", "").rstrip("/"),
    ) or os.environ.get("IS_PROD") != "false":
        raise SystemExit("明示されたローカル検証設定が必要です。")
    os.environ["CORS_ORIGINS"] = f"http://127.0.0.1:{browser_port}"
    sys.path.insert(0, str(ROOT / "backend"))
    from app import app
    from werkzeug.serving import make_server

    with make_server("127.0.0.1", 0, app) as server:
        (out / "backend-port.txt").write_text(str(server.server_port), encoding="ascii")
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("browser", "support", "_serve"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--test-env", type=Path, help="Local file for the dedicated Supabase test project")
    parser.add_argument("--browser-port", type=int)
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / "test-results"):
        parser.error("Choose an output below the repository's test-results directory.")
    if args.mode == "_serve":
        serve(out, args.browser_port)
        return
    try:
        env = configuration(args.test_env)
    except (OSError, ValueError, AttributeError):
        parser.error("専用テスト接続設定が欠落しているか、接続先が一致しません。")
    out.mkdir(parents=True)
    if args.mode == "support":
        # With no attested configuration, collect each existing test as SKIP.
        env["RUN_BACKEND_INTEGRATION_TESTS"] = "1"
        command = [sys.executable, "-m", "pytest", "--noconftest", "-q", "-p", "no:cacheprovider", "-m", "integration",
                   "--tb=line", "--json-report", f"--json-report-file={out / 'support.json'}"]
    else:
        env["KINTAI_TEST_PYTHON"] = sys.executable
        command = ["node", str(ROOT / "scripts/attendance_live_browser.mjs"), str(out)]
    return subprocess.run(command, cwd=ROOT, env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
