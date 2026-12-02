from config import supabase
from langchain_community.vectorstores import SupabaseVectorStore
from langchain_google_genai import GoogleGenerativeAIEmbeddings

# 768 dims = vector(768) de script_vectorizado.sql
embeddings = GoogleGenerativeAIEmbeddings(
    model="models/gemini-embedding-001", output_dimensionality=768
)

# table_name y query_name coinciden con la tabla y la función del .sql
vectorstore = SupabaseVectorStore(
    client=supabase,
    embedding=embeddings,
    table_name="documents",
    query_name="match_documents",
)

if __name__ == "__main__":
    for doc in vectorstore.similarity_search("requisitos de inscripción", k=4):
        print(doc.metadata, doc.page_content[:100])
