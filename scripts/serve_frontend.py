import http.server
import os
import socketserver

PORT = 3001
DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend")

# Map clean URLs to their .html files
URL_MAP = {
    '/login': '/login.html',
    '/chat': '/chat.html',
    '/friends': '/friends.html',
    '/profile': '/profile.html',
    '/settings': '/settings.html',
}


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_GET(self):
        # Split path and query string
        path = self.path.split('?')[0]

        # Redirect clean URLs to .html files
        if path in URL_MAP:
            self.path = self.path.replace(path, URL_MAP[path], 1)
        # If path has no extension and no trailing slash, try .html
        elif '.' not in os.path.basename(path) and path != '/' and not path.endswith('/'):
            html_path = path + '.html'
            full_path = os.path.join(DIRECTORY, html_path.lstrip('/'))
            if os.path.exists(full_path):
                self.path = self.path.replace(path, html_path, 1)

        # Default to login.html for root
        if self.path == '/' or self.path == '/?':
            self.path = '/login.html'

        return super().do_GET()


if __name__ == "__main__":
    os.chdir(DIRECTORY)
    print(f"Serving frontend from: {DIRECTORY}")
    print(f"Port: {PORT}")
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"Ready at http://localhost:{PORT}")
        httpd.serve_forever()