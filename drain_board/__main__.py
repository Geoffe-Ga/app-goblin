"""Start the service: python -m drain_board."""

import os
import socket

import uvicorn


def listen(port: int) -> socket.socket:
    """Open one socket for both kinds of address. Railway's own network uses IPv6."""
    if not socket.has_dualstack_ipv6():
        return socket.create_server(("", port), backlog=128)
    return socket.create_server(
        ("", port), family=socket.AF_INET6, dualstack_ipv6=True, backlog=128
    )


def main() -> None:
    """Serve until told to stop. No access log, because it would hold addresses."""
    config = uvicorn.Config(
        "drain_board.app:create_app",
        factory=True,
        access_log=False,
        server_header=False,
        limit_concurrency=50,
        # A crash's text could hold what a caller sent.
        log_level="critical",
    )
    uvicorn.Server(config).run([listen(int(os.environ.get("PORT", "8080")))])


if __name__ == "__main__":
    main()
