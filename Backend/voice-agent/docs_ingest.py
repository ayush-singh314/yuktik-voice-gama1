#!/usr/bin/env python3
"""
ingest_docs.py

Usage:
    python ingest_docs.py --source ./docs_folder --collection digitix_support_docs --persist ./chroma_store

This script loads .md, .txt, .pdf files, splits them into chunks, and ingests them into a LangChain+Chroma collection
using the RAG helper (RagLangChain or RAG from your rag module).

Requirements:
    pip install langchain chromadb openai python-dotenv tiktoken pypdf
"""

import os
import re
import argparse
import asyncio
from pathlib import Path
from typing import List, Dict
from dotenv import load_dotenv

# LangChain loaders & text splitter
from langchain_community.document_loaders import TextLoader, UnstructuredPDFLoader, PyPDFLoader, DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Import your RAG helper (adjust path if needed)
# from rag_langchain import RagLangChain    # if using rag_langchain.py
from rag import RAG  # or from rag_langchain import RagLangChain as RAG   <-- adapt to your project

load_dotenv(".env.local")

# --- helpers ---------------------------------------------------
def find_files(source_dir: str, extensions: List[str] = [".md", ".txt", ".pdf"]) -> List[Path]:
    p = Path(source_dir)
    files = []
    for ext in extensions:
        files.extend(list(p.rglob(f"*{ext}")))
    return sorted(files)

def detect_doctor_from_filename(filename: str) -> str | None:
    """
    Heuristic: look for patterns like dr_<name>, dr-<name>, DrName, Dr_Name
    Returns a normalized doctor name or None.
    """
    name = filename.lower()
    m = re.search(r"dr[._-]?([a-z0-9]+)", name)
    if m:
        raw = m.group(1)
        # capitalize simple form
        return raw.capitalize()
    return None

def loader_for_path(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".txt" or suffix == ".md":
        return TextLoader(str(path), encoding="utf-8")
    elif suffix == ".pdf":
        # Try PyPDFLoader first, fallback to UnstructuredPDFLoader if needed
        try:
            return PyPDFLoader(str(path))
        except Exception:
            return UnstructuredPDFLoader(str(path))
    else:
        # fallback generic loader
        return TextLoader(str(path), encoding="utf-8")

# --- ingestion logic ------------------------------------------
async def ingest_folder(
    source_dir: str,
    rag_instance,            # instance of RAG or RagLangChain with add_documents method
    collection_name: str,
    persist_directory: str,
    chunk_size: int = 800,
    chunk_overlap: int = 100,
    batch_size: int = 8,
):
    files = find_files(source_dir)
    print(f"Found {len(files)} files to ingest in {source_dir}")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", " ", ""],
    )

    total_chunks = 0
    docs_batch: List[Dict] = []

    for file_path in files:
        print(f"Processing {file_path}")
        loader = loader_for_path(file_path)
        try:
            docs = loader.load()
        except Exception as e:
            print(f"  [skip] loader failed for {file_path}: {e}")
            continue

        # docs is a list of LangChain Document objects; combine text
        for doc in docs:
            page_text = (doc.page_content or "").strip()
            if not page_text:
                continue
            # optionally detect doctor from filename
            doctor = detect_doctor_from_filename(file_path.name)
            # split into chunks
            chunks = splitter.split_text(page_text)
            for i, chunk in enumerate(chunks):
                if not chunk.strip():
                    continue
                metadata = {
                    "source": file_path.name,
                    "path": str(file_path),
                    "chunk_index": i,
                }
                if doctor:
                    metadata["doctor"] = doctor
                # id can be constructed from filename + idx
                doc_id = f"{file_path.stem}--{i}"
                docs_batch.append({"id": doc_id, "text": chunk, "metadata": metadata})
                total_chunks += 1

                # if batch full -> flush
                if len(docs_batch) >= batch_size:
                    await rag_instance.add_documents(docs_batch)
                    print(f"  ingested batch of {len(docs_batch)} chunks (total so far: {total_chunks})")
                    docs_batch = []

    # final flush
    if docs_batch:
        await rag_instance.add_documents(docs_batch)
        print(f"  ingested final batch of {len(docs_batch)} chunks (total: {total_chunks})")

    print(f"Ingestion complete. Total chunks ingested: {total_chunks}")

# --- CLI & main -----------------------------------------------
def build_rag_instance(collection_name: str, persist_dir: str):
    # If your project uses RagLangChain with different class name, adapt this function.
    # Example for rag_langchain.py: return RagLangChain(persist_directory=persist_dir, collection_name=collection_name)
    # For rag.py RAG class:
    return RAG(persist_directory=persist_dir, collection_name=collection_name)

async def main_async(args):
    rag_instance = build_rag_instance(args.collection, args.persist)
    # create the collection by adding zero docs (Chroma will create on init), or ensure available
    # call ingest
    await ingest_folder(
        source_dir=args.source,
        rag_instance=rag_instance,
        collection_name=args.collection,
        persist_directory=args.persist,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        batch_size=args.batch_size,
    )

def main():
    parser = argparse.ArgumentParser(description="Ingest docs into Chroma for RAG")
    parser.add_argument("--source", required=True, help="Path to folder containing docs (.md, .txt, .pdf)")
    parser.add_argument("--collection", required=True, help="Chroma collection name (e.g., digitix_support_docs)")
    parser.add_argument("--persist", default="./chroma_store", help="Chroma persist directory")
    parser.add_argument("--chunk_size", type=int, default=800, help="Chunk size in characters")
    parser.add_argument("--chunk_overlap", type=int, default=100, help="Chunk overlap in characters")
    parser.add_argument("--batch_size", type=int, default=8, help="Number of chunks per batch upsert")
    args = parser.parse_args()

    # Ensure env
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY not set in environment. Set it in environment or .env.local")
        return

    # Run async main
    asyncio.run(main_async(args))

if __name__ == "__main__":
    main()
