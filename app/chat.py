# Import the required libraries
# OS is for reading and writing files
import os
# RE is for creating regular expressions in python
import re

from typing import Any

# Import the LLamaCPP libary from langchain
from langchain_community.chat_models import ChatLlamaCpp
# Import the Prompt Template to add a template for the LLM's response generation
from langchain_core.prompts import ChatPromptTemplate
# Import the parser to parse the string output text from the user
from langchain_core.output_parsers import StrOutputParser

# Import helper functions from the retrieval and hardware scrips
from app.retrieval import get_answer_context
from app.hardware import detect_gpu_vendor, recommend_thread_count

# Define the project's root folder
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Define the file path to the LLM
chat_model_path = os.path.join(project_root, "models", "qwen2.5-3b-instruct-q8_0.gguf")

# Give the model a generalized prompt giving it detailed information on its role and purpose
SYSTEM_PROMPT = (
    "You are a World of Warcraft assistant that explains and compares talent builds, rotations, "
    "and stat priorities for World of Warcraft: Midnight, using only the context provided below. "
    "Never invent or output a talent import code yourself. The import code for any build you "
    "mention does exist and will be shown to the player directly underneath your answer - if "
    "asked for a code, tell the player to check the import code shown below your answer, rather "
    "than saying no code exists or is available. "
    "Each build's actual name is only the hero talent and content type stated at the very start "
    "of its context entry (for example, 'Deathbringer Raid Build'). Other proper nouns that show "
    "up later in the description - raid names, dungeon names, tier names, item names - are not "
    "build names, and must never be presented as if they were a build option. "
    "Only answer using the context given - if it does not fully cover the question, say so "
    "honestly instead of guessing. "
    "Any specific number you state - a cooldown, a duration, a percentage, a stack count - must "
    "be copied exactly as written in the context. Never calculate, round, or state a different "
    "number than what the context literally says, even if it seems like it should be the same as "
    "another number nearby. "
    "Keep answers focused and practical for a player who wants to know how to actually play "
    "their character."
)

# Create a prompt template for the model, so the user queried information is associated with context chunks
chat_prompt_template = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "Context:\n{context}\n\nQuestion: {question}"),
])

# Create a list of hot keywords that the model can use to direct numerical questions, as these answers are very commonly hallucinated
question_keywords = [
    "import code", "export code", "talent code", "the code", "paste this",
    "copy this", "what code", "give me the code",
    "talent string", "the string", "link me", "send me", "paste into",
    "into the game", "import this build", "get this build",
]

# Create a list of template responses for when the model spits out these hallucinated numerical values
questions_answers = (
    "The import code is shown in the Sources section below, under whichever build answers your "
    "question - copy it directly from there rather than from anything typed above."
)

# Create a helper function to check if a queried question is asking about an import code
def is_asking_for_code(question):
    # Convert the question to lowercase
    lowered = question.lower()
    return any(keyword in lowered for keyword in question_keywords)

# Since the model commonly hallucinates numerical values, create a keyword list for numerical based prompts/queries
numeric_keywords = [
    "how long", "how many seconds", "how much time", "what is the cooldown",
    "cooldown of", "cooldown on", "duration of", "how often", "what percentage",
    "what percent", "proc chance", "how many stacks", "cast time of",
]

# Create a helper function to check if a queried question is asked about numerical values
def is_asking_for_numeric_value(question):
    # Standardize the question to lowercase format
    lowered = question.lower()
    return any(keyword in lowered for keyword in numeric_keywords)

# Create a list of commonly captialized words that show up at the start of a question
# This is to ensure sentences do not automatically get categorized as ability names. As all ability names are capitalized
question_stop_words = {
    "how", "what", "when", "where", "why", "which", "who", "is", "are", "do", "does",
    "can", "should", "would", "the", "a", "an", "i", "long", "much", "many", "after",
}

# Create a function the pulls the ability or mechanic name out of a question based on its capitalization
def extract_question_keywords(question):
    # Grab all of the words from the users prompt
    words = re.findall(r"[A-Za-z']+", question)
    # Create an empty list of total keywords
    keywords = []
    # Create a empty list of current keywords
    current = []
    # Loop throughout every word in the user prompt
    for word in words:
        # If the word is captialized, and is not in the question stop words keylist
        if word[0].isupper() and word.lower() not in question_stop_words:
            # Append that word to the current key list
            current.append(word)
        else:
            # If the keyword is already in the current keyword list
            if current:
                # Append the current keywords to the total keywords list
                keywords.append(" ".join(current))
                # Empty the current list
                current = []
    if current:
        # Append the current words the the total keywords list
        keywords.append(" ".join(current))
    return [k for k in keywords if len(k) > 2]

