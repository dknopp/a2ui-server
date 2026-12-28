"""Talking to the canvas, against a real local socket that answers whatever a test needs."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Callable, Iterator

import pytest

from a2ui_server.canvas import CanvasError, health_answers, list_tools, request_show

NOT_HTTP = b"SSH-2.0-OpenSSH\r\n"
LocalServer = Callable[[bytes], str]


def http_reply(body: str, status: str = "200 OK") -> bytes:
    return f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}".encode()


def read_request(connection: socket.socket) -> None:
    """Read all of it: closing with unread bytes resets the connection before the reply arrives."""
    with connection.makefile("rb") as stream:
        length = 0
        while (line := stream.readline().strip().lower()) != b"":
            if line.startswith(b"content-length:"):
                length = int(line.partition(b":")[2])
        stream.read(length)


@pytest.fixture(name="serve")
def fixture_serve() -> Iterator[LocalServer]:
    """Starts a server that gives every request the same raw reply; returns its address."""
    listeners: list[socket.socket] = []

    def answer(listener: socket.socket, reply: bytes) -> None:
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return  # the test is over
            with connection:
                read_request(connection)
                connection.sendall(reply)

    def start(reply: bytes) -> str:
        listener = socket.create_server(("127.0.0.1", 0))
        listeners.append(listener)
        threading.Thread(target=answer, args=(listener, reply), daemon=True).start()
        return f"http://127.0.0.1:{listener.getsockname()[1]}"

    yield start
    for listener in listeners:
        listener.close()


@pytest.fixture(name="unused_address")
def fixture_unused_address() -> str:
    with socket.create_server(("127.0.0.1", 0)) as listener:
        return f"http://127.0.0.1:{listener.getsockname()[1]}"


def test_health(serve, unused_address):
    assert health_answers(serve(http_reply('{"status": "ok"}')))
    assert not health_answers(serve(http_reply('{"status": "other"}')))
    assert not health_answers(serve(http_reply("<html>")))
    assert not health_answers(unused_address)


def test_a_port_held_by_another_kind_of_program_is_not_healthy(serve):
    assert not health_answers(serve(NOT_HTTP))


@pytest.mark.parametrize("prefix", ["", "event: message\ndata: "])
def test_tools_are_read_from_json_and_event_streams(serve, prefix):
    body = json.dumps({"result": {"tools": [{"name": "render"}, {"name": "update"}]}})
    assert list_tools(serve(http_reply(prefix + body))) == ["render", "update"]


@pytest.mark.parametrize("reply", [NOT_HTTP, http_reply("[]"), http_reply('{"error": {}}'), http_reply("oops")])
def test_an_unexpected_tools_reply_is_a_canvas_error(serve, reply):
    with pytest.raises(CanvasError):
        list_tools(serve(reply))


def test_show_explains_what_went_wrong(serve, unused_address):
    request_show(serve(http_reply("{}")), "ops")
    with pytest.raises(CanvasError, match="no surface nope"):
        request_show(serve(http_reply("{}", "404 Not Found")), "nope")
    for address in (unused_address, serve(NOT_HTTP)):
        with pytest.raises(CanvasError, match="does not answer"):
            request_show(address, "ops")
