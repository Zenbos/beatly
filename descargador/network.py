"""HTTPS proxy for import workers. Resolve and pin public destinations only."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import select
import socket
import threading


def public_addresses(host, port):
    addresses = list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("La fuente intentó acceder a una dirección privada.")
    return addresses


class ImportProxy(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        upstream = None
        try:
            host, port = self.path.rsplit(":", 1)
            if int(port) != 443 or not host or self.headers.get("Content-Length"):
                raise ValueError("Destino no permitido.")
            addresses = public_addresses(host, 443)
            for address in addresses:
                try:
                    upstream = socket.create_connection((address, 443), timeout=10)
                    break
                except OSError:
                    continue
            if upstream is None:
                raise ValueError("No se pudo conectar con la fuente.")
        except (ValueError, OSError):
            self.send_error(403, "Destination unavailable")
            return
        try:
            self.send_response(200, "Connection established")
            self.end_headers()
            sockets = [self.connection, upstream]
            while True:
                ready, _, _ = select.select(sockets, [], sockets, 20)
                if not ready:
                    return
                for source in ready:
                    chunk = source.recv(65536)
                    if not chunk:
                        return
                    destination = upstream if source is self.connection else self.connection
                    destination.sendall(chunk)
        except OSError:
            pass
        finally:
            upstream.close()
            self.close_connection = True

    def do_GET(self):
        self.send_error(403, "HTTPS required")


@contextmanager
def import_proxy():
    server = ThreadingHTTPServer(("127.0.0.1", 0), ImportProxy)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
