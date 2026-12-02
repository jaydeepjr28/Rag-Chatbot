/**
 * Minimal API client for The Stacks FastAPI backend.
 */
async function parseResponse(response) {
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
  return data;
}

export async function registerUser({ email, password }) {
  const response = await fetch('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  const data = await parseResponse(response);
  if (!response.ok) {
    throw new Error(data?.error || data?.detail || `Registration failed (${response.status})`);
  }
  return data;
}

export async function loginUser({ email, password }) {
  const response = await fetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  const data = await parseResponse(response);
  if (!response.ok) {
    throw new Error(data?.error || data?.detail || `Login failed (${response.status})`);
  }
  return data;
}

export async function fetchCurrentUser(token) {
  const response = await fetch('/api/auth/me', {
    headers: { Authorization: `Bearer ${token}` },
  });
  const data = await parseResponse(response);
  if (!response.ok) {
    throw new Error(data?.error || data?.detail || `Session invalid (${response.status})`);
  }
  return data;
}

export function createApiClient(getToken, onUnauthorized) {
  async function request(path, options = {}) {
    const token = getToken();
    const headers = new Headers(options.headers || {});
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    const response = await fetch(path, {
      ...options,
      headers,
    });

    const data = await parseResponse(response);

    if (response.status === 401 && onUnauthorized) {
      onUnauthorized();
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
