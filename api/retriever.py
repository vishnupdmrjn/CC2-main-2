# api/retriever.py
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
TOKEN_DEFS = {
    "Z5X": {"desc": "Feature Z5X: rain sensor active"},
    "Z5W": {"desc": "Feature Z5W: high wind"},
    "ABC": {"desc": "Feature ABC: temperature below threshold"},
    "EFG": {"desc": "Feature EFG: humidity high"},
}

def lookup_token_metadata(token: str):
    return TOKEN_DEFS.get(token, {"desc": f"Unknown token {token}"})

def resolve_token_to_boolean(token: str):
    if token not in TOKEN_DEFS:
        return False
    s = sum(ord(c) for c in token)
    return (s % 2) == 0

def resolve_all(tokens):
    return {t: resolve_token_to_boolean(t) for t in tokens}

# Default exclusivity rules
# Format: if any token in exclusive_group exists, none from forbidden can exist
DEFAULT_EXCLUSIVITY_RULES = [
    {"exclusive_group": ["Z5W", "FNC"], "forbidden": ["Z5X"]},
    {"exclusive_group": ["C8F"], "forbidden": ["CZQ", "CZY"]}
]

exclusivity_rules = DEFAULT_EXCLUSIVITY_RULES.copy()

def get_exclusivity_rules():
    """Get current exclusivity rules"""
    return exclusivity_rules

def set_exclusivity_rules(rules):
    """Set new exclusivity rules"""
    global exclusivity_rules
    exclusivity_rules = rules
    return exclusivity_rules

def add_exclusivity_rule(rule):
    """Add a single exclusivity rule"""
    global exclusivity_rules
    exclusivity_rules.append(rule)
    return exclusivity_rules

def validate_rule_format(rule):
    """Validate rule has correct format"""
    if not isinstance(rule, dict):
        return False, "Rule must be a dictionary"
    if "exclusive_group" not in rule or "forbidden" not in rule:
        return False, "Rule must have 'exclusive_group' and 'forbidden' keys"
    if not isinstance(rule["exclusive_group"], list) or not isinstance(rule["forbidden"], list):
        return False, "'exclusive_group' and 'forbidden' must be lists"
    return True, "Valid"
