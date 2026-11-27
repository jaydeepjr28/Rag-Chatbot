/**
 * Minimal API client for The Stacks FastAPI backend.
 */
export function createApiClient(getToken) {
  async function request(path, options = {}) {
    const token = await getToken();
    const headers = new Headers(options.headers || {});
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    const response = await fetch(path, {
      ...options,
      headers,
    });

    let data = null;
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      data = await response.json();
    } else {
      const text = await response.text();
      if (text) {
        data = { error: text };
      }
    }

    if (!response.ok) {
      throw new Error(data?.error || data?.detail || `Request failed (${response.status})`);
    }

    return data;
  }

  return {
    listDocuments() {
      return request('/api/documents');
    },

    addDocument({ source, text }) {
      return request('/api/documents', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source, text }),
      });
    },

    uploadDocument({ file, source }) {
      const formData = new FormData();
      formData.append('file', file);
      if (source) {
        formData.append('source', source);
      }
      return request('/api/upload', {
        method: 'POST',
        body: formData,
      });
    },

    sendChatMessage({ message }) {
      return request('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      });
    },
  };
}
