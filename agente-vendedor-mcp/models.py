from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

groq = init_chat_model("groq:openai/gpt-oss-120b", temperature=0)

gemini = init_chat_model("google_genai:gemini-3.1-flash-lite", temperature=0)
