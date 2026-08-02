 package api

import (
	"context"
	"io"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/cloudinary/cloudinary-go/v2"
	"github.com/cloudinary/cloudinary-go/v2/api/uploader"
	"github.com/gin-gonic/gin"

	"ragchatbot/internal/llm"
	"ragchatbot/internal/store"
)

// Server holds our database connection (Store) and our AI connection (LLM).
// By putting them in a struct, we can easily share them across all our route handlers.
type Server struct {
	Store *store.Store
	LLM   *llm.Client
}

// getUserID is a helper function that gets the user's ID from the request context.
// Our authentication middleware puts it there if they are logged in.
func getUserID(ginContext *gin.Context) string {
	userID, exists := ginContext.Get("userID")
	if !exists {
		// If they aren't logged in, we just call them "anonymous"
		return "anonymous"
	}
	return userID.(string)
}

// GetDocuments handles requests to see a list of the user's saved documents.
func (server *Server) GetDocuments(ginContext *gin.Context) {
	userID := getUserID(ginContext)
	
	// Ask the database for this user's documents
	docs, err := server.Store.Documents(ginContext.Request.Context(), userID)
	if err != nil {
		// If something went wrong, tell the user there was a server error
		ginContext.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	
	// Send the list of documents back as JSON
	ginContext.JSON(http.StatusOK, docs)
}

// AddDocument handles when a user pastes text directly into our app.
func (server *Server) AddDocument(ginContext *gin.Context) {
	userID := getUserID(ginContext)
	
	// We expect the user to send us JSON containing a "source" name and some "text"
	var requestBody struct {
		Source string `json:"source"`
		Text   string `json:"text"`
	}
	
	// Try to read the JSON from the user's request
	err := ginContext.ShouldBindJSON(&requestBody)
	if err != nil {
		ginContext.JSON(http.StatusBadRequest, gin.H{"error": "invalid json"})
		return
	}
	
	// Clean up the text by removing extra spaces at the ends
	text := strings.TrimSpace(requestBody.Text)
	if text == "" {
		ginContext.JSON(http.StatusBadRequest, gin.H{"error": "text is empty"})
		return
	}
	
	// If the user didn't give this text a source name, make one up
	source := strings.TrimSpace(requestBody.Source)
	if source == "" {
		source = "pasted-text"
	}
	
	// Save the document to our database
	// We pass an empty string "" at the end because there is no file URL for pasted text
	doc, err := server.Store.AddDocument(ginContext.Request.Context(), userID, source, text, "")
	if err != nil {
		ginContext.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	
	// Tell the user we successfully created it (Status 201)
	ginContext.JSON(http.StatusCreated, doc)
}

// UploadDocument handles when a user uploads a physical file (like a PDF or txt file).
func (server *Server) UploadDocument(ginContext *gin.Context) {
	userID := getUserID(ginContext)
	
	// 1. Get the file out of the user's form submission
	fileHeader, err := ginContext.FormFile("file")
	if err != nil {
		ginContext.JSON(http.StatusBadRequest, gin.H{"error": "missing file"})
		return
	}

	// 2. See if they provided a custom source name, otherwise use the original file name
	source := strings.TrimSpace(ginContext.PostForm("source"))
	if source == "" {
		source = fileHeader.Filename
	}

	// 3. Open the file so we can read it
	openedFile, err := fileHeader.Open()
	if err != nil {
		ginContext.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	defer openedFile.Close() // Make sure we close it when we're done!

	// 4. Read the entire file into our computer's memory
	contentBytes, err := io.ReadAll(openedFile)
	if err != nil {
		ginContext.JSON(http.StatusInternalServerError, gin.H{"error": "failed to read file"})
		return
	}

	// Convert the file bytes into a normal string
	text := strings.TrimSpace(string(contentBytes))
	if text == "" {
		ginContext.JSON(http.StatusBadRequest, gin.H{"error": "file is empty"})
		return
	}

	// 5. If we have a Cloudinary account set up, let's upload the file there too
	// This lets us provide a download link later.
	cloudinaryURL := ""
	cloudinaryConfigURL := os.Getenv("CLOUDINARY_URL")
	
	if cloudinaryConfigURL != "" {
		cloudinaryClient, err := cloudinary.NewFromURL(cloudinaryConfigURL)
		if err == nil {
			// Upload the file bytes to a folder called "rag_chatbot"
			uploadResponse, err := cloudinaryClient.Upload.Upload(ginContext.Request.Context(), contentBytes, uploader.UploadParams{
				Folder: "rag_chatbot",
			})
			if err == nil {
				// Save the secure link so we can put it in our database
				cloudinaryURL = uploadResponse.SecureURL
			}
		}
	}

	// 6. Save the document text and the Cloudinary URL to our vector database
	doc, err := server.Store.AddDocument(ginContext.Request.Context(), userID, source, text, cloudinaryURL)
	if err != nil {
		ginContext.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	
	// Tell the user we successfully created it
	ginContext.JSON(http.StatusCreated, doc)
}

// Chat handles asking the AI a question about the user's documents.
func (server *Server) Chat(ginContext *gin.Context) {
	userID := getUserID(ginContext)
	
	// We expect a simple JSON message from the user
	var requestBody struct {
		Message string `json:"message"`
	}
	
	err := ginContext.ShouldBindJSON(&requestBody)
	if err != nil {
		ginContext.JSON(http.StatusBadRequest, gin.H{"error": "invalid json"})
		return
	}
	
	userMessage := strings.TrimSpace(requestBody.Message)
	if userMessage == "" {
		ginContext.JSON(http.StatusBadRequest, gin.H{"error": "message is empty"})
		return
	}

	// 1. Search the database for the top 4 most relevant pieces of information
	searchResults, err := server.Store.Search(ginContext.Request.Context(), userID, userMessage, 4)
	if err != nil {
		ginContext.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}

	// 2. Build a big string that contains all the information we found
	var contextBuilder strings.Builder
	for _, result := range searchResults {
		contextBuilder.WriteString("Source: " + result.Chunk.Source + "\n")
		contextBuilder.WriteString(result.Chunk.Text + "\n\n")
	}
	
	if contextBuilder.Len() == 0 {
		contextBuilder.WriteString("No relevant documents found.")
	}

	// 3. Create the secret instructions for the AI
	systemPrompt := "You are a helpful assistant. Use these excerpts to answer:\n" + contextBuilder.String()

	// 4. Give the AI up to 55 seconds to think and answer
	timeoutContext, cancel := context.WithTimeout(ginContext.Request.Context(), 55*time.Second)
	defer cancel() // Always cancel timeouts so we don't leak memory

	// 5. Ask the AI!
	aiAnswer, err := server.LLM.Complete(timeoutContext, systemPrompt, userMessage)
	if err != nil {
		ginContext.JSON(http.StatusBadGateway, gin.H{"error": err.Error()})
		return
	}

	// 6. Send the AI's answer and the sources we used back to the user
	ginContext.JSON(http.StatusOK, gin.H{
		"answer": aiAnswer,
		"sources": searchResults,
	})
}
