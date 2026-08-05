package llm

import (
	"context"

	"github.com/tmc/langchaingo/llms"
	"github.com/tmc/langchaingo/llms/googleai"
)

// Client is a wrapper around LangChainGo's GoogleAI model.
type Client struct {
	Model *googleai.GoogleAI
}

// NewClient creates a new Gemini client using LangChainGo.
func NewClient(ctx context.Context, apiKey string, model string) (*Client, error) {
	if model == "" {
		model = "gemini-2.0-flash"
	}

	llm, err := googleai.New(ctx, googleai.WithAPIKey(apiKey), googleai.WithDefaultModel(model))
	if err != nil {
		return nil, err
	}

	return &Client{
		Model: llm,
	}, nil
}

// Complete asks the Gemini AI a question and gets the text answer back.
func (client *Client) Complete(ctx context.Context, systemPrompt string, userPrompt string) (string, error) {
	parts := []llms.ContentPart{
		llms.TextContent{Text: userPrompt},
	}
	
	msg := llms.MessageContent{
		Role:  llms.ChatMessageTypeHuman,
		Parts: parts,
	}
	
	messages := []llms.MessageContent{}
	if systemPrompt != "" {
		messages = append(messages, llms.MessageContent{
			Role:  llms.ChatMessageTypeSystem,
			Parts: []llms.ContentPart{llms.TextContent{Text: systemPrompt}},
		})
	}
	messages = append(messages, msg)

	resp, err := client.Model.GenerateContent(ctx, messages)
	if err != nil {
		return "", err
	}
	
	if len(resp.Choices) > 0 {
		return resp.Choices[0].Content, nil
	}
	
	return "", nil
}

// GenerateEmbedding is kept for compatibility if needed.
func (client *Client) GenerateEmbedding(ctx context.Context, text string) ([]float32, error) {
	embeddings, err := client.Model.CreateEmbedding(ctx, []string{text})
	if err != nil {
		return nil, err
	}
	if len(embeddings) > 0 {
		return embeddings[0], nil
	}
	return nil, nil
}
