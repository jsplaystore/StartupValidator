from groq import Groq
import os
from dotenv import load_dotenv

load_dotenv()

client = Groq(api_key=os.getenv('GROQ_API_KEY'))

print("Testing Groq API...")
print(f"API Key loaded: {os.getenv('GROQ_API_KEY')[:20]}...")

try:
    completion = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "user",
                "content": "Say 'hello world'"
            }
        ],
        temperature=0.7,
        max_tokens=100
    )

    print("\n✅ API is working!")
    print(f"Response: {completion.choices[0].message.content}")

except Exception as e:
    print(f"\n❌ Error: {e}")
    print(f"Error type: {type(e).__name__}")
