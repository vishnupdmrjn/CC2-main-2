# api/suggest.py
import os
import sys
import json
import time
from flask import Blueprint, request, jsonify
sys.path.insert(0, os.path.dirname(__file__))

from validator import analyze_expression
from _cors import add_cors_headers


def _create_chat_completion(messages, model="gpt-4o-mini", temperature=0.0, max_tokens=300):
    """Create a chat completion using the modern OpenAI client when
    available, otherwise fall back to a direct REST POST. Includes retry
    and exponential backoff for rate limits (HTTP 429).
    Returns either the SDK response object or a parsed JSON dict from the
    REST fallback (both are handled by the caller's normalization logic).
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")

    max_retries = 4
    backoff = 1.0

    # First: try the modern OpenAI client with retries for rate limits
    for attempt in range(1, max_retries + 1):
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return resp
        except Exception as e:
            # detect textual indicators of rate limiting when specific
            # exception types aren't available
            text = str(e)
            is_rate_limit = False
            try:
                from openai.error import RateLimitError
                if isinstance(e, RateLimitError):
                    is_rate_limit = True
            except Exception:
                if "429" in text or "RateLimit" in text or "Too Many Requests" in text:
                    is_rate_limit = True

            if is_rate_limit and attempt < max_retries:
                time.sleep(backoff)
                backoff *= 2
                continue
            # otherwise break to attempt the REST fallback
            break

    # REST fallback using urllib with certifi-backed SSL context and retries
    import json as _json
    from urllib import request as _request
    from urllib.error import HTTPError, URLError

    url = "https://api.openai.com/v1/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    data = _json.dumps(payload).encode("utf-8")
    req = _request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        import ssl as _ssl
        import certifi as _certifi
        _context = _ssl.create_default_context(cafile=_certifi.where())
    except Exception:
        _context = None

    for attempt in range(1, max_retries + 1):
        try:
            if _context is not None:
                with _request.urlopen(req, context=_context, timeout=60) as resp:
                    return _json.loads(resp.read().decode("utf-8"))
            else:
                with _request.urlopen(req, timeout=60) as resp:
                    return _json.loads(resp.read().decode("utf-8"))
        except HTTPError as he:
            if he.code == 429 and attempt < max_retries:
                retry_after = None
                try:
                    retry_after = he.headers.get("Retry-After") if hasattr(he, "headers") else None
                except Exception:
                    retry_after = None
                try:
                    wait = float(retry_after) if retry_after is not None else backoff
                except Exception:
                    wait = backoff
                time.sleep(wait)
                backoff *= 2
                continue
            raise
        except URLError:
            if attempt < max_retries:
                time.sleep(backoff)
                backoff *= 2
                continue
            raise


app = Blueprint('suggest', __name__)


def make_serializable(obj):
    """Recursively convert non-JSON-serializable objects to strings."""
    if isinstance(obj, dict):
        return {k: make_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [make_serializable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


SUGGEST_PROMPT_TEMPLATE = """
You are a helpful assistant that corrects boolean expressions using this grammar:
- Identifiers are exactly 3 alphanumeric characters (letters or digits), e.g. Z5X, ABC
- AND operators: + or &&
- OR operators: / or ||
- NOT operators: - or !
- Parentheses allowed: ( and )

Task:
1) If the user's input is syntactically valid under these rules, reply with JSON:
   {{ "corrected_expression": "<the same expression>", "explanation": "<short explanation>" }}
2) If it's invalid or malformed, propose a single corrected expression that follows the grammar, and a short explanation of what you changed.
3) ONLY return valid JSON (no extra text). The JSON must include keys:
   - corrected_expression (string)
   - explanation (string; one or two sentences)

User input:
<<EXPR>>
{expr}
<</EXPR>>

