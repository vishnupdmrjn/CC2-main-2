# api/validator.py
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import re
import itertools
from typing import List, Dict, Any, Set, Optional

TOKEN_REGEX = re.compile(r'\s*('
                         r'\(\s*|\)\s*|'
                         r'\+\s*|&&\s*|'
                         r'/\s*|\|\|\s*|'
                         r'-\s*|!\s*|'
                         r'[A-Za-z0-9]{3}\s*'
                         r')')

class Token:
    def __init__(self, kind: str, text: str):
        self.kind = kind
        self.text = text
    def __repr__(self):
        return f"Token({self.kind}, '{self.text}')"

def tokenize(s: str) -> List[Token]:
    pos = 0
    tokens = []
    while pos < len(s):
        m = TOKEN_REGEX.match(s, pos)
        if not m:
            raise ValueError(f"Unexpected token starting at: {s[pos:pos+20]!r}")
        tok = m.group(1)
        pos = m.end()
        tok_strip = tok.strip()
        if tok_strip == '(':
            tokens.append(Token('LPAREN', tok_strip))
        elif tok_strip == ')':
            tokens.append(Token('RPAREN', tok_strip))
        elif tok_strip in ('+', '&&'):
            tokens.append(Token('AND', tok_strip))
        elif tok_strip in ('/', '||'):
            tokens.append(Token('OR', tok_strip))
        elif tok_strip in ('-', '!'):
            tokens.append(Token('NOT', tok_strip))
        else:
            if len(tok_strip) != 3:
                raise ValueError(f"Identifier must be exactly 3 characters: {tok_strip!r}")
            tokens.append(Token('ID', tok_strip))
    tokens.append(Token('EOF', ''))
    return tokens

# AST node classes
class Node: pass
class Var(Node):
    def __init__(self, name: str): self.name = name
    def __repr__(self): return f"Var({self.name})"
class Not(Node):
    def __init__(self, child: Node): self.child = child
    def __repr__(self): return f"Not({self.child})"
class And(Node):
    def __init__(self, left: Node, right: Node): self.left = left; self.right = right
    def __repr__(self): return f"And({self.left}, {self.right})"
class Or(Node):
    def __init__(self, left: Node, right: Node): self.left = left; self.right = right
    def __repr__(self): return f"Or({self.left}, {self.right})"

# Parser (recursive descent)
class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens; self.pos = 0
    def peek(self): return self.tokens[self.pos]
    def consume(self, kind: Optional[str] = None):
        tok = self.peek()
        if kind and tok.kind != kind:
            raise ValueError(f"Expected {kind} but found {tok.kind} ('{tok.text}')")
        self.pos += 1
        return tok
    def parse(self) -> Node:
        node = self.parse_or()
        if self.peek().kind != 'EOF':
            raise ValueError(f"Unexpected token after end: {self.peek()}")
        return node
    def parse_or(self):
        node = self.parse_and()
        while self.peek().kind == 'OR':
            self.consume('OR')
            node = Or(node, self.parse_and())
        return node
    def parse_and(self):
        node = self.parse_unary()
        while self.peek().kind == 'AND':
            self.consume('AND')
            node = And(node, self.parse_unary())
        return node
    def parse_unary(self):
        if self.peek().kind == 'NOT':
            self.consume('NOT')
            return Not(self.parse_unary())
        return self.parse_primary()
    def parse_primary(self):
        tok = self.peek()
        if tok.kind == 'ID':
            self.consume('ID')
            return Var(tok.text)
        if tok.kind == 'LPAREN':
            self.consume('LPAREN')
            node = self.parse_or()
            if self.peek().kind != 'RPAREN':
                raise ValueError("Missing closing parenthesis")
            self.consume('RPAREN')
            return node
        raise ValueError(f"Unexpected token: {tok}")

# evaluator & helpers
def eval_ast(node: Node, assignment: Dict[str,bool]) -> bool:
    if isinstance(node, Var):
        if node.name not in assignment:
            raise KeyError(f"Variable {node.name} not in assignment")
        return bool(assignment[node.name])
    if isinstance(node, Not):
        return not eval_ast(node.child, assignment)
    if isinstance(node, And):
        return eval_ast(node.left, assignment) and eval_ast(node.right, assignment)
    if isinstance(node, Or):
        return eval_ast(node.left, assignment) or eval_ast(node.right, assignment)
    raise ValueError("Unknown AST node")