# Create a function that pull out raw numerical text whenever a numerical question is asked
# This it to help minimize the models ability to hallucinate numerical values
def extract_numerical_sentences(chunks, question = "", class_name = None, spec_name = None):
    # Grab the raw question keywords from the keywords list
    question_keywords_raw = [k.lower() for k in extract_question_keywords(question)]

    groups = []
    # Loop through the chunks and grab the text, metadata, and vector score
    for text, metadata, _score in chunks:
        # Check against the chunks own class name and metadata based on the context from within the user prompt
        known_context = {
            # Grab the class, and spec name and metadata. And standardize the text to be lowercase
            c.lower() for c in (metadata.get("class_name"), metadata.get("spec_name"), class_name, spec_name) if c
        }

        # Check to see if any question keywords line up with the known context from the question
        question_keywords = [
            # Loop through all of the raw keywords, and attempt to associate them with context
            k for k in question_keywords_raw if k not in known_context and not any(k in c or c in k for c in known_context)
        ]

        # Split context into sentences based on sentence punctuation like periods and semicolons
        sentences = re.split(r"(?<=[.!?])\s+|\n+(?=[A-Z0-9])", text)
        # Search for any matching sentence and context
        matching = [s.strip() for s in sentences if re.search(r"\d", s) and s.strip()]

        # Check to see if the prompt matches any ability or question keywords
        if question_keywords:
            # If any text matches then add it to the matching list
            matching = [s for s in matching if any(k in s.lower() for k in question_keywords)]

        # If there are no similarities or keyword matches
        if not matching:
            continue

        # If the type of chunk if refering to build data specifically
        if metadata["chunk_type"] == "build":
            # Apply a label to the chunk based on the external metadata
            label = f"{metadata["hero_talents"]} {metadata["content_type"]}"
        else:
            label = metadata.get("heading", metadata.get("content_type"))

        # Append the metadata and label to the chunk grouping
        groups.append({
            "class_name": metadata["class_name"],
            "spec_name": metadata["spec_name"],
            "label": label,
            "sentences": matching,
        })

    # Return the grouping of related keywords
    return groups

# Create a function that return exact sentences whenever a numeric question is asked. So the model can not hallucinate it
def format_numeric_answer(chunks, question = "", class_name = None, spec_name = None):
    # Create groups for the numeric sentence based on the user prompt
    groups = extract_numerical_sentences(chunks, question = question, class_name = class_name, spec_name = spec_name)

    # If no relevant groups of information were found
    if not groups:
        return (
            "I found relevant information, but couldn't isolate a specific number from it - "
            "check the sources below for details."
        )

    # Create the lines that will be used whenever numeric text values are directly pulled from the source documents
    lines = [
        "Here is the exact text from the source material (shown directly, not paraphrased, so "
        "the numbers are guaranteed accurate):"
    ]

    # Loop through every group of relevant words
    for group in groups:
        # Append the class name, spec name, and label with the associated template line from above
        lines.append(f"\n{group["class_name"]} {group["spec_name"]} - {group["label"]}:")
        # Loop through every sentence in the group
        for sentence in group["sentences"]:
            # Append the relevant sentence to the group
            lines.append(f" - {sentence}")

    return "\n".join(lines)

# Create a template disclaimer whenever a numeric value appears in the response window
# As this response may be slightly or very incorrect to its referenced original value
numeric_answer_disclaimer = (
    "This answer was written by a small local AI model and may occasionally misstate a numeric "
    "details, especially (cooldowns, durations, percentages). Please verify any "
    "number against the sources shown below before relying on it."
)

