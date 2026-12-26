"""Local entry point. Demo and real accounts never share a database."""

import argparse
import os

from waitress import serve

from app import create_app


def main():
    parser = argparse.ArgumentParser(description="BJUT Student Forum")
    parser.add_argument("--port", type=int, default=5002)
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run with fictional accounts on a separate database",
    )
    args = parser.parse_args()
    if os.getenv("FORUM_ENV") == "production":
        parser.error("Use app:create_app() with an HTTPS WSGI deployment in production")
    app = create_app("development", {"DEMO": args.demo})
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535")
    print(f"Open http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    serve(
        app,
        host="127.0.0.1",
        port=args.port,
        threads=6,
        max_request_body_size=app.config["MAX_CONTENT_LENGTH"] + 1,
    )


if __name__ == "__main__":
    main()
