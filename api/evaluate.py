import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(__file__))

from flask import Blueprint, request, jsonify
from validator import analyze_expression, eval_ast, check_exclusivity_violations
from retriever import resolve_all, lookup_token_metadata
from _cors import add_cors_headers

app = Blueprint("evaluate", __name__)


def make_serializable(obj):
    """
    Ensure all objects in response are JSON serializable
    """
    if isinstance(obj, dict):
        return {k: make_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [make_serializable(v) for v in obj]
    return obj


@app.route("/", methods=["POST", "OPTIONS"])
def evaluate():
    # Handle CORS preflight explicitly
    if request.method == "OPTIONS":
        return add_cors_headers(jsonify({"ok": True}))

    try:
        data = request.get_json(force=True, silent=False)

        if not data or "expr" not in data:
            response = jsonify({
                "success": False,
                "error": "Missing 'expr' in request body"
            })
            response.status_code = 400
            return add_cors_headers(response)

        expr = data["expr"]

        # Step 1: Parse expression
        analysis = analyze_expression(expr)
        
        if not analysis.get("ok"):
            response = jsonify({
                "success": False,
                "error": analysis.get("error", "Analysis failed")
            })
            response.status_code = 400
            return add_cors_headers(response)
        
        ast = analysis["ast"]

        # Step 1b: Check exclusivity rule violations
        variables = analysis.get("variables", [])
        exclusivity_check = check_exclusivity_violations(set(variables))
        if exclusivity_check.get("violated"):
            response = jsonify({
                "success": False,
                "error": exclusivity_check["message"]
            })
            response.status_code = 400
            return add_cors_headers(response)

        # Step 2: Resolve tokens / metadata
        resolved = resolve_all(variables)

        # Step 3: Evaluate AST with resolved values
        result = eval_ast(ast, resolved)

        response = jsonify({
            "success": True,
            "expression": expr,
            "value": result,
            "variables": variables,
            "assignment": resolved,
            "meta": {v: lookup_token_metadata(v) for v in variables}
        })

        return add_cors_headers(response)

    except Exception as e:
        response = jsonify({
            "success": False,
            "error": str(e),
            "trace": traceback.format_exc()
        })
        response.status_code = 500
        return add_cors_headers(response)
