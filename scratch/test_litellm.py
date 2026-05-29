import asyncio
import litellm
import os
import sys
from app.config.settings import settings

async def test_model(model_name):
    print(f"\n--- Testing model: {model_name} ---")
    try:
        response = await litellm.acompletion(
            model=model_name,
            messages=[{"role": "user", "content": "Write a short 3-sentence greeting."}],
            temperature=settings.TEMPERATURE,
            top_p=settings.TOP_P,
            max_tokens=200
        )
        print("SUCCESS!")
        print("Model returned:", response.choices[0].message.content)
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")

async def test_stream(model_name):
    print(f"\n--- Testing stream: {model_name} ---")
    try:
        response = await litellm.acompletion(
            model=model_name,
            messages=[{"role": "user", "content": "Tell me a joke."}],
            temperature=settings.TEMPERATURE,
            top_p=settings.TOP_P,
            max_tokens=200,
            stream=True
        )
        chunks = []
        async for chunk in response:
            content = chunk.choices[0].delta.content
            if content:
                print(content, end="", flush=True)
                chunks.append(content)
        print("\nSTREAM SUCCESS!")
        print(f"Total chunks: {len(chunks)}, total length: {sum(len(c) for c in chunks)}")
    except Exception as e:
        print(f"\nSTREAM FAILED: {type(e).__name__}: {e}")

async def main():
    os.environ["GEMINI_API_KEY"] = settings.GEMINI_API_KEY
    
    # Try the default model, then custom names
    models = ["gemini", "gemini/gemini-1.5-flash", "gemini/gemini-2.0-flash", "gemini/gemini-3.5-flash"]
    for m in models:
        await test_model(m)
        await test_stream(m)

if __name__ == "__main__":
    asyncio.run(main())
