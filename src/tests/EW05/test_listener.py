"""The same Audit CLI entry point used by the local operator."""

from hashlib import sha256
from http.client import HTTPConnection
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread

from tectum.audit.web import Handler, LocalServer, Workspace


def test_interrupted_upload_does_not_create_a_session(tmp_path):
    """A complete JSON prefix is still an incomplete request when its last bytes are missing."""
    space = Workspace(tmp_path / "audit.sqlite", "Plant", "Area")
    space.account("person", "author", "Area", "Training-only-16")
    body = b'{"name":"person","password":"Training-only-16"}'
    with LocalServer(("127.0.0.1", 0), Handler) as server:
        server.workspace = space
        server.origin = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03})
        thread.start()
        try:
            for missing in (True, False):
                client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    client.request("POST", "/api/login", body, {"Origin": server.origin,
                                   "Content-Type": "application/json", "Content-Length": str(len(body) + int(missing))})
                    if missing:
                        client.sock.shutdown(socket.SHUT_WR)
                    response = client.getresponse()
                    content = response.read()
                    if missing:
                        assert len(space.sessions) == 0 and response.status == 400
                        assert b"INCOMPLETE_UPLOAD" in content
                    else:
                        assert len(space.sessions) == 1 and response.status == 200
                finally:
                    client.close()
        finally:
            server.shutdown()
            thread.join()
            space.worker.shutdown()


def test_cli_busy_port_untouched_and_clean_shutdown(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    path = tmp_path/"audit.sqlite"
    command = [sys.executable,"-B","-X","utf8","-m","tectum.audit.web","--db",str(path),
               "--project","Training","--scope","Pumps","serve","--stop-on-eof","--port"]

    def contents():
        return {p.name: sha256(p.read_bytes()).hexdigest() for p in tmp_path.iterdir() if p.is_file()}

    with socket.socket() as busy:
        busy.bind(("127.0.0.1",0))
        busy.listen()
        for attempt in range(2):
            before = contents()
            result = subprocess.run([*command,str(busy.getsockname()[1])],cwd=tmp_path,env=env,
                                    capture_output=True,timeout=10)
            assert result.returncode == 2 and not result.stdout
            reason = result.stderr.decode("utf-8")
            assert "port is unavailable" in reason and "порт недоступен" in reason
            assert contents() == before
            print("occupied-port", attempt, result.returncode, reason.strip(), before)
            if attempt == 0:
                assert not list(tmp_path.iterdir())
            with subprocess.Popen([*command,"0"],cwd=tmp_path,env=env,stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE) as child:
                try:
                    origin = child.stdout.readline().decode().strip()
                    assert origin.startswith("http://127.0.0.1:")
                    connection = HTTPConnection("127.0.0.1",int(origin.rsplit(":",1)[1]),timeout=5)
                    try:
                        connection.request("GET","/")
                        response = connection.getresponse()
                        assert response.status == 200 and b"Audit" in response.read()
                    finally:
                        connection.close()
                finally:
                    child.stdin.close()
                    try:
                        assert child.wait(timeout=10) == 0
                    except subprocess.TimeoutExpired:
                        child.terminate()
                        raise
            assert path.is_file()
            print("opened", attempt, origin, "pid", child.pid, "clean exit", child.returncode)
