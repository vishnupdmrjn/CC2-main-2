import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from flask import Blueprint, request, jsonify
from retriever import get_exclusivity_rules, set_exclusivity_rules, add_exclusivity_rule, validate_rule_format
from _cors import add_cors_headers
import validator

app = Blueprint('rules', __name__)

@app.route("/", methods=["GET"])
def get_rules():
    """Get all exclusivity rules"""
    try:
        rules = get_exclusivity_rules()
        return add_cors_headers(jsonify({"rules": rules}))
    except Exception as e:
        resp = jsonify({"error": str(e)})
        resp.status_code = 500
        return add_cors_headers(resp)

@app.route("/", methods=["POST"])
def update_rules():
    """Replace all exclusivity rules"""
    try:
        data = request.get_json(silent=True) or {}
    except Exception:
        resp = jsonify({"error": "Invalid JSON payload"})
        resp.status_code = 400
        return add_cors_headers(resp)
    
    rules = data.get("rules", [])
    
    # Validate all rules
    for rule in rules:
        valid, msg = validate_rule_format(rule)
        if not valid:
            resp = jsonify({"error": msg})
            resp.status_code = 400
            return add_cors_headers(resp)
    
    try:
        set_exclusivity_rules(rules)
        validator.load_exclusivity_rules(rules)  # Sync with validator
        return add_cors_headers(jsonify({"ok": True, "rules": rules}))
    except Exception as e:
        resp = jsonify({"error": str(e)})
        resp.status_code = 500
        return add_cors_headers(resp)

@app.route("/add", methods=["POST"])
def add_rule():
    """Add a single exclusivity rule"""
    try:
        data = request.get_json(silent=True) or {}
    except Exception:
        resp = jsonify({"error": "Invalid JSON payload"})
        resp.status_code = 400
        return add_cors_headers(resp)
    
    rule = data.get("rule", {})
    
    valid, msg = validate_rule_format(rule)
    if not valid:
        resp = jsonify({"error": msg})
        resp.status_code = 400
        return add_cors_headers(resp)
    
    try:
        rules = add_exclusivity_rule(rule)
        validator.load_exclusivity_rules(rules)  # Sync with validator
        return add_cors_headers(jsonify({"ok": True, "rules": rules}))
    except Exception as e:
        resp = jsonify({"error": str(e)})
        resp.status_code = 500
        return add_cors_headers(resp)

@app.route("/", methods=["OPTIONS"])
def options():
    return add_cors_headers(jsonify({}))
