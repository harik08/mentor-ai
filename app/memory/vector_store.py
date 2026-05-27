import os
import chromadb
from langchain_chroma import Chroma
from langchain_community.embeddings import HuggingFaceEmbeddings
from app.utils.logger import get_logger

logger = get_logger(__name__)

class VectorMemoryManager:
    """
    Manages semantic memory using ChromaDB and LangChain.
    Stores and retrieves raw interactions based on emotional and contextual similarity.
    """
    def __init__(self, persist_directory="app/db/chroma"):
        self.persist_directory = persist_directory
        os.makedirs(self.persist_directory, exist_ok=True)
        
        # Load a lightweight, local, open-source embedding model
        # all-MiniLM-L6-v2 is fast and excellent for semantic similarity mapping
        try:
            # Use the local model path to prevent re-downloading/checking the hub on startup
            model_path = os.path.join(os.getcwd(), "app", "models", "all-MiniLM-L6-v2")
            self.embeddings = HuggingFaceEmbeddings(
                model_name=model_path,
                cache_folder=os.path.join(os.getcwd(), "app", "models")
            )
            
            # Initialize Chroma Persistent Client
            self.client = chromadb.PersistentClient(path=self.persist_directory)
            self.collection_name = "user_conversations"
            
            # Hook up LangChain's Chroma wrapper
            self.vector_store = Chroma(
                client=self.client,
                collection_name=self.collection_name,
                embedding_function=self.embeddings
            )
            logger.info("ChromaDB VectorMemoryManager initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize VectorMemoryManager: {e}")
            self.vector_store = None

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
