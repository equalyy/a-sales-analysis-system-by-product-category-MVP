import argparse
import errno
import socket
import sys

from werkzeug.serving import ThreadedWSGIServer

from . import create_app

HOST = "127.0.0.1"
DEFAULT_PORT = 5000


class LocalServer(ThreadedWSGIServer):
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32":
            # Windows address reuse can let two listeners bind the same port.
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def run_with_auto_port(app):
    try:
        server = LocalServer(HOST, DEFAULT_PORT, app)
    except SystemExit as error:
        # Werkzeug exits from the OSError raised when binding or listening fails.
        bind_error = error.__context__
        unavailable = {
            errno.EADDRINUSE,
            errno.EACCES,
            getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE),
            getattr(errno, "WSAEACCES", errno.EACCES),
        }
        if not isinstance(bind_error, OSError) or bind_error.errno not in unavailable:
            raise
        print(f"Port {DEFAULT_PORT} is unavailable. Using a free port.", flush=True)
        server = LocalServer(HOST, 0, app)

    print(f"Open http://{HOST}:{server.port}/ in your browser. Press Ctrl+C to stop.", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--auto-port", action="store_true", help="Use a free port if port 5000 is unavailable.")
    args = parser.parse_args()
    app = create_app()
    if args.auto_port:
        run_with_auto_port(app)
    else:
        app.run(host=HOST, port=DEFAULT_PORT)
