# Import the required libraries
# Import OS for file reading/writing
import os
# Import time to capture the total time spent during the text embedding process 
import time
# Import the Facebook AI Similarity Search algorithm to create vector indexes from the embedded chunks
from langchain_community.vectorstores import FAISS
# Import functions from the build_chunks, and embed_chunks helper files
from scraper.build_chunks import build_all_chunks
from scraper.embed_chunks import load_embedding_model, embed_chunks

# Define the project's root file path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Define the vector index's directed file path
index_directory = os.path.join(project_root, "data", "vector_index")

# Create a function to build and save the created vector index
def build_vector_index():
    # Let the user know that the chunks are currently being built
    print("Building Chunks from the Database...")
    # Build all of the chunks for the data located in the database
    chunks = build_all_chunks()
    # Let the user know when all of the chunks have been built
    print(f"Total Chunks Built: {len(chunks)}")

    # Let the user know the embedding model is being loaded
    print("\nLoading the Embedding Model...")
    # Load/start the embedding model
    embedding_model = load_embedding_model()

    # Let the user know that the chunks are being embedded
    print(f"Embedding {len(chunks)} Chunks...")
    print("\nThis may take awhile...")

    # Grab the time the embedding process started, to measure runtime
    start_time = time.time()

    # Store the original embedded chunks, along with their vectorized representation
    chunk_vector_pairs = embed_chunks(embedding_model, chunks)

    # Get the total amount of elapsed time since the embedding process started
    elapsed_runtime = time.time() - start_time
    # Let the user know the total amount of runtime in order to finish the embedding process
    print(f" Done Embedding in {elapsed_runtime:.1f} seconds")

    # Grab the finished chunk + vector data for each created chunk
    text_embeddings = [(chunk["text"], vector) for chunk, vector in chunk_vector_pairs]
    # Grab the metadata associated with each chunk + vector pair
    metadata = [chunk["chunk_metadata"] for chunk, _vector in chunk_vector_pairs]

    # Let the user know the FAISS index is being created for each of the chunk + vector pairs
    print("\nBuilding the FAISS Index from the Embedded Chunks...")
    # Create the FAISS vector store 
    vector_store = FAISS.from_embeddings(text_embeddings, embedding_model, metadatas = metadata)

    # Let the user know the vectors are being stored in the FAISS vector index
    print(f"\nSaving the Index Values to: {index_directory}...")
    # If the Vector Index directory does not exist already, then make it
    os.makedirs(index_directory, exist_ok=True)
    # Store the vector indexs to the vector index file
    vector_store.save_local(index_directory)
    # Let the user know the Vector Index has been saved/updated
    print("\nIndex Saved...")

# If the file is called directly, then run build_index_vector to build the vector index
if __name__ == "__main__":
    build_vector_index()