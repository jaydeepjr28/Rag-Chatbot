import { useRef, useState } from 'react';

export default function DocumentPanel({
  api,
  documents,
  loading,
  error,
  onRefresh,
  onDocumentAdded,
}) {
  const [mode, setMode] = useState('file');
  const [source, setSource] = useState('');
  const [text, setText] = useState('');
  const [selectedFile, setSelectedFile] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState('');
  const fileInputRef = useRef(null);

  function handleSelectFile(file) {
    setSelectedFile(file || null);
    setFormError('');
    if (file && !source.trim()) {
      setSource(file.name);
    }
  }

  function clearSelectedFile() {
    setSelectedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setFormError('');

    if (mode === 'file' && !selectedFile) {
      setFormError('Select a PDF or text file first.');
      return;
    }
    if (mode === 'text' && !text.trim()) {
      setFormError('Enter some text to index.');
      return;
    }

    setSubmitting(true);
    try {
      const created =
        mode === 'file'
          ? await api.uploadDocument({ file: selectedFile, source: source.trim() })
          : await api.addDocument({ source: source.trim(), text: text.trim() });

      setSource('');
      setText('');
      clearSelectedFile();
      onDocumentAdded(created);
    } catch (err) {
      setFormError(err.message || 'Failed to add document.');
    } finally {
      setSubmitting(false);
    }
  }

  function handleDrop(event) {
    event.preventDefault();
    event.stopPropagation();
    setIsDragging(false);
    const file = event.dataTransfer?.files?.[0];
    if (file) {
      handleSelectFile(file);
    }
  }

  const canSubmit =
    !submitting && (mode === 'file' ? Boolean(selectedFile) : Boolean(text.trim()));

  return (
    <aside className="panel sidebar" aria-label="Knowledge base">
      <div className="panel-header">
        <h2>Documents</h2>
        <span className="badge">{documents.length}</span>
      </div>

      <form className="ingest-form" onSubmit={handleSubmit}>
        <div className="tabs" role="tablist" aria-label="Add document method">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'file'}
            className={`tab ${mode === 'file' ? 'active' : ''}`}
            onClick={() => {
              setMode('file');
              setFormError('');
            }}
          >
            Upload file
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'text'}
            className={`tab ${mode === 'text' ? 'active' : ''}`}
            onClick={() => {
              setMode('text');
              setFormError('');
            }}
          >
            Paste text
          </button>
        </div>

        <div className="field">
          <label htmlFor="doc-source">Source name</label>
          <input
            id="doc-source"
            type="text"
            value={source}
            onChange={(e) => setSource(e.target.value)}
            placeholder={mode === 'file' ? 'Optional filename override' : 'e.g. notes.txt'}
          />
        </div>

        {mode === 'file' ? (
          <div className="field">
            <div
              role="button"
              tabIndex={0}
              className={`dropzone ${isDragging ? 'dragging' : ''}`}
              onClick={() => fileInputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              onDragEnter={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setIsDragging(false);
              }}
              onDrop={handleDrop}
            >
              <input
                ref={fileInputRef}
                type="file"
                className="sr-only"
                aria-label="Choose file"
                onChange={(e) => handleSelectFile(e.target.files?.[0])}
              />
              {selectedFile ? (
                <div className="selected-file">
                  <span className="selected-name">{selectedFile.name}</span>
                  <span className="selected-size">
                    {Math.max(1, Math.round(selectedFile.size / 1024))} KB
                  </span>
                </div>
              ) : (
                <p className="dropzone-hint">
                  Drop a <strong>.pdf</strong> or <strong>.txt</strong> file here, or{' '}
                  <span>browse</span>
                </p>
              )}
            </div>
            {selectedFile && (
              <button
                type="button"
                className="text-button"
                onClick={clearSelectedFile}
              >
                Clear file
              </button>
            )}
          </div>
        ) : (
          <div className="field">
            <label htmlFor="doc-text">Content</label>
            <textarea
              id="doc-text"
              rows={5}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste text to index into your knowledge base..."
            />
          </div>
        )}

        {formError && (
          <p className="inline-error" role="alert">
            {formError}
          </p>
        )}

        <button type="submit" className="btn-primary full" disabled={!canSubmit}>
          {submitting
            ? 'Indexing...'
            : mode === 'file'
              ? 'Upload & index'
              : 'Save & index'}
        </button>
      </form>

      <div className="catalog-section">
        <div className="catalog-header">
          <span>Indexed catalog</span>
          <button
            type="button"
            className="text-button"
            onClick={onRefresh}
            disabled={loading}
          >
            {loading ? 'Loading...' : 'Refresh'}
          </button>
        </div>

        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}

        {!loading && documents.length === 0 ? (
          <p className="empty-catalog">No documents indexed yet.</p>
        ) : (
          <ul className="catalog-list">
            {documents.map((doc) => (
              <li key={doc.id} className="catalog-item">
                <span className="doc-source" title={doc.source}>
                  {doc.fileUrl ? (
                    <a href={doc.fileUrl} target="_blank" rel="noreferrer">
                      {doc.source}
                    </a>
                  ) : (
                    doc.source
                  )}
                </span>
                <span className="doc-chunks">
                  {doc.chunkCount} {doc.chunkCount === 1 ? 'chunk' : 'chunks'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
