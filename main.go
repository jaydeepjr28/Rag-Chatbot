package main

import (
	"context"
	"log"
	"os"

	"github.com/gin-gonic/gin"
	"github.com/clerk/clerk-sdk-go/v2"

	"ragchatbot/internal/api"
	"ragchatbot/internal/config"
	"ragchatbot/internal/llm"
	"ragchatbot/internal/middleware"
	"ragchatbot/internal/store"
)

func main() {
	// 1. Load our secret environment variables from the .env file
	// This lets us keep API keys out of our actual code.
	config.LoadDotEnv(".env")

	// 2. Set up the Google Gemini AI
	geminiAPIKey := os.Getenv("GEMINI_API_KEY")
	if geminiAPIKey == "" {
		log.Println("WARNING: GEMINI_API_KEY is not set. You won't be able to chat with the AI!")
	}
	
	geminiModel := os.Getenv("GEMINI_MODEL")
	
	// Create our connection to the AI using the keys we just loaded
	aiClient, err := llm.NewClient(context.Background(), geminiAPIKey, geminiModel)
	if err != nil {
		log.Fatalf("Fatal Error: Failed to initialize AI client: %v", err)
	}

	// 3. Set up Clerk Authentication (User Login System)
	clerkSecretKey := os.Getenv("CLERK_SECRET_KEY")
	if clerkSecretKey == "" {
		log.Println("WARNING: CLERK_SECRET_KEY is not set. User login won't work.")
	} else {
		// Tell the Clerk library what our secret key is so it can verify users
		clerk.SetKey(clerkSecretKey)
	}

	// 4. Set up the Qdrant Vector Database
	qdrantDatabaseURL := os.Getenv("QDRANT_URL")
	qdrantDatabaseKey := os.Getenv("QDRANT_API_KEY")
	
	// Create the connection to the database, giving it the AI client too so it can generate embeddings
	databaseStore, err := store.New(qdrantDatabaseURL, qdrantDatabaseKey, aiClient)
	if err != nil {
		log.Fatalf("Fatal Error: Failed to connect to Qdrant Database: %v", err)
	}

	// 5. Create our main Server object that holds all our connections
	appServer := &api.Server{
		Store: databaseStore,
		LLM:   aiClient,
	}

	// 6. Set up the Web Server (Router) using the Gin library
	router := gin.Default()

	// Add CORS middleware so our frontend web page can talk to this backend server without getting blocked
	router.Use(middleware.CORS())

	// Tell the router to serve all our HTML, CSS, and JS files from the "web/static" folder
	router.Static("/static", "./web/static")
	// If the user visits the root page "/", just send them the main index.html file
	router.StaticFile("/", "./web/static/index.html")

	// 7. Define our secure API routes
	apiRoutes := router.Group("/api")
	// Every request to /api/* MUST have a valid login token (checked by our RequireAuth middleware)
	apiRoutes.Use(middleware.RequireAuth())
	
	// Route requests to the correct functions inside our appServer
	apiRoutes.GET("/documents", appServer.GetDocuments)
	apiRoutes.POST("/documents", appServer.AddDocument)
	apiRoutes.POST("/upload", appServer.UploadDocument)
	apiRoutes.POST("/chat", appServer.Chat)

	// 8. Start the web server!
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080" // Default to port 8080 if not specified
	}
	address := ":" + port

	log.Printf("🤖 RAG chatbot is now running! Open your browser and go to http://localhost%s", address)
	
	// Run the server. This function will block forever unless it crashes.
	if err := router.Run(address); err != nil {
		log.Fatalf("Fatal Error: Server crashed: %v", err)
	}
}
