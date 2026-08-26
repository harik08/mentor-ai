import os
import chromadb
from langchain_chroma import Chroma
from app.utils.logger import get_logger

logger = get_logger(__name__)

class VectorMemoryManager:
    """
    Manages semantic memory using ChromaDB and LangChain.
    Stores and retrieves raw interactions based on emotional and contextual similarity.
    """
    def __init__(self, persist_directory="app/db/chroma"):
        self.persist_directory = persist_directory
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

            model_path = os.path.join(os.getcwd(), "app", "models", "all-MiniLM-L6-v2")
            self._embeddings = HuggingFaceEmbeddings(
                model_name=model_path,
                cache_folder=os.path.join(os.getcwd(), "app", "models")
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


    def retrieve_relevant_context(self, user_id: int, current_query: str, k: int = 3) -> str:
        """Retrieves past interactions that are semantically similar to the current query."""
        if not self.vector_store:
            return ""
            
        try:
            # We filter specifically for this user's memory vector space
            results = self.vector_store.similarity_search(
                query=current_query, 
                k=k, 
                filter={"user_id": user_id}
            )
            
            if not results:
                return ""
                
            context = "PAST RELEVANT INTERACTIONS (Semantic Memory):\n"
            for doc in results:
                context += f"- {doc.page_content}\n"
                
            return context
        except Exception as e:
            logger.error(f"Error retrieving from Chroma: {e}")
            return ""
