export default function TestMatrix({ tests }) {
  if (!tests || !tests.length) return null;
  return (
    <div className="tests">
      {tests.map((t) => (
        <div key={t.index} className={"test " + (t.passed ? "ok" : "bad")}>
          <span>{t.passed ? "✓" : "✗"}</span>
          <span>
            Test {t.index + 1}
            {t.edge ? " · edge case" : ""}
            {t.hidden ? " · hidden" : ""}
          </span>
          <small className="muted">{t.runtime_ms ? `${t.runtime_ms} ms` : ""}</small>
          {!t.passed && (t.error || t.args) && (
            <pre className="detail">
              {t.error ? t.error + "\n" : ""}
              {t.args ? `input: ${t.args}\nexpected: ${t.expected}\ngot: ${t.got}` : ""}
            </pre>
          )}
        </div>
      ))}
    </div>
  );
}
