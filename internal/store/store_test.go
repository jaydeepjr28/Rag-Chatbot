package store

import (
	"context"
	"os"
	"testing"

	"ragchatbot/internal/llm"
)

func getStore(t *testing.T) *Store {
	llmKey := os.Getenv("GEMINI_API_KEY")
	if llmKey == "" {
		t.Skip("skipping test; GEMINI_API_KEY not set")
	}
	llmClient, err := llm.NewClient(context.Background(), llmKey, "")
	if err != nil {
		t.Fatalf("failed to create llm client: %v", err)
	}
	s, err := New("localhost:6334", "", llmClient)
	if err != nil {
		t.Fatalf("failed to create store: %v", err)
	}
	return s
}

func TestSearchRanksRelevantChunkFirst(t *testing.T) {
	s := getStore(t)
	userID := "test-user-1"
	ctx := context.Background()
	_, _ = s.AddDocument(ctx, userID, "bio.txt", "The mitochondria is the powerhouse of the cell and produces ATP.", "")
	_, _ = s.AddDocument(ctx, userID, "cooking.txt", "To make a good omelette, whisk the eggs and add a pinch of salt.", "")
	_, _ = s.AddDocument(ctx, userID, "space.txt", "The moon orbits the earth roughly every twenty seven days.", "")

	results, err := s.Search(ctx, userID, "what does the mitochondria produce", 3)
	if err != nil {
		t.Fatalf("search failed: %v", err)
	}
	if len(results) == 0 {
		t.Fatal("expected at least one result")
	}
	if results[0].Chunk.Source != "bio.txt" {
		t.Fatalf("expected bio.txt to rank first, got %s (score=%f)", results[0].Chunk.Source, results[0].Score)
	}
	if results[0].Score <= 0 {
		t.Fatalf("expected positive score, got %f", results[0].Score)
	}
}

func TestSearchEmptyStoreReturnsNil(t *testing.T) {
	s := getStore(t)
	userID := "test-user-1"
	ctx := context.Background()
	results, err := s.Search(ctx, userID, "anything", 3)
	if err != nil {
		t.Fatalf("search failed: %v", err)
	}
	if len(results) != 0 {
		t.Fatalf("expected empty results on empty store, got %v", results)
	}
}

func TestAddDocumentChunksLongText(t *testing.T) {
	s := getStore(t)
	userID := "test-user-1"
	ctx := context.Background()
	long := ""
	for i := 0; i < 50; i++ {
		long += "This is a fairly long paragraph about testing chunking behavior in the store package.\n\n"
	}
	doc, err := s.AddDocument(ctx, userID, "long.txt", long, "")
	if err != nil {
		t.Fatalf("add document failed: %v", err)
	}
	if doc.ChunkCount < 2 {
		t.Fatalf("expected long text to be split into multiple chunks, got %d", doc.ChunkCount)
	}
}

func TestStoreIsolationBetweenUsers(t *testing.T) {
	s := getStore(t)
	u1 := "user-1"
	u2 := "user-2"
	ctx := context.Background()

	_, _ = s.AddDocument(ctx, u1, "u1.txt", "Only user 1 knows the secret password is banana", "")
	
	results, err := s.Search(ctx, u2, "password", 3)
	if err != nil {
		t.Fatalf("search failed: %v", err)
	}
	if len(results) > 0 {
		t.Fatalf("user 2 should not see user 1's documents, got %d results", len(results))
	}
}