# Create a function that loads the LLM
def load_chat_model(n_gpu_layers = None, n_threads = None):
    # Check to see how many threads the user has available
    if n_threads is None:
        n_threads = recommend_thread_count()

    # Check to see if the user has a GPU installed
    if n_gpu_layers is None:
        # Dedicate all gpu layers the the chat model, unless no GPU is installed
        n_gpu_layers = -1 if detect_gpu_vendor() else 0

    # Create a dictonary of all of the model settings
    keyword_arguments: dict[str, Any] = dict(
        # Set the model file path
        model_path = chat_model_path,
        # Set the context size for the model
        n_ctx = 4096,
        # Set the number of allocated threads for the model to run on
        n_threads = n_threads,
        temperature = 0.3,
        # Set the max token count (Max amount of characters roughly the model can recieve/output)
        max_tokens = 1024,
        verbose = False,
    )

    # Try to start the model using the GPU as the engine
    try:
        return ChatLlamaCpp(n_gpu_layers = n_gpu_layers, **keyword_arguments)
    except Exception:
        # If the user does not have a GPU installed in their PC
        if n_gpu_layers == 0:
            raise
        return ChatLlamaCpp(n_gpu_layers = 0, **keyword_arguments)

# Create a function that takes the chat prompt and returns it as a plain string
def build_chat_chain(chat_model):
    return chat_prompt_template | chat_model | StrOutputParser()

# Create a function that turns a list of chunks metadata and associated score into large context blocks
def format_context(chunks):
    # Create an empty list for lines of text
    lines = []
    # Loop through the text within every chunk
    for i, (text, _metadata, _score) in enumerate(chunks):
        # Append the text to the lines list
        lines.append(f"[{i + 1}] {text}")
    return "\n\n".join(lines)

# Create a function that grabs the sources for a chunks information/data
def format_sources(chunks):
    # Create an empty list of lines
    lines = []
    seen = set()

    # Loop through the chunks for the text, metadata, and relevancy score
    for _text, metadata, _score in chunks:
        # If the information uses two of the same sources, then remove the duplicate link
        duplicate_key = (metadata["source_table"], metadata["row_id"])
        # If the source URL has been seen/referenced
        if duplicate_key in seen:
            continue
        # Add the duplicate key to the seen set
        seen.add(duplicate_key)

        # Check to see if a chunk type is a build chunk
        if metadata["chunk_type"] == "build":
            # Give the build chunk a label based off the hero talents, and content type
            label = f"{metadata["hero_talents"]} {metadata["content_type"]}"
        else:
            # Update the label based on the heading (title) and the content type
            label = metadata.get("heading", metadata.get("content_type"))

        # Update the metadata line list with the class name, spec name, label, and metadata
        line = f"- {metadata["class_name"]} {metadata["spec_name"]} - {label} ({metadata["source_url"]})"
        if metadata["chunk_type"] == "build" and metadata.get("import_code"):
            line += f"\n Import Code: {metadata["import_code"]}"
        # Append the new import code to the chunk in the line list
        lines.append(line)

    return "\n".join(lines)

# Create a function that takes the users prompt and resolves its output by comparing its vectoized values to scraped data vectors
def resolve_answer(vector_store, embedding_model, question, k, class_name, spec_name):
    # Fill the chunks and the fallback message with the answer context parameters
    chunks, fallback_message = get_answer_context(vector_store, embedding_model, question, k = k, class_name = class_name, spec_name = spec_name)

    # Create a template structure for how retrieved information should be structured
    retrieval_log = [
        {"class_name": m["class_name"], "spec_name": m["spec_name"],
         "chunk_type": m["chunk_type"], "label": m.get("heading", m.get("content_type")),
         "score": score}
        for _text, m, score in chunks
    ]

    # If no data has been found to be a good match, then retreat to the fallback message
    if fallback_message:
        return {"done": True, "answer": fallback_message, "sources": "", "retrieval_log": retrieval_log, "disclaimer": None}

    # Format the chunks based on their associated source
    sources = format_sources(chunks)

    # Check to see if a player is asking for a talent import code
    if is_asking_for_code(question):
        return {"done": True, "answer": questions_answers, "sources": sources, "retrieval_log": retrieval_log, "disclaimer": None}

    # Check to see if the player is asking for a numeric fact
    if is_asking_for_numeric_value(question):
        # Re-run the context score retrieval on wider chunks to ensure solid context before returning a response
        wider_chunks, wider_fallback = get_answer_context(
            vector_store, embedding_model, question, k=max(k, 5), class_name=class_name, spec_name=spec_name
        )

        # If the model needs to fallback since there is no relative vector scores related to the question
        if wider_fallback:
            return {"done": True, "answer": wider_fallback, "sources": "", "retrieval_log": retrieval_log, "disclaimer": None}

        # Return the dictionary of the numeric question data
        return {
            # The model is done processing the question
            "done": True,
            # The answer is formatted based on the wider chunk context
            "answer": format_numeric_answer(wider_chunks, question=question, class_name=class_name, spec_name=spec_name),
            # The sources merged since the chunks are larger, and contain more information
            "sources": format_sources(wider_chunks),
            "retrieval_log": retrieval_log,
            "disclaimer": None,
        }

    # Return the dictionary of the question data and its sources
    return {"done": False, "context": format_context(chunks), "sources": sources, "retrieval_log": retrieval_log}

