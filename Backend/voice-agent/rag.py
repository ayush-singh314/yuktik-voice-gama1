# rag.py
import os
import asyncio
from typing import List, Optional, Dict, Any
from unittest import result
from dotenv import load_dotenv

# LangChain modular imports for embeddings & chroma
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_cohere import CohereEmbeddings

# plain openai for optional answer generation (keeps things simple across langchain versions)
import openai

load_dotenv(".env.local")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY not set in environment")
openai.api_key = OPENAI_API_KEY

class RAG:
    def __init__(
        self,
        persist_directory: Optional[str] = "./chroma_store",
        collection_name: str = "digitix_docs",
        embedding_model: str = "text-embedding-3-small",
    ):
        """
        RAG helper using LangChain embeddings + Chroma vectorstore.
        Note: This implementation avoids langchain.chains.RetrievalQA to be compatible across versions.
        """
        self.persist_directory = persist_directory
        self.collection_name = collection_name

        self.embeddings = CohereEmbeddings(model="embed-english-v3.0", cohere_api_key=os.getenv("COHERE_API_KEY"))

        # create or open Chroma collection (LangChain Chroma wrapper)
        self.db = Chroma(persist_directory=self.persist_directory, collection_name=self.collection_name, embedding_function=self.embeddings)

    # sync helpers wrapped with asyncio.to_thread so you can call from async code
    def _add_documents_sync(self, docs: List[Dict[str, Any]]):
        """
        docs: list of {"id": "...", "text": "...", "metadata": {...}}
        Uses LangChain Document objects under the hood.
        """
        lc_docs = [Document(page_content=d["text"], metadata=d.get("metadata", {})) for d in docs]
        self.db.add_documents(lc_docs)
        try:
            self.db.persist()
        except Exception:
            pass
        return True

    async def add_documents(self, docs: List[Dict[str, Any]]):
        return await asyncio.to_thread(self._add_documents_sync, docs)

    def _query_sync(self, query: str, k: int = 4, metadata_filter: Optional[Dict[str, Any]] = None):
        """
        Query Chroma via retriever synchronously (wrapped by async wrapper).
        Returns list of langchain.schema.Document objects.
        """
        retriever = self.db.as_retriever(search_kwargs={"k": k})
        docs = retriever.invoke(query)
        if metadata_filter:
            # local metadata filter (if needed)
            def matches(d):
                md = d.metadata or {}
                for key, val in metadata_filter.items():
                    if md.get(key) != val:
                        return False
                return True
            docs = [d for d in docs if matches(d)]
        return docs

    async def query(self, query: str, k: int = 4, metadata_filter: Optional[Dict[str, Any]] = None):
        docs = await asyncio.to_thread(self._query_sync, query, k, metadata_filter)
        # return simple dicts to the caller
        out = []
        for d in docs:
            out.append({"page_content": d.page_content, "metadata": d.metadata})
        return out

    # Optional: generate a textual answer using OpenAI ChatCompletion.
    # Note: you said you want the pipeline LLM to generate answers, so you can ignore this method.
    def _answer_sync(self, question: str, docs: List[Dict[str, Any]], model: str = "gpt-4o-mini", max_tokens: int = 512, temperature: float = 0.0) -> str:
        """
        Build a prompt with the docs as context and call OpenAI ChatCompletion (sync via openai package).
        This method is synchronous — wrapped by asyncio.to_thread in the async wrapper below.
        """
        # build context text (short snippets)
        context_blocks = []
        for i, d in enumerate(docs, start=1):
            snippet = (d.get("page_content", "") or "")[:1200].replace("\n", " ")
            meta = d.get("metadata", {}) or {}
            source = meta.get("source") or meta.get("id") or f"Source {i}"
            context_blocks.append(f"[Source {i}] {source}\n{snippet}")

        context_text = "\n\n".join(context_blocks)
        system_prompt = (
            "You are a helpful assistant for Digitix Clinic. Use ONLY the context below to answer the question. "
            "If the answer is not present in the context, say you don't have enough information and suggest contacting the clinic.\n\n"
            f"CONTEXT:\n{context_text}\n\nQUESTION: {question}\n\nAnswer concisely and cite sources like [Source 1]."
        )

        # call OpenAI ChatCompletion (sync)
        response = openai.ChatCompletion.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": system_prompt},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        text = response["choices"][0]["message"]["content"]
        return text

    async def answer(self, question: str, docs: List[Dict[str, Any]], model: str = "gpt-4o-mini", max_tokens: int = 512, temperature: float = 0.0) -> str:
        """
        Async wrapper for _answer_sync. You must provide `docs` (retrieved documents) so this method does not perform retrieval.
        Note: If you prefer the pipeline LLM to generate the spoken reply, skip using this method and instead pass `docs` into your agent chat context.
        """
        return await asyncio.to_thread(self._answer_sync, question, docs, model, max_tokens, temperature)

    # utility to list low-level collection contents (sync)
    def _list_docs_sync(self):
        try:
            return self.db._collection.get(include=["ids", "documents", "metadatas"])
        except Exception:
            return {}

    async def list_docs(self):
        return await asyncio.to_thread(self._list_docs_sync)
if __name__=="__main__":
    async def main():
        # Use the correct collection name - "appointments" for doctor schedules
        rag=RAG(collection_name="support")
        
        # First, let's check if documents exist in the collection
        print("Checking collection contents...")
        docs_info = await rag.list_docs()
        print(f"Total documents in collection: {len(docs_info.get('ids', []))}")
        if docs_info.get('ids'):
            print(f"Sample IDs: {docs_info['ids'][:3]}")
        
        # Now try the query
        print("\nQuerying for Sameer Kulkarni's slots...")
        result=await rag.query("what is the location of your clininc?", k=2)
        print(f"Query returned {len(result)} results:")
        print(result)
    asyncio.run(main())
