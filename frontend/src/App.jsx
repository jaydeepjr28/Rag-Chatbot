import { useCallback, useEffect, useMemo, useState } from 'react';
import { createApiClient, fetchCurrentUser } from './api/client';
import AuthForm from './components/AuthForm';
import ChatPanel from './components/ChatPanel';
import DocumentPanel from './components/DocumentPanel';

const TOKEN_STORAGE_KEY = 'rag_chatbot_jwt';

export function Workspace({ api }) {
  const [documents, setDocuments] = useState([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [docsError, setDocsError] = useState('');

  const refreshDocuments = useCallback(async () => {
    setLoadingDocs(true);
    setDocsError('');
    try {
      const list = await api.listDocuments();
      setDocuments(Array.isArray(list) ? list : []);
    } catch (err) {
      setDocsError(err.message || 'Failed to load documents.');
    } finally {
      setLoadingDocs(false);
    }
  }, [api]);

  useEffect(() => {
    refreshDocuments();
  }, [refreshDocuments]);

  function handleDocumentAdded(newDoc) {
    setDocuments((prev) => {
      const filtered = prev.filter((item) => item.id !== newDoc.id);
      return [newDoc, ...filtered];
    });
  }

  return (
    <main className="workspace">
      <DocumentPanel
        api={api}
        documents={documents}
        loading={loadingDocs}
        error={docsError}
        onRefresh={refreshDocuments}
        onDocumentAdded={handleDocumentAdded}
      />
      <ChatPanel api={api} />
    </main>
  );
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY) || '');
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(() =>
    Boolean(localStorage.getItem(TOKEN_STORAGE_KEY))
  );

  const handleSignOut = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken('');
    setUser(null);
  }, []);

  useEffect(() => {
    let active = true;
    if (!token) {
      setCheckingSession(false);
      setUser(null);
      return () => {
        active = false;
      };
    }

    if (user) {
      setCheckingSession(false);
      return () => {
        active = false;
      };
    }

    setCheckingSession(true);
    fetchCurrentUser(token)
      .then((profile) => {
        if (active) {
          setUser(profile);
        }
      })
      .catch(() => {
        if (active) {
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          setToken('');
          setUser(null);
        }
      })
      .finally(() => {
        if (active) {
          setCheckingSession(false);
        }
      });

    return () => {
      active = false;
    };
  }, [token, user]);

  function handleAuthenticated({ token: nextToken, user: nextUser }) {
    localStorage.setItem(TOKEN_STORAGE_KEY, nextToken);
    setToken(nextToken);
    setUser(nextUser);
  }

  const api = useMemo(
    () => createApiClient(() => token, handleSignOut),
    [token, handleSignOut]
  );

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <h1>The Stacks</h1>
        </div>
        {user && (
          <div className="user-bar">
            <span className="user-email">{user.email}</span>
            <button type="button" className="btn-secondary" onClick={handleSignOut}>
              Sign out
            </button>
          </div>
        )}
      </header>

      {checkingSession ? (
        <main className="auth-stage">
          <p className="session-status">Checking session...</p>
        </main>
      ) : user ? (
        <Workspace api={api} />
      ) : (
        <main className="auth-stage">
          <AuthForm onAuthenticated={handleAuthenticated} />
        </main>
      )}
    </div>
  );
}
