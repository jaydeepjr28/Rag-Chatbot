import { useCallback, useEffect, useMemo, useState } from 'react';
import { SignIn, SignedIn, SignedOut, UserButton, useAuth } from '@clerk/clerk-react';
import { createApiClient } from './api/client';
import ChatPanel from './components/ChatPanel';
import DocumentPanel from './components/DocumentPanel';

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

function AuthenticatedWorkspace() {
  const { getToken } = useAuth();
  const api = useMemo(() => createApiClient(getToken), [getToken]);
  return <Workspace api={api} />;
}

export default function App() {
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <h1>The Stacks</h1>
        </div>
        <SignedIn>
          <UserButton />
        </SignedIn>
      </header>

      <SignedOut>
        <main className="auth-stage">
          <SignIn />
        </main>
      </SignedOut>

      <SignedIn>
        <AuthenticatedWorkspace />
      </SignedIn>
    </div>
  );
}
