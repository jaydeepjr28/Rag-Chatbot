import { Component } from 'react';

const PLACEHOLDER_KEYS = new Set([
  '',
  'pk_test_replace_me',
  'pk_test_randomstring',
]);

export function isConfiguredClerkKey(key) {
  const trimmed = (key || '').trim();
  if (PLACEHOLDER_KEYS.has(trimmed)) {
    return false;
  }
  return trimmed.startsWith('pk_test_') || trimmed.startsWith('pk_live_');
}

export function ClerkSetupCard({ reason }) {
  return (
    <div className="setup-stage">
      <div className="panel setup-card" role="alert">
        <h1>Clerk key required</h1>
        <p>
          {reason ||
            'Clerk authentication is not configured yet because VITE_CLERK_PUBLISHABLE_KEY is missing or still a placeholder.'}
        </p>
        <p className="setup-steps">
          Set a valid publishable key from{' '}
          <a
            href="https://dashboard.clerk.com/last-active?path=api-keys"
            target="_blank"
            rel="noreferrer"
          >
            Clerk Dashboard → API Keys
          </a>{' '}
          in <code>frontend/.env</code>:
        </p>
        <pre className="setup-code">VITE_CLERK_PUBLISHABLE_KEY=pk_test_...</pre>
        <p className="setup-hint">
          Then restart <code>npm run dev</code> (or rebuild with <code>npm run build</code>).
        </p>
      </div>
    </div>
  );
}

export class ClerkErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return <ClerkSetupCard reason={this.state.error.message} />;
    }
    return this.props.children;
  }
}
