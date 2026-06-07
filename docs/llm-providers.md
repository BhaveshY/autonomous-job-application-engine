# LLM Provider Extension

The default provider is offline and deterministic. Matching and composition work without network calls.

To add a model provider, implement the `LLMProvider` protocol:

```python
class MyProvider:
    name = "my-provider"

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        ...
```

The included `openai-compatible` adapter reads all credentials from environment variables:

- `AJA_LLM_PROVIDER=openai-compatible`
- `AJA_LLM_CHAT_COMPLETIONS_URL`
- `AJA_LLM_MODEL`
- `AJA_LLM_API_KEY`

The deterministic heuristic score is still recorded. Optional model output is stored as an explanatory note and should not be treated as approval to submit.
