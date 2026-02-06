# api/_cors.py
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from flask import request, make_response

ALLOWED_ORIGINS = {
    "https://crassist.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}


def add_cors_headers(resp):
    """
    Add CORS headers and ALWAYS return a valid Flask response.
    Safe for normal responses, errors, and OPTIONS preflight.
    """
    if resp is None:
        resp = make_response("", 204)

    origin = request.headers.get("Origin")

    if origin and origin in ALLOWED_ORIGINS:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Credentials"] = "true"
        resp.headers["Vary"] = "Origin"
    else:
        # IMPORTANT:
        # Do NOT send Allow-Credentials with wildcard origin
        resp.headers["Access-Control-Allow-Origin"] = "*"

    resp.headers["Access-Control-Allow-Headers"] = (
        "Content-Type, Authorization"
    )
    resp.headers["Access-Control-Allow-Methods"] = (
        "GET, POST, PUT, DELETE, OPTIONS"
    )
    resp.headers["Access-Control-Max-Age"] = "3600"

    return resp


def handle_preflight(app):
    """
    Global CORS handling.
    - Clean OPTIONS handling
    - Guaranteed headers on all responses
    """

    @app.before_request
    def cors_preflight():
        if request.method == "OPTIONS":
            resp = make_response("", 204)
            return add_cors_headers(resp)

    @app.after_request
    def cors_after_request(resp):
        return add_cors_headers(resp)
