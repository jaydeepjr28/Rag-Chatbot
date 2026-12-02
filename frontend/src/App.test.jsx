import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App, { Workspace } from './App';
import AuthForm from './components/AuthForm';

function createMockApi(overrides = {}) {
  return {
    listDocuments: vi.fn().mockResolvedValue([
      { id: '1', source: 'handbook.pdf', chunkCount: 4, chars: 3200 },
    ]),
    addDocument: vi.fn().mockResolvedValue({
      id: '2',
      source: 'notes.txt',
      chunkCount: 1,
      chars: 25,
    }),
    uploadDocument: vi.fn().mockResolvedValue({
      id: '3',
      source: 'spec.txt',
      chunkCount: 2,
      chars: 1400,
    }),
    sendChatMessage: vi.fn().mockResolvedValue({
      answer: 'The handbook states PTO starts on day one.',
      sources: [
        {
          chunk: { source: 'handbook.pdf', text: 'PTO accrues starting on day one.' },
          score: 0.912,
        },
      ],
    }),
    ...overrides,
  };
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe('Workspace', () => {
  it('loads and displays catalogued documents', async () => {
    const api = createMockApi();
    render(<Workspace api={api} />);

    expect(await screen.findByText('handbook.pdf')).toBeInTheDocument();
    expect(screen.getByText('4 chunks')).toBeInTheDocument();
  });

  it('switches to Paste text mode and indexes pasted content', async () => {
    const user = userEvent.setup();
    const api = createMockApi();
    render(<Workspace api={api} />);

    await screen.findByText('handbook.pdf');
    await user.click(screen.getByRole('tab', { name: 'Paste text' }));
    await user.type(screen.getByLabelText('Source name'), 'notes.txt');
    await user.type(screen.getByLabelText('Content'), 'Minimalist RAG note body.');
    await user.click(screen.getByRole('button', { name: 'Save & index' }));

    await waitFor(() => {
      expect(api.addDocument).toHaveBeenCalledWith({
        source: 'notes.txt',
        text: 'Minimalist RAG note body.',
      });
    });
    expect(await screen.findByText('notes.txt')).toBeInTheDocument();
  });

  it('uploads a file and updates the catalog', async () => {
    const user = userEvent.setup();
    const api = createMockApi();
    render(<Workspace api={api} />);

    await screen.findByText('handbook.pdf');
    const file = new File(['hello world'], 'spec.txt', { type: 'text/plain' });
    await user.upload(screen.getByLabelText('Choose file'), file);
    await user.click(screen.getByRole('button', { name: 'Upload & index' }));

    await waitFor(() => {
      expect(api.uploadDocument).toHaveBeenCalledWith({
        file,
        source: 'spec.txt',
      });
    });
    expect(await screen.findByText('spec.txt')).toBeInTheDocument();
  });

  it('sends chat questions and expands source excerpts', async () => {
    const user = userEvent.setup();
    const api = createMockApi();
    render(<Workspace api={api} />);

    await screen.findByText('handbook.pdf');
    await user.type(screen.getByLabelText('Chat message'), 'When does PTO start?');
    await user.click(screen.getByRole('button', { name: 'Send' }));

    expect(
      await screen.findByText('The handbook states PTO starts on day one.')
    ).toBeInTheDocument();

    const sourceChip = screen.getByRole('button', { name: /handbook\.pdf/i });
    await user.click(sourceChip);
    expect(screen.getByText('PTO accrues starting on day one.')).toBeInTheDocument();
  });
});

describe('JWT Authentication', () => {
  it('validates short password on Create account', async () => {
    const user = userEvent.setup();
    const onAuthenticated = vi.fn();
    render(<AuthForm onAuthenticated={onAuthenticated} />);

    await user.click(screen.getByRole('tab', { name: 'Create account' }));
    await user.type(screen.getByLabelText('Email'), 'alice@example.com');
    await user.type(screen.getByLabelText('Password'), 'short');
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Password must be at least 8 characters.'
    );
    expect(onAuthenticated).not.toHaveBeenCalled();
  });

  it('signs in, stores JWT, loads workspace, and signs out', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      if (url === '/api/auth/login') {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              token: 'jwt-token-123',
              user: { id: 'u1', email: 'alice@example.com' },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } }
          )
        );
      }
      if (url === '/api/documents') {
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          })
        );
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    render(<App />);

    await user.type(screen.getByLabelText('Email'), 'alice@example.com');
    await user.type(screen.getByLabelText('Password'), 'supersecret123');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByText('alice@example.com')).toBeInTheDocument();
    expect(localStorage.getItem('rag_chatbot_jwt')).toBe('jwt-token-123');
    expect(await screen.findByText('No documents indexed yet.')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(localStorage.getItem('rag_chatbot_jwt')).toBeNull();
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });
});
