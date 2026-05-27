import os
import asyncio
import litellm
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

async def test_openrouter():
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        print("ERROR: OPENROUTER_API_KEY not found in .env")
        return

    print(f"Testing OpenRouter with key: {api_key[:10]}...")
    
    # Try models that are typically available
    models = [
        "openrouter/deepseek/deepseek-v4-flash:free",
        "openrouter/google/gemini-2.0-flash-lite-preview-02-05:free",
        "openrouter/google/gemini-2.0-pro-exp-02-05:free",
        "openrouter/meta-llama/llama-3.3-70b-instruct:free",
        "openrouter/microsoft/phi-3-medium-128k-instruct:free"
    ]

    for model in models:
        print(f"\n--- Testing Model: {model} ---")
        try:
            response = await litellm.acompletion(
                model=model,
                messages=[{"role": "user", "content": "Tell me a 1-sentence joke."}],
                api_key=api_key,
                timeout=20
            )
            print(f"SUCCESS! {model} says: {response.choices[0].message.content}")
            return # Stop after first success
        except Exception as e:
            print(f"FAILED {model}: {str(e)[:100]}...")

if __name__ == "__main__":
    asyncio.run(test_openrouter())
