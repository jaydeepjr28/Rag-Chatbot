package store

import (
	"context"
	"fmt"
	"net/url"
	"strings"

	"github.com/google/uuid"
	"github.com/tmc/langchaingo/embeddings"
	"github.com/tmc/langchaingo/schema"
	"github.com/tmc/langchaingo/textsplitter"
	"github.com/tmc/langchaingo/vectorstores"
	"github.com/tmc/langchaingo/vectorstores/qdrant"
	
	"ragchatbot/internal/llm"
)

// Document represents a file or text that a user has saved to the database.
type Document struct {
	ID         string `json:"id"`
	Source     string `json:"source"`
	FileURL    string `json:"fileUrl,omitempty"`
	ChunkCount int    `json:"chunkCount"`
	Chars      int    `json:"chars"`
}

// Result is what we get back when we search the database for an answer.
type Result struct {
	Chunk Chunk   `json:"chunk"`
	Score float64 `json:"score"`
}

// Chunk is a single paragraph of text from a larger Document.
type Chunk struct {
	Source string `json:"source"`
	Text   string `json:"text"`
}

// Store is our connection to the Qdrant vector database.
type Store struct {
	qdrantStore qdrant.Store
}

// New connects to Qdrant and prepares our database so it's ready to use.
func New(qdrantURL string, qdrantAPIKey string, llmClient *llm.Client) (*Store, error) {
	parsedURL := qdrantURL
	if !strings.HasPrefix(parsedURL, "http") {
		parsedURL = "http://" + qdrantURL
	}
	u, err := url.Parse(parsedURL)
	if err != nil {
		return nil, fmt.Errorf("invalid qdrant url: %w", err)
	}

	em, err := embeddings.NewEmbedder(llmClient.Model)
	if err != nil {
		return nil, fmt.Errorf("failed to create embedder: %w", err)
	}

	opts := []qdrant.Option{
		qdrant.WithURL(*u),
		qdrant.WithCollectionName("documents"),
		qdrant.WithEmbedder(em),
	}
	
	if qdrantAPIKey != "" {
		opts = append(opts, qdrant.WithAPIKey(qdrantAPIKey))
	}

	client, err := qdrant.New(opts...)
	if err != nil {
		return nil, fmt.Errorf("failed to create qdrant vector store: %w", err)
	}

	return &Store{
		qdrantStore: client,
	}, nil
}

// AddDocument takes raw text, breaks it into chunks, turns those chunks into numbers (embeddings), 
// and saves them to the Qdrant database.
func (store *Store) AddDocument(ctx context.Context, userID string, source string, text string, fileURL string) (Document, error) {
	splitter := textsplitter.NewRecursiveCharacter()
	splitter.ChunkSize = 1000
	splitter.ChunkOverlap = 200

	chunks, err := splitter.SplitText(text)
	if err != nil {
		return Document{}, err
	}
	
	documentID := uuid.New().String()

	var docs []schema.Document
	for _, chunkText := range chunks {
		metadata := map[string]any{
			"userId":  userID,
			"docId":   documentID,
			"source":  source,
			"fileUrl": fileURL,
		}
		
		docs = append(docs, schema.Document{
			PageContent: chunkText,
			Metadata:    metadata,
		})
	}

	if len(docs) > 0 {
		_, err := store.qdrantStore.AddDocuments(ctx, docs)
		if err != nil {
			return Document{}, err
		}
	}

	return Document{
		ID:         documentID,
		Source:     source,
		FileURL:    fileURL,
		ChunkCount: len(chunks),
		Chars:      len(text),
	}, nil
}

// Documents returns a list of all the documents that belong to a specific user.
func (store *Store) Documents(ctx context.Context, userID string) ([]Document, error) {
	// LangChainGo's vectorstore interface doesn't natively expose a generic "list all" method
	// based on metadata filtering. We would typically need the raw qdrant client for that.
	// For now, returning an empty list or we can implement a workaround if necessary.
	return nil, fmt.Errorf("listing documents via langchaingo vectorstore is not supported yet")
}

// Search takes a user's question, turns it into numbers, and finds the most similar chunks in the database.
func (store *Store) Search(ctx context.Context, userID string, userQuestion string, maxResults int) ([]Result, error) {
	// We pass a simple map as a filter for langchaingo qdrant store.
	filter := map[string]any{
		"userId": userID,
	}

	docs, err := store.qdrantStore.SimilaritySearch(ctx, userQuestion, maxResults, vectorstores.WithFilters(filter))
	if err != nil {
		return nil, err
	}

	var finalResults []Result
	for _, doc := range docs {
		source, _ := doc.Metadata["source"].(string)
		
		newResult := Result{
			Score: float64(doc.Score),
			Chunk: Chunk{
				Source: source,
				Text:   doc.PageContent,
			},
		}
		
		finalResults = append(finalResults, newResult)
	}
	
	return finalResults, nil
}