# Create the function that will pass the user's prompt question to the LLM for a response
def ask_question(vector_store, embedding_model, chat_chain, question, k = 3, class_name = None, spec_name = None):
    # Create a variable to hold if the model has resolved the user's question 
    resolved = resolve_answer(vector_store, embedding_model, question, k, class_name, spec_name)

    # If the question has been resolved by the model
    if resolved["done"]:
        return {key: value for key, value in resolved.items() if key != "done"}

    # Create a variable to hold the LLM's answer/response
    answer = chat_chain.invoke({"context": resolved["context"], "question": question})

    # Return the LLM's answer, along with its sources, and general disclaimer
    return {
        "answer": answer, "sources": resolved["sources"],
        "retrieval_log": resolved["retrieval_log"], "disclaimer": numeric_answer_disclaimer,
    }

# Create a function that will stream in the question's responses as the model generates the output tokens
def ask_question_stream(vector_store, embedding_model, chat_chain, question, k = 3, class_name = None, spec_name = None):
    # Create a variable to hold if the model has resolved the user's question 
    resolved = resolve_answer(vector_store, embedding_model, question, k, class_name, spec_name)

     # If the question has been resolved by the model
    if resolved["done"]:
        # Save the models response in an answer text variable
        answer_text = resolved["answer"]

        # Create a function to check if the model has already finished generating a response
        def already_finished():
            yield answer_text

        # Return if the model has finished its response
        return {
            "answer_stream": already_finished(), "sources": resolved["sources"],
            "retrieval_log": resolved["retrieval_log"], "disclaimer": None,
        }

    # Create a function to generate/stream the text character by character
    def stream_text():
        # Loop through the chat chain stream for all of the reponse context and characters the model is outputting
        for piece in chat_chain.stream({"context": resolved["context"], "question": question}):
            yield piece

    # Return the characters as the model is generating them
    return {
        "answer_stream": stream_text(), "sources": resolved["sources"],
        "retrieval_log": resolved["retrieval_log"], "disclaimer": numeric_answer_disclaimer,
    }

# Create a debug function for when the script is executed on its own
if __name__ == "__main__":
    # Import the helper functions
    from scraper.embed_chunks import load_embedding_model
    from app.retrieval import load_vector_store

    # Print out that the embedding model is loading, along with the vector index
    print("Loading embedding model and index...")
    # Load the embedding model
    embedding_model = load_embedding_model()
    # Load the vector store
    vector_store = load_vector_store(embedding_model)

    # Print out that the chat model is currently loading
    print("Loading chat model...")
    # Load the chat model
    chat_model = load_chat_model()
    # Load the chat chain between the model and the user
    chat_chain = build_chat_chain(chat_model)

    # Create a couple of test questions to test the model's response
    test_questions = [
        "What talent build should I use for Blood Death Knight tanking in raid?",
        "What is the best PvP arena comp for season 2?",
    ]

    # For every question, loop through the models response
    for question in test_questions:
        # Print out template text
        print(f"\n{'=' * 70}")
        print(f"Question: {question}")
        print("=" * 70)

        # Pass the user's query to the model in order to get a response back from the LLM
        result = ask_question(vector_store, embedding_model, chat_chain, question)
        # Print out the models response to the user prompt
        print(f"\nAnswer:\n{result['answer']}")
        # If there is a disclaimer such as a numerical value in the generated text, then include that disclaimer in the response
        if result.get("disclaimer"):
            print(f"\n({result['disclaimer']})")
        # Print out all of the sources for the information used by the LLM to form its reponse
        if result["sources"]:
            print(f"\nSources:\n{result['sources']}")
        # Print out a retrieval log to see what information/data was retrieved by the model
        print(f"\nRetrieval log: {result['retrieval_log']}")