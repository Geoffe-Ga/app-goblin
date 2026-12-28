"""How the service starts."""

import socket

import pytest
import uvicorn

import drain_board.__main__ as start


def test_it_answers_every_kind_of_address_there_is() -> None:
    addresses = ["127.0.0.1"] + ["::1"] * socket.has_dualstack_ipv6()
    with start.listen(0) as server:
        port = server.getsockname()[1]
        for address in addresses:
            with socket.create_connection((address, port), timeout=2):
                pass


@pytest.mark.parametrize("both", [True, False])
def test_it_asks_for_both_kinds_where_it_can(
    monkeypatch: pytest.MonkeyPatch, both: bool
) -> None:
    asked: list[dict[str, object]] = []
    monkeypatch.setattr(socket, "has_dualstack_ipv6", lambda: both)
    monkeypatch.setattr(
        socket, "create_server", lambda _address, **more: asked.append(more)
    )
    start.listen(8080)
    assert asked[0].get("dualstack_ipv6", False) is both


def test_it_keeps_no_access_log(monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[uvicorn.Server] = []

    def run(self: uvicorn.Server, sockets: list[socket.socket]) -> None:
        sockets[0].close()
        ran.append(self)

    monkeypatch.setenv("PORT", "0")
    monkeypatch.setattr(uvicorn.Server, "run", run)
    start.main()
    assert ran[0].config.access_log is False
