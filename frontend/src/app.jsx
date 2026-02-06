import React, { useState } from "react";

// Base URL for backend API (configure with VITE_API_URL in frontend/.env if needed)
const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

/**
 * Lightweight deterministic auto-correct:
 * - Replace textual AND/OR/NOT with symbols
 * - Normalize spaces
 * - Pad 1- or 2-char tokens to 3 chars
 */
function simpleAutoCorrect(expr) {
  let s = (expr || "").trim();
  s = s.replace(/\bAND\b/gi, "+");
  s = s.replace(/\bOR\b/gi, "/");
  s = s.replace(/\bNOT\b/gi, "-");
  s = s.replace(/\s+/g, " ");
  // match tokens of length 1..3 and pad to 3 characters
  s = s.replace(/\b([A-Za-z0-9]{1,3})\b/g, (m, p1) => {
    if (["AND", "OR", "NOT"].includes(p1.toUpperCase())) return p1;
    if (p1.length === 3) return p1;
    if (p1.length === 2) return p1 + "X";
    return p1 + "XX";
  });
  return s;
}

export default function App() {
  const [expr, setExpr] = useState("Z5X + -ABC");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const [suggestion, setSuggestion] = useState(null); // deterministic suggestion
  const [llmLoading, setLlmLoading] = useState(false);
  const [llmError, setLlmError] = useState(null);
  const [llmResult, setLlmResult] = useState(null); // suggestion from LLM

  // Helper: fetch + safe json parsing
  async function safeFetch(url, opts) {
    const res = await fetch(url, opts);
    let data;
    try {
      data = await res.json();
    } catch (e) {
      // fallback for non-JSON error responses
      const text = await res.text().catch(() => "");
      data = { message: text || "No response body" };
    }
    return { ok: res.ok, status: res.status, data };
  }

  async function callParse(expression) {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const { ok, data } = await safeFetch(`${API_BASE}/api/parse`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expr: expression }),
      });
      if (!ok) {
        setError(data.detail || data || { message: "Unknown parse error" });
      } else {
        setResult(data);
      }
    } catch (e) {
      setError({ message: e.message });
    } finally {
      setLoading(false);
    }
  }

  async function handleCheck(e) {
    e && e.preventDefault();
    setSuggestion(null);
    setLlmResult(null);
    await callParse(expr);
  }

  async function handleSuggest() {
    const sug = simpleAutoCorrect(expr);
    setSuggestion(sug);
    setLlmResult(null);
    await callParse(sug);
  }

  async function evaluate() {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const { ok, data } = await safeFetch(`${API_BASE}/api/evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expr }),
      });
      if (!ok) setError(data.detail || data || { message: "Evaluate failed" });
      else setResult({ ...data, evaluated: true });
    } catch (e) {
      setError({ message: e.message });
    } finally {
      setLoading(false);
    }
  }

  // New: call LLM-backed suggestion endpoint
  async function handleLLMSuggest() {
    setLlmLoading(true);
    setLlmError(null);
    setLlmResult(null);
    try {
      const { ok, data } = await safeFetch(`${API_BASE}/api/suggest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expr, context: {} }),
      });
      if (!ok) {
        setLlmError(data.detail || data || { message: "LLM request failed" });
      } else {
        if (data.ok) {
          setLlmResult({
            corrected: data.corrected_expression,
            explanation: data.explanation,
            ast: data.ast,
            variables: data.variables,
          });
          setSuggestion(data.corrected_expression);
        } else {
          setLlmError({
            message: "LLM suggestion failed validation",
            details: data,
          });
        }
      }
    } catch (e) {
      setLlmError({ message: e.message });
    } finally {
      setLlmLoading(false);
    }
  }

  // Helper: copy text to clipboard (safe)
  const copyToClipboard = async (text) => {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      } else {
        // fallback
        const ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        return true;
      }
    } catch {
      return false;
    }
  };

  return (
    <div className="container">
      <h1>Coderule Assist</h1>

      <form onSubmit={handleCheck}>
        <label>Enter expression (3-char tokens):</label>
        <textarea
          value={expr}
          onChange={(e) => setExpr(e.target.value)}
          rows={3}
          placeholder="e.g. Z5X + -ABC"
        />
        <div className="buttons">
          <button type="submit" disabled={loading || llmLoading}>
            {loading ? "Checking..." : "Check Syntax"}
          </button>

          <button
            type="button"
            onClick={handleSuggest}
            disabled={loading || llmLoading}
          >
            Suggest Correction
          </button>

          <button
            type="button"
            onClick={handleLLMSuggest}
            disabled={llmLoading || loading}
          >
            {llmLoading ? "LLM suggesting..." : "Suggest (LLM)"}
          </button>

          <button type="button" onClick={evaluate} disabled={loading || llmLoading}>
            Evaluate (mock)
          </button>
        </div>
      </form>

      <div className="output">
        {/* Server parse/eval errors */}
        {error && (
          <div className="error">
            <strong>Error:</strong>
            <pre>{JSON.stringify(error, null, 2)}</pre>
          </div>
        )}

        {/* deterministic (client-side) suggestion */}
        {suggestion && (
          <div className="suggestion">
            <strong>Deterministic suggestion:</strong>
            <div className="code" style={{ marginTop: 6 }}>
              {suggestion}
            </div>
            <div style={{ marginTop: 8 }}>
              <button
                onClick={() => {
                  setExpr(suggestion);
                  setSuggestion(null);
                  setResult(null);
                  setError(null);
                }}
              >
                Apply suggestion
              </button>
              <button
                style={{ marginLeft: 8 }}
                onClick={() => copyToClipboard(suggestion)}
              >
                Copy
              </button>
            </div>
          </div>
        )}

        {/* LLM suggestion */}
        {llmError && (
          <div className="error" style={{ marginTop: 12 }}>
            <strong>LLM suggestion error:</strong>
            <pre>{JSON.stringify(llmError, null, 2)}</pre>
          </div>
        )}

        {llmResult && (
          <div className="result" style={{ marginTop: 12 }}>
            <div>
              <strong>LLM corrected expression:</strong>{" "}
              <code>{llmResult.corrected}</code>
            </div>
            <div style={{ marginTop: 6 }}>
              <strong>Explanation:</strong> {llmResult.explanation}
            </div>
            <div style={{ marginTop: 6 }}>
              <strong>AST:</strong>
              <pre style={{ margin: "6px 0 0 0" }}>
                {JSON.stringify(llmResult.ast, null, 2)}
              </pre>
            </div>
            <div style={{ marginTop: 8 }}>
              <button
                onClick={() => {
                  setExpr(llmResult.corrected);
                  setLlmResult(null);
                  setResult(null);
                  setError(null);
                }}
              >
                Apply LLM suggestion
              </button>
              <button
                style={{ marginLeft: 8 }}
                onClick={() => copyToClipboard(llmResult.corrected)}
              >
                Copy
              </button>
            </div>
          </div>
        )}

        {/* Parse / validation result */}
        {result && (
          <div className="result" style={{ marginTop: 12 }}>
            <div>
              <strong>AST:</strong>
              <pre style={{ margin: "6px 0 0 0" }}>
                {typeof result.ast === "string"
                  ? result.ast
                  : JSON.stringify(result.ast, null, 2)}
              </pre>
            </div>
            <div style={{ marginTop: 6 }}>
              <strong>Variables:</strong> {(result.variables || []).join(", ")}
            </div>
            <div className="grid" style={{ marginTop: 8 }}>
              <div>
                Satisfiable: <strong>{String(result.is_satisfiable)}</strong>
              </div>
              <div>
                Tautology: <strong>{String(result.is_tautology)}</strong>
              </div>
              <div>
                Contradiction: <strong>{String(result.is_contradiction)}</strong>
              </div>
            </div>
            {result.satisfying_assignments && (
              <>
                <div style={{ marginTop: 8 }}>
                  <strong>Example satisfying assignments:</strong>
                </div>
                <pre>{JSON.stringify(result.satisfying_assignments, null, 2)}</pre>
              </>
            )}
            {result.evaluated && (
              <>
                <div style={{ marginTop: 8 }}>
                  <strong>Evaluation result:</strong> {String(result.value)}
                </div>
                <div>
                  <strong>Assignment used:</strong>
                </div>
                <pre>{JSON.stringify(result.assignment, null, 2)}</pre>
                <div>
                  <strong>Metadata:</strong>
                </div>
                <pre>{JSON.stringify(result.meta, null, 2)}</pre>
              </>
            )}
          </div>
        )}
      </div>

      <footer style={{ marginTop: 12 }}>
        POC — tokens are 3-char codes; AND: +/&&, OR: / or ||, NOT: -/!
      </footer>
    </div>
  );
}
