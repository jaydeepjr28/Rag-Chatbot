package store

import (
	"context"
	"fmt"
	"strings"

	"github.com/google/uuid"
	"github.com/qdrant/go-client/qdrant"
	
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
	qdrantClient *qdrant.Client
	collection   string
	llmClient    *llm.Client
}

// New connects to Qdrant and prepares our database so it's ready to use.
func New(qdrantURL string, qdrantAPIKey string, llmClient *llm.Client) (*Store, error) {
	
	// Qdrant needs the host and port separated, so we try to split the URL.
	host := qdrantURL
	port := 6334 // Default Qdrant port
	
	if strings.Contains(qdrantURL, ":") {
		urlParts := strings.Split(qdrantURL, ":")
		host = urlParts[0]
		// Read the port string into our integer variable
		fmt.Sscanf(urlParts[1], "%d", &port)
	}

	// Connect to the Qdrant database server
	client, err := qdrant.NewClient(&qdrant.Config{
		Host:   host,
		Port:   port,
		APIKey: qdrantAPIKey,
		// Only use TLS (https) if we have an API key (usually means we are in production)
		UseTLS: qdrantAPIKey != "",
	})
	
	if err != nil {
		return nil, err
	}

	// Ensure our "documents" collection exists. 
	// We use 768 dimensions because that's what the Gemini embedding model uses!
	_ = client.CreateCollection(context.Background(), &qdrant.CreateCollection{
		CollectionName: "documents",
		VectorsConfig: qdrant.NewVectorsConfig(&qdrant.VectorParams{
			Size:     768, 
			Distance: qdrant.Distance_Cosine, // Cosine distance is standard for text embeddings
		}),
	})
	// We ignore the error from CreateCollection because it usually just complains that it already exists.

	// Return our ready-to-use Store struct
	return &Store{
		qdrantClient: client,
		collection:   "documents",
		llmClient:    llmClient,
	}, nil
}

// splitIntoChunks breaks a big piece of text into smaller paragraphs.
// We do this because AI models are better at searching small chunks than entire books at once.
func splitIntoChunks(text string) []string {
	// Make sure all newlines are standard
	text = strings.ReplaceAll(text, "\r\n", "\n")
	
	// Split the text wherever there is a double newline (a blank line between paragraphs)
	paragraphs := strings.Split(text, "\n\n")
	
	var validChunks []string
	for _, paragraph := range paragraphs {
		paragraph = strings.TrimSpace(paragraph)
		// Only save it if it's not totally empty
		if paragraph != "" {
			validChunks = append(validChunks, paragraph)
		}
	}

	// If there were no blank lines, just treat the whole text as one big chunk
	if len(validChunks) == 0 && strings.TrimSpace(text) != "" {
		validChunks = append(validChunks, strings.TrimSpace(text))
	}
	
	return validChunks
}

