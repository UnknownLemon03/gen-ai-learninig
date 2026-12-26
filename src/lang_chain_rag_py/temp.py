from pathlib import Path
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


def main() -> None:
    # 1. LOAD THE MARKDOWN FILE
    md_path = Path("notes.md")
    if not md_path.exists():
        print(f"File not found: {md_path.resolve()}")
        return

    raw_text = md_path.read_text(encoding="utf-8")
    print(f"[1] Loaded {md_path.name} ({len(raw_text)} characters)")

    # 2. SPLIT TEXT INTO SMALLER CHUNKS
    # chunk_overlap keeps context from being cut off abruptly at boundaries
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=300,
        chunk_overlap=20,
    )
    chunks = splitter.create_documents(
        texts=[raw_text],
        metadatas=[{"source": md_path.name}],
    )
    print(f"[2] Split into {len(chunks)} chunks")

    # 3. EMBED CHUNKS & STORE IN MEMORY
    # InMemoryVectorStore keeps vectors in a Python dict and searches using numpy
    embeddings = OllamaEmbeddings(model="nomic-embed-text-v1",keep_alive=-1)
    vector_store = InMemoryVectorStore(embedding=embeddings)

    print("[3] Generating embeddings with nomic-embed-text-v1:latest...")
    vector_store.add_documents(chunks)
    print("    Vectors stored in memory! Ready for questions.\n")

    # 4. INITIALIZE THE OLLAMA CHAT MODEL
    llm = ChatOllama(
        model="lemon-test-1",
        temperature=0.2,
        keep_alive=-1,
        reasoning=False,  
        num_predict=150,
        num_ctx=2048,
    )

    # 5. CMD QUESTION -> RETRIEVE -> GENERATE LOOP
    while True:
        question = input("Ask a question (or type 'exit'): ").strip()
        if not question:
            continue
        if question.lower() in {"exit", "quit"}:
            break

        # Step A: Embed the question and find top 2 matching chunks in RAM
        results = vector_store.similarity_search_with_score(question, k=2)

        print("\n--- Retrieved Chunks (Internal RAG Search) ---")
        context_parts = []
        for i, (doc, score) in enumerate(results, start=1):
            print(f"[Chunk {i} | Similarity Score: {score:.4f}]")
            print(doc.page_content)
            print("-" * 40)
            context_parts.append(doc.page_content)

        # Step B: Build prompt with the retrieved context
        context = "\n\n".join(context_parts)
        prompt = f"""Use ONLY the following context to answer the question.
If the answer is not in the context, say "I don't know based on the provided document."

Context:
{context}

Question: {question}
Answer:"""

        # Step C: Send prompt to Ollama LLM
        print("\n--- LLM Answer ---")
        response = llm.invoke(prompt)
        print(response.content)
        print("=" * 50 + "\n")


if __name__ == "__main__":
    main()