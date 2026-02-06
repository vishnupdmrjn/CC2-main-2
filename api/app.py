import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from flask import Flask
from _cors import handle_preflight
import validator
from retriever import get_exclusivity_rules

# Import blueprint modules
from evaluate import app as evaluate_bp
from parse import app as parse_bp
from suggest import app as suggest_bp
from rules import app as rules_bp

app = Flask(__name__)
handle_preflight(app)

# Sync exclusivity rules from retriever into validator on startup
validator.load_exclusivity_rules(get_exclusivity_rules())

# Register blueprints under /api/ prefix
app.register_blueprint(evaluate_bp, url_prefix='/api/evaluate')
app.register_blueprint(parse_bp, url_prefix='/api/parse')
app.register_blueprint(suggest_bp, url_prefix='/api/suggest')
app.register_blueprint(rules_bp, url_prefix='/api/rules')

@app.route("/", methods=["GET"])
def health():
    return {"status": "ok"}

if __name__ == "__main__":
    app.run(debug=True, port=8000)
