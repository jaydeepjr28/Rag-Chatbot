import { useEffect, useRef, useState } from 'react';

function SourceChips({ sources }) {
  const [expandedIndex, setExpandedIndex] = useState(null);

  if (!sources || sources.length === 0) {
    return null;
  }

  return (
    <div className="sources">
      <div className="sources-label">Sources</div>
      <div className="sources-list">
        {sources.map((item, idx) => {
          const isOpen = expandedIndex === idx;
          return (
            <button
              key={`${item.chunk.source}-${idx}`}
              type="button"
              className={`source-chip ${isOpen ? 'open' : ''}`}
              onClick={() => setExpandedIndex(isOpen ? null : idx)}
            >
              <span>{item.chunk.source || 'Untitled'}</span>
              <span className="score">{Number(item.score).toFixed(3)}</span>
            </button>
          );
        })}
      </div>
      {expandedIndex !== null && sources[expandedIndex] && (
        <div className="source-excerpt">
          {sources[expandedIndex].chunk.text}
        </div>
      )}
    </div>
  );
}

export default function ChatPanel({ api }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [messages, sending]);

  async function handleSend(event) {
    event.preventDefault();
    const prompt = input.trim();
    if (!prompt || sending) {
      return;
    }

    setError('');
    setInput('');
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: 'user', text: prompt }]);
    setSending(true);

    try {
      const response = await api.sendChatMessage({ message: prompt });
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          text: response.answer,
          sources: response.sources || [],
        },
      ]);
    } catch (err) {
      setError(err.message || 'Unable to generate a response.');
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="panel chat-panel" aria-label="Chat">
      <div className="panel-header">
        <h2>Ask your documents</h2>
        {messages.length > 0 && (
          <button
            type="button"
            className="text-button"
            onClick={() => {
              setMessages([]);
              setError('');
            }}
          >
            Clear
          </button>
        )}
      </div>

      <div className="chat-log">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <p className="chat-empty-title">Ready when you are</p>
            <p className="chat-empty-sub">
              Add a document on the left, then ask a question grounded in your notes.
            </p>
          </div>
        ) : (
          messages.map((msg) => (
            <div key={msg.id} className={`message ${msg.role}`}>
              <div className="message-bubble">{msg.text}</div>
              {msg.role === 'assistant' && <SourceChips sources={msg.sources} />}
            </div>
          ))
        )}

        {sending && <div className="thinking">Searching documents...</div>}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="chat-error" role="alert">
          <span>{error}</span>
          <button type="button" className="text-button" onClick={() => setError('')}>
            Dismiss
          </button>
        </div>
      )}

      <form className="chat-composer" onSubmit={handleSend}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask something about your catalog..."
          aria-label="Chat message"
          disabled={sending}
        />
        <button
          type="submit"
          className="btn-primary"
          disabled={sending || !input.trim()}
        >
          Send
        </button>
      </form>
    </section>
  );
}
