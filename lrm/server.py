"""Local HTTP server for LMS repository testing."""
import os
from http.server import SimpleHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse


def serve(profile_dir, port=7890, url=None):
    """Start a simple HTTP server serving a profile output directory.

    Serves on all interfaces. Blocks until interrupted (Ctrl+C).
    """
    os.chdir(profile_dir)

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            print(format % args)

        def handle_one_request(self):
            try:
                super().handle_one_request()
            except (BrokenPipeError, ConnectionResetError):
                pass

    httpd = HTTPServer(('', port), QuietHandler)

    if url:
        parsed = urlparse(url)
        display = f'{parsed.scheme}://{parsed.hostname}:{port}'
    else:
        display = f'http://localhost:{port}'

    print(f'Serving {profile_dir} on {display}')
    print('Press Ctrl+C to stop.')
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\nServer stopped.')
        httpd.server_close()
