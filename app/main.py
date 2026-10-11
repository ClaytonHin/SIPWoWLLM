# Import the required libraries
# Queue is for adding chat queues
import queue
# Threading is for running the GUI and LLM on different threads 
import threading
# CustomTkinter is the GUI library
import customtkinter as ctk

# Import functions from the helper scripts
from scraper.embed_chunks import load_embedding_model
from app.retrieval import load_vector_store
from app.chat import load_chat_model, build_chat_chain
from app.gui import App

# Start the queue for model loading
model_ready_queue = queue.Queue()

# Create a function to load all of the required models for the application to function
def load_models():
    # Load the embedding model to embed the query text
    embedding_model = load_embedding_model()
    # Load the vector store for vectorized comparisons between queries, and scraped data
    vector_store = load_vector_store(embedding_model)
    # Load the chat model so the LLM can respond to prompts
    chat_model = load_chat_model()
    # Load the chat chain to see the chat history between the user and the LLM
    chat_chain = build_chat_chain(chat_model)
    # Put the models in a queue to start one, one after another instead of all at once
    model_ready_queue.put((embedding_model, vector_store, chat_chain))

# Create a function to check the models to ensure they are all running before running the main QA loop.
def poll_for_models(app):
    try:
        # Put the models in the queue immediately
        embedding_model, vector_store, chat_chain = model_ready_queue.get_nowait()
        # Assign the models to the application
        app.set_models(embedding_model, vector_store, chat_chain)
        return
    # If all of the models are running, and are no longer in queue the application should be good to go
    except queue.Empty:
        pass

    # After 200ms of the app/GUI being open, the models are put into the load queue
    app.root.after(200, poll_for_models, app)

# Create the main function
def main():
    # Force the dark appearance mode before the window is created, otherwise the window can briefly flash the system's light theme on startup
    ctk.set_appearance_mode("dark")
    # Create the root GUI window
    root = ctk.CTk()
    app = App(root)

    # Spin up two different threads for the GUI and the models running in the background
    threading.Thread(target = load_models, daemon = True).start()
    # Put the models in the load queue
    root.after(200, poll_for_models, app)

    # Start the main GUI loop
    root.mainloop()

if __name__ == "__main__":
    main()