// AddDocument takes raw text, breaks it into chunks, turns those chunks into numbers (embeddings), 
// and saves them to the Qdrant database.
func (store *Store) AddDocument(ctx context.Context, userID string, source string, text string, fileURL string) (Document, error) {
	chunks := splitIntoChunks(text)
	
	// Create a new random ID for this whole document
	documentID := uuid.New().String()

	var pointsToSave []*qdrant.PointStruct

	// Process each paragraph one by one
	for _, chunkText := range chunks {
		
		// 1. Turn the text into a list of numbers (an embedding) using Gemini
		embeddingNumbers, err := store.llmClient.GenerateEmbedding(ctx, chunkText)
		if err != nil {
			return Document{}, err
		}

		// 2. Create a random ID for this specific paragraph
		pointID := uuid.New().String()
		
		// 3. Create the data we want to save alongside the embedding numbers
		payloadData := map[string]any{
			"userId":  userID,
			"docId":   documentID,
			"source":  source,
			"text":    chunkText,
			"fileUrl": fileURL,
		}

		// 4. Create the final Point object and add it to our list
		newPoint := &qdrant.PointStruct{
			Id:      qdrant.NewIDUUID(pointID),
			Vectors: qdrant.NewVectors(embeddingNumbers...),
			Payload: qdrant.NewValueMap(payloadData),
		}
		
		pointsToSave = append(pointsToSave, newPoint)
	}

	// 5. If we successfully created points, send them all to Qdrant to be saved
	if len(pointsToSave) > 0 {
		_, err := store.qdrantClient.Upsert(ctx, &qdrant.UpsertPoints{
			CollectionName: store.collection,
			Wait:           qdrant.PtrOf(true), // Wait until they are saved before continuing
			Points:         pointsToSave,
		})
		if err != nil {
			return Document{}, err
		}
	}

	// Return a summary of what we just saved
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
	// Scroll through the database looking for chunks that belong to this userID
	scrollResults, err := store.qdrantClient.Scroll(ctx, &qdrant.ScrollPoints{
		CollectionName: store.collection,
		Filter: &qdrant.Filter{
			Must: []*qdrant.Condition{
				qdrant.NewMatchKeyword("userId", userID), // Only match this user!
			},
		},
		WithPayload: qdrant.NewWithPayload(true), // Make sure we get the text and source back
		Limit:       qdrant.PtrOf(uint32(1000)),
	})
	if err != nil {
		return nil, err
	}

	// Because we saved chunks, not whole documents, we might get back 10 chunks from the same document.
	// We use a map to easily group them back together by their Document ID.
	uniqueDocumentsMap := make(map[string]*Document)
	
	for _, databasePoint := range scrollResults {
		payload := databasePoint.GetPayload()
		documentID := payload["docId"].GetStringValue()
		
		if documentID == "" {
			continue // Skip it if it doesn't have an ID for some reason
		}

		// If this is the first time we've seen this Document ID, add it to our map
		if _, exists := uniqueDocumentsMap[documentID]; !exists {
			uniqueDocumentsMap[documentID] = &Document{
				ID:         documentID,
				Source:     payload["source"].GetStringValue(),
				FileURL:    payload["fileUrl"].GetStringValue(),
				ChunkCount: 1, // Start the count at 1 chunk
			}
		} else {
			// If we already added it, just increase the chunk count
			uniqueDocumentsMap[documentID].ChunkCount++
		}
	}

	// Convert our map back into a simple list (slice) to return to the caller
	var documentList []Document
	for _, documentPointer := range uniqueDocumentsMap {
		documentList = append(documentList, *documentPointer)
	}
	
	return documentList, nil
}

// Search takes a user's question, turns it into numbers, and finds the most similar chunks in the database.
func (store *Store) Search(ctx context.Context, userID string, userQuestion string, maxResults int) ([]Result, error) {
	
	// 1. Turn the user's question into an embedding (list of numbers)
	questionEmbedding, err := store.llmClient.GenerateEmbedding(ctx, userQuestion)
	if err != nil {
		return nil, err
	}

	// 2. Ask Qdrant to find chunks with embeddings that look similar to our question's embedding
	searchResults, err := store.qdrantClient.Query(ctx, &qdrant.QueryPoints{
		CollectionName: store.collection,
		Query:          qdrant.NewQuery(questionEmbedding...),
		Limit:          qdrant.PtrOf(uint64(maxResults)), // Only get the top X results
		Filter: &qdrant.Filter{
			Must: []*qdrant.Condition{
				qdrant.NewMatchKeyword("userId", userID), // Make sure we only search this user's documents!
			},
		},
		WithPayload: qdrant.NewWithPayload(true), // We need the text payload back!
	})
	
	if err != nil {
		return nil, err
	}

	// 3. Convert the Qdrant database results into our own simple Result struct
	var finalResults []Result
	for _, point := range searchResults {
		payload := point.GetPayload()
		
		newResult := Result{
			Score: float64(point.Score), // The score tells us how relevant Qdrant thinks this is
			Chunk: Chunk{
				Source: payload["source"].GetStringValue(),
				Text:   payload["text"].GetStringValue(),
			},
		}
		
		finalResults = append(finalResults, newResult)
	}
	
	return finalResults, nil
}
