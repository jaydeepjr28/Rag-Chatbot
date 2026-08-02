package llm

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"time"
)

// Client is our connection to the Google Gemini AI.
type Client struct {
	APIKey string
	Model  string
	HTTP   *http.Client // We use this to make web requests to Google's servers
}

// NewClient creates a new Gemini client ready to talk to the AI.
func NewClient(apiKey string, model string) *Client {
	// If the user didn't specify a model, we'll use a fast default one.
	if model == "" {
		model = "gemini-2.0-flash"
	}
	
	return &Client{
		APIKey: apiKey,
		Model:  model,
		// We set a 60-second timeout so the app doesn't hang forever if Google is slow
		HTTP:   &http.Client{Timeout: 60 * time.Second},
	}
}

// Complete asks the Gemini AI a question and gets the text answer back.
// The systemPrompt tells the AI how to act (e.g., "You are a helpful assistant").
func (client *Client) Complete(ctx context.Context, systemPrompt string, userPrompt string) (string, error) {
	if client.APIKey == "" {
		return "", errors.New("missing API key, cannot talk to Gemini")
	}

	// We use a map to build the JSON body because it's easier than creating a bunch of structs.
	// This matches the exact format Google's API expects.
	requestBody := map[string]any{
		"contents": []map[string]any{
			{
				"role": "user",
				"parts": []map[string]any{
					{"text": userPrompt},
				},
			},
		},
	}

	// Add the system instruction if we provided one
	if systemPrompt != "" {
		requestBody["systemInstruction"] = map[string]any{
			"parts": []map[string]any{
				{"text": systemPrompt},
			},
		}
	}

	// Convert our map into actual JSON bytes
	jsonBytes, err := json.Marshal(requestBody)
	if err != nil {
		return "", err
	}

	// Build the URL for the request, including our secret API key
	url := "https://generativelanguage.googleapis.com/v1beta/models/" + client.Model + ":generateContent?key=" + client.APIKey
	
	// Create the HTTP request
	httpRequest, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(jsonBytes))
	if err != nil {
		return "", err
	}
	// Tell Google we are sending JSON data
	httpRequest.Header.Set("Content-Type", "application/json")

	// Actually send the request over the internet!
	response, err := client.HTTP.Do(httpRequest)
	if err != nil {
		return "", err
	}
	defer response.Body.Close() // Always close the connection when we're done

	// Check if Google returned an error code (like 400 or 500)
	if response.StatusCode != 200 {
		return "", errors.New("gemini API returned an error, status code: " + response.Status)
	}

	// We create a temporary struct just to grab the exact pieces of data we need from Google's big response
	var googleResponse struct {
		Candidates []struct {
			Content struct {
				Parts []struct {
					Text string `json:"text"`
				} `json:"parts"`
			} `json:"content"`
		} `json:"candidates"`
	}

	// Decode the JSON response into our struct
	if err := json.NewDecoder(response.Body).Decode(&googleResponse); err != nil {
		return "", err
	}

	// If we got a valid response with some text, return the very first part of it
	if len(googleResponse.Candidates) > 0 && len(googleResponse.Candidates[0].Content.Parts) > 0 {
		return googleResponse.Candidates[0].Content.Parts[0].Text, nil
	}

	return "", errors.New("gemini didn't return any text in its response")
}

// GenerateEmbedding converts a piece of text into a long list of numbers (a float32 array).
// This lets us compare text mathematically to see how similar they are.
func (client *Client) GenerateEmbedding(ctx context.Context, text string) ([]float32, error) {
	if client.APIKey == "" {
		return nil, errors.New("missing API key, cannot generate embedding")
	}

	// Build the JSON body for the embedding request
	requestBody := map[string]any{
		"content": map[string]any{
			"parts": []map[string]any{
				{"text": text},
			},
		},
	}

	jsonBytes, err := json.Marshal(requestBody)
	if err != nil {
		return nil, err
	}

	// We hardcode the text-embedding-004 model because it's standard for embeddings right now
	url := "https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent?key=" + client.APIKey
	
	httpRequest, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(jsonBytes))
	if err != nil {
		return nil, err
	}
	httpRequest.Header.Set("Content-Type", "application/json")

	// Send the request
	response, err := client.HTTP.Do(httpRequest)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()

	if response.StatusCode != 200 {
		return nil, errors.New("embedding API returned an error, status code: " + response.Status)
	}

	// Create a temporary struct to grab just the numbers out of the response
	var googleResponse struct {
		Embedding struct {
			Values []float32 `json:"values"`
		} `json:"embedding"`
	}

	if err := json.NewDecoder(response.Body).Decode(&googleResponse); err != nil {
		return nil, err
	}

	// If the list of numbers is empty, something went wrong
	if len(googleResponse.Embedding.Values) == 0 {
		return nil, errors.New("google returned an empty embedding")
	}

	// Return the numbers!
	return googleResponse.Embedding.Values, nil
}
