# Import the required libraries
# Import OS for file read/writes
import os
# Import the LlamaCpp embeddings from the langchain community library
from langchain_community.embeddings import LlamaCppEmbeddings

# Import the detect GPU vendor, and recommended thread count from the app library
from app.hardware import detect_gpu_vendor, recommend_thread_count

# Define the relative file path for the embedding model
embedding_model_path = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "nomic-embed-text-v1.5.Q8_0.gguf"
)

# Create a function to load the embedding model
def load_embedding_model(n_gpu_layers = None, n_threads = None):
    if n_threads is None:
        # Check the thread count on the users computer
        n_threads = recommend_thread_count()

    if n_gpu_layers is None:
        # If a Graphics Card is detected (AMD or NVIDIA GPU) then offload the model processing to the GPU
        n_gpu_layers = -1 if detect_gpu_vendor() else 0

    # Try to return the Model embedding parameters if a GPU is detected
    try:
        return LlamaCppEmbeddings(
            model_path = embedding_model_path,
            n_gpu_layers = n_gpu_layers,
            n_threads = n_threads,
            n_ctx = 2048,
            verbose = False,
        ) # type: ignore
    except Exception:
        # If a GPU was not detected
        if n_gpu_layers == 0:
            # Raise an exception 
            raise
        
        # Return the model parameters
        return LlamaCppEmbeddings(
            model_path = embedding_model_path,
            n_gpu_layers = n_gpu_layers,
            n_threads = n_threads,
            n_ctx = 2048,
            verbose = False,
        ) # type: ignore

# Create a function that embeds and vectorizes all of the chunks within the chunk dictionary
# Returns a list of chunk, and vector pairs so the vector is attached to the original message
def embed_chunks(embedding_model, chunks):
    # Add the expected search document prefix, as this is the style that is expected by the nomic embedding model
    prefixed_text = [f"search_document: {chunk['text']}" for chunk in chunks]
    # Create a vector list for each vectorized chunk of text
    vectors = embedding_model.embed_documents(prefixed_text)
    # Return the list of chunks, along with their associated vectors
    return list(zip(chunks, vectors))

# Create a function that embeds the users input question for index comparison
def embed_user_query(embedding_model, question_text):
    return embedding_model.embed_query(f"search_query: {question_text}")

# Create a debug function to sample the embedded and vectorized chunks
if __name__ == "__main__":
    # Import the build_all_chunks function from the build_chunks helper script
    from scraper.build_chunks import build_all_chunks

    # Print out that the embedding model is being loaded
    print("Loading the Embedding Model...")
    # Load the embedding model
    embedding_model = load_embedding_model()

    # Print out that the chunks are being built
    print("Building Chunks from the Database...")
    # Build all of the data/text chunks
    chunks = build_all_chunks()

    # Embed a small sample of 3 chunks, to ensure that everything is working before running this for every chunk in the database
    sample = chunks[:3]
    # Print out that the chunks are currently in the process of being embedded
    print(f"\nEmbedding a Sample of {len(sample)} chunks...")
    # Grab the results of the embedding process on the handful of chunks
    results = embed_chunks(embedding_model, sample)

    # Loop through each chunk and associated vector to grab a sample of the metadata, text values, and numerical values
    for chunk, vector in results:
        print(f"\nChunk Type = {chunk['chunk_metadata']['chunk_type']}"
              f"Class = {chunk['chunk_metadata']['class_name']} Specialization = {chunk['chunk_metadata']['spec_name']}")
        print(f" Text Preview: {chunk['text'][:80]!r}")
        print(f" Vector Length: {len(vector)}")
        print(f" First 5 Vector Values: {vector[:5]}")
