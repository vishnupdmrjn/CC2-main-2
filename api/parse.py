# api/parse.py
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from flask import Blueprint, request, jsonify
from validator import analyze_expression
from _cors import add_cors_headers

app = Blueprint("parse", __name__)


def make_serializable(obj):
    """Recursively convert non-JSON-serializable objects into strings."""
    if isinstance(obj, dict):
        return {k: make_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [make_serializable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def ast_to_dict(node):
    """Convert AST node to JSON-serializable dict"""
    if isinstance(node, dict):
        return node
    if hasattr(node, "__dict__"):
        d = {"type": node.__class__.__name__}
        for k, v in node.__dict__.items():
            d[k] = ast_to_dict(v)
        return d
    return str(node)


@app.route("/", methods=["POST", "OPTIONS"])
def parse_route():
    # Handle CORS preflight
    if request.method == "OPTIONS":
        return add_cors_headers(jsonify({}))  # explicit return

    # Defensive JSON parsing
    try:
        data = request.get_json(silent=True) or {}
    except Exception:
        resp = jsonify({"error": "Invalid JSON payload"})
        resp.status_code = 400
        return add_cors_headers(resp)  # explicit return

    expr = data.get("expr")
    if not isinstance(expr, str) or not expr.strip():
        resp = jsonify({"error": "Missing or invalid 'expr' field"})
        resp.status_code = 400
        return add_cors_headers(resp)  # explicit return

    # Run analysis safely
    try:
        res = analyze_expression(expr, max_vars_warn=20)
    except Exception as e:
        resp = jsonify({"error": f"Internal analysis error: {str(e)}"})
        resp.status_code = 500
        return add_cors_headers(resp)  # explicit return

    # Validation failure
    if not res.get("ok"):
        resp = jsonify({"error": make_serializable(res)})
        resp.status_code = 400
        return add_cors_headers(resp)  # explicit return

    # Success response
    out = {
        "ast": ast_to_dict(res["ast"]),
        "variables": make_serializable(res.get("variables", [])),
    }

    # Include remaining fields except internal ones
    for k, v in res.items():
        if k not in ("ok", "ast", "variables"):
            out[k] = make_serializable(v)

    return add_cors_headers(jsonify(out))  # explicit return
