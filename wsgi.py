from werkzeug.middleware.proxy_fix import ProxyFix
from myapp import create_app

app = create_app()

# Aplikacja działa za Nginx, więc ufamy nagłówkom proxy
# pochodzącym z jednego lokalnego reverse proxy.
app.wsgi_app = ProxyFix(
    app.wsgi_app,
    x_for=1,
    x_proto=1,
    x_host=1,
)
