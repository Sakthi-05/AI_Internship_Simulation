export default function AssessmentText({ text }) {
  return text.split(/(```[^\n]*\n[\s\S]*?```)/g).map((part, index) => part.startsWith("```") && part.endsWith("```")
    ? <pre key={index}><code>{part.slice(part.indexOf("\n") + 1, -3)}</code></pre>
    : <span key={index}>{part}</span>);
}