def extract_vars(node: Node) -> Set[str]:
    if isinstance(node, Var): return {node.name}
    if isinstance(node, Not): return extract_vars(node.child)
    if isinstance(node, And) or isinstance(node, Or):
        return extract_vars(node.left) | extract_vars(node.right)
    return set()

def truth_table_status(node: Node, max_vars_warn: int = 12) -> Dict[str, Any]:
    vars_ = sorted(list(extract_vars(node)))
    n = len(vars_)
    if n == 0:
        val = eval_ast(node, {})
        return {'variables': vars_, 'is_satisfiable': val, 'is_tautology': val, 'is_contradiction': not val, 'satisfying_assignments': [{}] if val else []}
    if n > max_vars_warn:
        return {'variables': vars_, 'warning': f'{n} variables — truth-table would be 2^{n} rows; increase max_vars_warn to force', 'is_satisfiable': None, 'is_tautology': None, 'is_contradiction': None, 'satisfying_assignments': None}
    sat = False; all_true = True; any_true = False; satisfying = []
    for bits in itertools.product([False, True], repeat=n):
        assign = {vars_[i]: bits[i] for i in range(n)}
        val = eval_ast(node, assign)
        if val:
            sat = True; satisfying.append(assign.copy())
        if not val: all_true = False
        if val: any_true = True
    return {'variables': vars_, 'is_satisfiable': sat, 'is_tautology': all_true, 'is_contradiction': not any_true, 'satisfying_assignments': satisfying[:10], 'satisfying_count': len(satisfying)}

# Exclusivity rules: tokens that cannot coexist
# Format: if any token in exclusive_group exists, none from forbidden can exist
EXCLUSIVITY_RULES = [
    {"exclusive_group": ["ABC"], "forbidden": ["Z5X"]},
    # Add more rules here as needed
]

def load_exclusivity_rules(rules_list=None):
    """Load exclusivity rules from config or use defaults"""
    global EXCLUSIVITY_RULES
    if rules_list is not None:
        EXCLUSIVITY_RULES = rules_list
    return EXCLUSIVITY_RULES

def check_exclusivity_violations(variables: Set[str]) -> Dict[str, Any]:
    """Check if any exclusivity rules are violated"""
    for rule in EXCLUSIVITY_RULES:
        exclusive_group = set(rule.get("exclusive_group", []))
        forbidden = set(rule.get("forbidden", []))
        
        # Check if any exclusive token exists
        present_exclusive = variables & exclusive_group
        # Check if any forbidden token exists
        present_forbidden = variables & forbidden
        
        if present_exclusive and present_forbidden:
            return {
                "violated": True,
                "rule": rule,
                "present_exclusive": list(present_exclusive),
                "present_forbidden": list(present_forbidden),
                "message": f"Tokens {list(present_exclusive)} cannot coexist with {list(present_forbidden)}"
            }
    
    return {"violated": False}

def analyze_expression(expr: str, max_vars_warn: int = 12) -> Dict[str, Any]:
    try:
        tokens = tokenize(expr)
    except Exception as e:
        return {'ok': False, 'error_type': 'tokenize', 'error': str(e)}
    try:
        ast = Parser(tokens).parse()
    except Exception as e:
        return {'ok': False, 'error_type': 'parse', 'error': str(e)}
    try:
        status = truth_table_status(ast, max_vars_warn=max_vars_warn)
    except Exception as e:
        return {'ok': False, 'error_type': 'eval', 'error': str(e)}
    
    # Check exclusivity violations
    variables = status.get('variables', [])
    exclusivity_check = check_exclusivity_violations(set(variables))
    
    if exclusivity_check.get('violated'):
        return {'ok': False, 'error_type': 'exclusivity', 'error': exclusivity_check['message'], 'details': exclusivity_check}
    
    return {'ok': True, 'ast': ast, **status}
