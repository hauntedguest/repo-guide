from dotenv import load_dotenv
from google import genai

load_dotenv()              # reads your .env file
client = genai.Client()    # picks up GEMINI_API_KEY automatically
resp = client.models.generate_content(
    model="gemini-3.8-flash",
    contents="Say hi to Pranav in 5 words",
)
print(resp.text)