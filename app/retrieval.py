# Import the required libraries
# OS is for reading/writing files
import os
# FAISS is for performing similarity seraches on vectorized data
from langchain_community.vectorstores import FAISS
# Import the functions from the helper scrips
from scraper.embed_chunks import load_embedding_model, embed_user_query

# Define the project's root folder
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Define the vector index files directory
index_directory = os.path.join(project_root, "data", "vector_index")

# Create a threshold limit for out of scope questions, that are not related to world of warcraft talents
# Averge in-scope questions score around (104-230), Out of scope questions are anything 260+ 
no_match_threshold = 260

# Create a fallback message whenever the question or query is out of scope. 
FALLBACK_MESSAGE = (
    "I don't have information on that in my World of Warcraft Midnight talent, rotation, and "
    "stat guides. I can help with talent builds, rotations, and stat priorities for the classes "
    "and specs covered here. Try asking about one of those instead."
)

# Create a function that loads the vector FAISS index from the disk
def load_vector_store(embedding_model):
    return FAISS.load_local(index_directory, embedding_model, allow_dangerous_deserialization = True)

# Create a function that searched the index for chunks relavant to the users queried question
def retrieve_relavant_chunks(vector_store, embedding_model, question, k = 3, class_name = None, spec_name = None):
    # Grab the question/query from the user
    search_text = question
    # If the class or spec name is included in the query, add it as context to the search text
    if class_name or spec_name:
        # Add the class or spec name as a prefix to the user query/question
        prefix = " ".join(part for part in [class_name, spec_name] if part)
        # Add the prefix (Class, or Spec name) to the search text
        search_text = f"{prefix} - {question}"

    # Create a vectorized query of the user question, and pass it to the nomic embedding model
    query_vector = embed_user_query(embedding_model, search_text)

    # Create an empty metadata filter
    metadata_filter = {}
    # If the user enters a class name that matches a class name in the database / vectorized data
    if class_name:
        # Match the entered class name, to the known class name in the database
        metadata_filter["class_name"] = class_name
    # If the user enters a spec name that matches a spec name within the database / vectorized data
    if spec_name:
        # Match the entered specialization name, to the known specialization name in the database
        metadata_filter["spec_name"] = spec_name

    # Create a variable to store the similarity search results, based on the comparison of vectorized values
    results = vector_store.similarity_search_with_score_by_vector(
        query_vector, k = k, filter = metadata_filter or None, fetch_k = 50 if metadata_filter else 20
    )

    # Create an empty list of relavant data sources
    relevant = []
    # Loop through the vector comparison scores, and grab the information from the top scores
    for document, score in results:
        # If the document scored below the threshold limit
        if score <= no_match_threshold:
            # Append the most relevant or highest scoring doucments into the relevant list
            relevant.append((document.page_content, document.metadata, float(score)))
    # Return the list of the most relevant documents
    return relevant

# Create a function that gets the context for answering a question, to ensure it remains within bounds of its knowledege specialty
def get_answer_context(vector_store, embedding_model, question, k = 3, class_name = None, spec_name = None):
    # Retrieve the most relevant chunks based on their vector similarity scores
    chunks = retrieve_relavant_chunks(
        vector_store, embedding_model, question, k = k, class_name = class_name, spec_name = spec_name
    )

    # If no relevant chunks were found
    if not chunks:
        return [], FALLBACK_MESSAGE

    # Return the most relevant data chunks
    return chunks, None

# Debug Script for running the script on its own
if __name__ == "__main__":
    print("Loading the Embedding Model and Vector Index...")
    # Load the embedding model to embed the queries for vector comparison
    embedding_model = load_embedding_model()
    # Load the vector store for all of the chunks vectorized values
    vector_store = load_vector_store(embedding_model)

    # List of test questions for the model
    test_questions = [
        "What talent build should I use if I want to tank in raids as a blood death knight?",
        "What is the best PvP comp for Arena Season 2?",
        "What is the weather like outside today?",
    ]

    # Loop through the test questions, and get the models output to test for relevant answer output
    for question in test_questions:
        print(f"\nQuestion: {question}")
        # Get the vectorized chunks for documents related based on the answers context
        chunks, fallback = get_answer_context(vector_store, embedding_model, question)
        # If there was no close relevancy matches
        if fallback:
            print(f"No Good Document Match:\n {fallback}")
        else:
            # If there were close matches, print the relevannt chunks data and metadata
            print(f" {len(chunks)} relevant chunks found:")
            # For every chunk grab the text, metadata, and score values
            for text, metadata, score in chunks:
                # Get the heading information for what type of content this is related to
                label = metadata.get("heading", metadata.get("content_type"))
                print(f" Relevancy Score = {score:.1f} {metadata['class_name']} {metadata['spec_name']}"
                      f"[{metadata["chunk_type"]}] {label!r}")