Respond with JSON now.
"""


@app.route("/", methods=["POST", "OPTIONS"])
def suggest_route():
    if request.method == "OPTIONS":
        return add_cors_headers(jsonify({}))

    # Safe JSON parsing
    try:
        data = request.get_json(silent=True) or {}
    except Exception:
        resp = jsonify({"error": "Invalid JSON payload"})
        resp.status_code = 400
        return add_cors_headers(resp)

    expr = (data.get("expr") or "").strip()
    if not expr:
        resp = jsonify({"error": "empty_expression", "message": "No expression provided"})
        resp.status_code = 400
        return add_cors_headers(resp)

    # quick local parse first
    try:
        parsed = analyze_expression(expr, max_vars_warn=20)
    except Exception as e:
        resp = jsonify({"error": "analysis_failed", "message": str(e)})
        resp.status_code = 500
        return add_cors_headers(resp)

    if parsed.get("ok"):
        basic = f"Expression parsed successfully. Variables: {', '.join(parsed['variables']) or 'none'}."
        return add_cors_headers(jsonify({"ok": True, "original_valid": True, "corrected_expression": expr, "explanation": basic, "ast": repr(parsed["ast"])}))

    # use OpenAI only if API key present
    if not os.environ.get("OPENAI_API_KEY"):
        resp = jsonify({"error": "openai_api_key_missing", "message": "Set OPENAI_API_KEY in environment to use suggestion service."})
        resp.status_code = 500
        return add_cors_headers(resp)

    prompt = SUGGEST_PROMPT_TEMPLATE.format(expr=expr)

    try:
        messages = [
            {"role": "system", "content": "You are a JSON-only assistant that corrects boolean expressions."},
            {"role": "user", "content": prompt}
        ]
        response = _create_chat_completion(messages=messages, model="gpt-4o-mini", temperature=0.0, max_tokens=300)

        # Normalize response content across modern and legacy clients
        assistant_text = None
        try:
            # modern client: response.choices[0].message.content
            assistant_text = response.choices[0].message.content.strip()
        except Exception:
            try:
                # dict-like REST response: response['choices'][0]['message']['content']
                assistant_text = response['choices'][0]['message']['content'].strip()
            except Exception:
                assistant_text = str(response)
    except Exception as e:
        resp = jsonify({"error": "openai_api_error", "message": str(e)})
        resp.status_code = 502
        return add_cors_headers(resp)

    # parse JSON out of assistant_text
    try:
        suggested = json.loads(assistant_text)
        corrected = suggested.get("corrected_expression", "").strip()
        explanation = suggested.get("explanation", "").strip()
    except Exception:
        # fallback: try substring
        try:
            start = assistant_text.find("{")
            end = assistant_text.rfind("}") + 1
            if start != -1 and end != -1:
                suggested = json.loads(assistant_text[start:end])
                corrected = suggested.get("corrected_expression", "").strip()
                explanation = suggested.get("explanation", "").strip()
            else:
                raise ValueError("No JSON found")
        except Exception:
            resp = jsonify({"error": "openai_bad_response", "raw": assistant_text})
            resp.status_code = 502
            return add_cors_headers(resp)

    if not corrected:
        resp = jsonify({"error": "openai_empty_correction", "raw": assistant_text})
        resp.status_code = 502
        return add_cors_headers(resp)

    try:
        validation = analyze_expression(corrected, max_vars_warn=20)
    except Exception as e:
        # LLM generated an unparseable expression; return error with the raw LLM output
        resp = jsonify({
            "error": "llm_generated_invalid_expression",
            "message": f"LLM suggestion failed validation: {str(e)}",
            "llm_raw": assistant_text,
            "suggested_raw": corrected,
            "explanation": explanation
        })
        resp.status_code = 502
        return add_cors_headers(resp)

    if not validation.get("ok"):
        return add_cors_headers(jsonify({"ok": False, "reason": "suggestion_not_valid", "llm_raw": assistant_text, "validation_error": make_serializable(validation), "suggested_raw": corrected, "explanation": explanation}))

    return add_cors_headers(jsonify({"ok": True, "original": expr, "corrected_expression": corrected, "explanation": explanation, "ast": repr(validation["ast"]), "variables": validation.get("variables", [])}))
