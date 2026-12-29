"""A model server that dies in the middle of a request."""

import socket
import threading

import pytest

from app.analysis.backends import BackendError, OpenAIHttpGenerator


@pytest.mark.parametrize(
    "answer", [b"", b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{"], ids=["silent", "half"]
)
def test_a_connection_that_is_cut_counts_as_no_answer(answer):
    with socket.create_server(("127.0.0.1", 0)) as server:

        def serve():
            connection, _ = server.accept()
            with connection:
                connection.recv(65536)
                connection.sendall(answer)

        thread = threading.Thread(target=serve)
        thread.start()
        generator = OpenAIHttpGenerator(f"http://127.0.0.1:{server.getsockname()[1]}/v1", "m")
        with pytest.raises(BackendError, match="not reachable"):
            generator.generate([{"role": "user", "content": "x"}], None)
        thread.join(5)
