from typing import Optional
import os
import chromadb
from langchain_chroma import Chroma
from app.config.paths import PROJECT_ROOT
from app.utils.logger import get_logger

logger = get_logger(__name__)

class VectorMemoryManager:
    """
    Manages semantic memory using ChromaDB and LangChain.
    Stores and retrieves raw interactions based on emotional and contextual similarity.
    """
    RELEVANCE_DISTANCE_MAX = 0.65   # chroma cosine distance; lower is more similar

    def __init__(self, persist_directory: Optional[str] = None):
        self.persist_directory = persist_directory or str(PROJECT_ROOT / "app" / "db" / "chroma")
        self._embeddings = None
        self._client = None
        self._vector_store = None
        self._initialized = False

    def _ensure_initialized(self):
        if self._initialized:
            return
        os.makedirs(self.persist_directory, exist_ok=True)
        try:
            try:
                from langchain_huggingface import HuggingFaceEmbeddings
            except ImportError:
                from langchain_community.embeddings import HuggingFaceEmbeddings

            model_path = os.path.join(str(PROJECT_ROOT), "app", "models", "all-MiniLM-L6-v2")
            self._embeddings = HuggingFaceEmbeddings(
                model_name=model_path,
                cache_folder=os.path.join(str(PROJECT_ROOT), "app", "models")
            )
            self._client = chromadb.PersistentClient(path=self.persist_directory)
            self.collection_name = "user_conversations"
            self._vector_store = Chroma(
                client=self._client,
                collection_name=self.collection_name,
                embedding_function=self._embeddings
            )
            logger.info("ChromaDB VectorMemoryManager initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize VectorMemoryManager: {e}")
            self._vector_store = None
        finally:
            self._initialized = True

    @property
    def vector_store(self):
        self._ensure_initialized()
        return self._vector_store

    @property
    def embeddings(self):
        self._ensure_initialized()
        return self._embeddings


    def add_interaction(self, user_id: int, user_msg: str, ai_msg: str, session_hash: str = None):
        """Embeds and stores the conversation turn."""
        if not self.vector_store:
            return
            
        text = f"User said: {user_msg}\nFriend replied: {ai_msg}"
        metadata = {"user_id": user_id, "type": "conversation_turn"}
        if session_hash:
            metadata["session_hash"] = session_hash
        
        try:
            self.vector_store.add_texts(texts=[text], metadatas=[metadata])
        except Exception as e:
            logger.error(f"Error adding interaction to Chroma: {e}")

    def delete_session_interactions(self, session_hash: str):
        """Deletes all vector embeddings associated with a specific session hash from ChromaDB."""
        if not self.vector_store:
            return
        try:
            self.vector_store.delete(where={"session_hash": session_hash})
            logger.info(f"Successfully deleted Chroma vector memories for session: {session_hash}")
        except Exception as e:
            logger.error(f"Error deleting interactions from Chroma for session {session_hash}: {e}")


    def retrieve_relevant_context(self, user_id: int, current_query: str, k: int = 5) -> str:
        """Retrieves past interactions that are semantically similar to the current query."""
        if not self.vector_store:
            return ""
            
        query_text = (current_query or "").strip()
        if not query_text:
            return ""
        if len(query_text) > 400:
            query_text = query_text[:400]
            
        try:
            # Filter specifically for this user's memory vector space and check relevance distance
            results_with_scores = self.vector_store.similarity_search_with_score(
                query=query_text, 
                k=k, 
                filter={"user_id": user_id}
            )
            
            if not results_with_scores:
                return ""

            total = len(results_with_scores)
            kept_docs = [doc for doc, score in results_with_scores if score <= self.RELEVANCE_DISTANCE_MAX]
            kept = len(kept_docs)
            logger.info(f"semantic memory: {kept}/{total} chunks kept for user {user_id}")

            if not kept_docs:
                return ""
                
            context = "PAST RELEVANT INTERACTIONS (Semantic Memory):\n"
            for doc in kept_docs:
                context += f"- {doc.page_content}\n"
                
            return context
        except Exception as e:
            logger.error(f"Error retrieving from Chroma: {e}")
            return ""
