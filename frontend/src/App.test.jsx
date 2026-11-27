import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Workspace } from './App';
import {
  ClerkErrorBoundary,
  isConfiguredClerkKey,
} from './components/ClerkSetupCard';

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

describe('Clerk key validation and error boundary', () => {
  it('rejects placeholder and empty Clerk publishable keys', () => {
    expect(isConfiguredClerkKey('')).toBe(false);
    expect(isConfiguredClerkKey('pk_test_replace_me')).toBe(false);
    expect(isConfiguredClerkKey('pk_test_randomstring')).toBe(false);
    expect(isConfiguredClerkKey('pk_test_validlookingkey123')).toBe(true);
  });

  it('catches ClerkProvider errors in ClerkErrorBoundary', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function BrokenProvider() {
      throw new Error('The publishableKey passed to Clerk is invalid.');
    }

    render(
      <ClerkErrorBoundary>
        <BrokenProvider />
      </ClerkErrorBoundary>
    );

    expect(screen.getByRole('alert')).toHaveTextContent('Clerk key required');
    expect(
      screen.getByText('The publishableKey passed to Clerk is invalid.')
    ).toBeInTheDocument();
    consoleSpy.mockRestore();
  });
});
