"""Start the checkout HTTP API server from environment configuration."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from checkout.http_server import serve_from_env


if __name__ == "__main__":
    sys.exit(serve_from_env())
