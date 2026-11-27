import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { ClerkProvider } from '@clerk/clerk-react';
import App from './App';
import {
  ClerkErrorBoundary,
  ClerkSetupCard,
  isConfiguredClerkKey,
} from './components/ClerkSetupCard';
import './styles.css';

const publishableKey = (import.meta.env.VITE_CLERK_PUBLISHABLE_KEY || '').trim();

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {isConfiguredClerkKey(publishableKey) ? (
      <ClerkErrorBoundary>
        <ClerkProvider publishableKey={publishableKey}>
          <App />
        </ClerkProvider>
      </ClerkErrorBoundary>
    ) : (
      <ClerkSetupCard />
    )}
  </StrictMode>
);
