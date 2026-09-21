# Import all of the required libraries
# Import SQL to handle reading database builds and guide sections
import sqlite3
# Import OS to handle file reads/writes 
import os

# Import the recursivecharactertextsplitter from langchain in order to split the guide text into smaller chunks
# This is required as the Nomic-embedding model only accepts 2048 tokens at a time.
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Create a variable to store the file path for the SQL database file
DB_file_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "talents.db")

# Define the max amount of characters that can be pulled from the guide section
# From testing around 6000 characters = ~1500 tokens, which gives more than enough headroom to ensure proper chunking
max_context_chars = 6000

# Create a splitter that splits each guide section
Content_Splitter = RecursiveCharacterTextSplitter(
    # Define the max chunk size
    chunk_size = max_context_chars,
    # Define the character overlap, so information between two chunks is captured twice.
    # This is to ensure there is no data loss between two chunks
    chunk_overlap = 300,
    # Define the seperators 
    # "\n\n" defines the end of a paragraph, or a break in the paragraph
    # "\n" is for text that is too large to be split in one singular chunk
    # ". " is for large paragraphs of text with no linebreaks or newlines 
    separators = ["\n\n", "\n", ". ", " ", ""]
)

# ***************** TEST FUNCTION *****************
# Create a function that builds and bundles chunks of text and its associated metadata for a row
def build_chunk_for_build(db_row):
    # Define all of the data associated with each row within the database
    (build_id, class_name, spec_name, hero_talent_name, content_type,
     description, is_recommended, import_code, screenshot_path, source_url) = db_row

    # Skip any builds with no description text
    if not description:
        return None

    # Add a recommended note to each build to textually identify the content type of each recommended build
    recommended_note = " This is the recommended build for this content type." if is_recommended else ""

    # Append "build" at the end of each content_type to help with model context 
    build_word = "" if content_type.strip().lower().endswith("build") else " build"

    # Define the structure of the chunked text based on the class, build, and content type
    text = (
        f"{class_name} {spec_name} - {hero_talent_name} {content_type} {build_word}."
        f"{recommended_note} {description}"
    )

    # Define the metadata associated with the build
    chunk_metadata = {
        "chunk_type": "build",
        "source_table": "builds",
        "row_id": build_id,
        "class_name": class_name,
        "spec_name": spec_name,
        "hero_talents": hero_talent_name,
        "content_type": content_type,
        "import_code": import_code,
        "screenshot_path": screenshot_path,
        "source_url": source_url,
    }
    # Return the chunked row text, along with its associated metadata
    return {"text": text, "chunk_metadata": chunk_metadata}

# ***************** TEST FUNCTION *****************
# Create a function that builds one or multiple chunks for an entire guide database row
# This will need to also split the chunks into small enough sections for the embedding model
def build_chunks_for_guide_sections(db_row):
    # Define all of the data varaibles that matches the data structure of the guide table in the database
    section_id, class_name, spec_name, section_type, heading, content, source_url = db_row

    # If there is no content/text in the content field, then return nothing
    if not content:
        return []

    # Check to ensure the amount of characters in a chunk does not exceed the max amount of alloted characters
    if len(content) > max_context_chars:
        # Split the chunk into smaller pieces
        chunk_pieces = Content_Splitter.split_text(content)
    else:
        # The chunk does not need to split, pass the entire text as the context
        chunk_pieces = [content]

    # Create an empty chunk dictionary
    chunks = []
    # Loop through each of the chunk pieces and combine the data for entry in the chunk dictionary
    for i, chunk_piece in enumerate(chunk_pieces):
        # If a section was split into multiple chunks, add a label to know which part of a chunk the text is from
        part_label = f" (part {i + 1} of {len(chunk_pieces)})" if len(chunk_pieces) > 1 else ""
        # Combine the class, spec, and section type into one large combined chunk of text
        text = f"{class_name} {spec_name} {section_type}: {heading} {part_label}. {chunk_piece}"

        chunk_metadata = {
            "chunk_type": "guide_section",
            "source_table": "guide_sections",
            "row_id": section_id,
            "class_name": class_name,
            "spec_name": spec_name,
            "section_type": section_type,
            "heading": heading,
            "part": i + 1,
            "total_parts": len(chunk_pieces),
            "source_url": source_url,
        }
        # Append the chunked text, and metadata into the main chunk dictionary
        chunks.append({"text": text, "chunk_metadata": chunk_metadata})
    return chunks

# Create a function to read all builds and guides from the database
# Returns the entire list of data into designated split chunks
def build_all_chunks(db_path = DB_file_path):
    # Create a connection to the SQL database
    DB_connection = sqlite3.connect(db_path)
    # Create an empty chunk dictionary that will store all of the created chunks text + metadata
    chunks = []

    # Read every build, and join it together based on its class and spec name
    build_rows = DB_connection.execute("""
        SELECT b.id, c.name, s.name, ht.name, b.content_type,
                b.description, b.is_recommended, b.import_code, b.screenshot_path, s.source_url
        FROM builds b
        JOIN hero_talents ht ON b.hero_talent_id = ht.id
        JOIN specs s on ht.spec_id = s.id
        JOIN classes c ON s.class_id = c.id
    """).fetchall()

    # Read each guide section, and join it together based on its class and spec name
    guide_section_rows = DB_connection.execute("""
    SELECT gs.id, c.name, s.name, gs.section_type, gs.heading, gs.content, gs.source_url
    FROM guide_sections gs
    JOIN specs s ON gs.spec_id = s.id
    JOIN classes c ON s.class_id = c.id
    """).fetchall()

    # Go through each row in the builds table, and build a chunk for each one
    for row in build_rows:
        chunk = build_chunk_for_build(row)
        if chunk is not None:
            chunks.append(chunk)

    # Go through each row in the guide section, and build chunks for each row in the table
    for row in guide_section_rows:
        chunks.extend(build_chunks_for_guide_sections(row))

    # Close the connection to the database
    DB_connection.close()
    return chunks

# If this script is executed directly then build all of the chunks with additional debug info
if __name__ == "__main__":
    # Build all of the text chunks
    chunks = build_all_chunks()

    # Print out the total number of chunks built
    print(f"Total Chunks Built: {len(chunks)}")

    # Create a count for how many build related chunks were created
    build_count = sum(1 for c in chunks if c["chunk_metadata"]["chunk_type"] == "build")
    # Create a count for how many guide related chunks were created
    guide_count = sum(1 for c in chunks if c["chunk_metadata"]["chunk_type"] == "guide_section")
    # Print the total number of build related chunks
    print(f" Total Build Related Chunks: {build_count}")
    # Print out the total number of guide related chunks
    print(f" Total Guide Related Chunks: {guide_count}")

    # Define that the sample chunk begins below this text
    print("\nSample Chunk: ")
    # Print out a text sample of a generated chunk [:300] = 300 Characters
    print(chunks[0]["text"][:300])
    # Print out a metadata sample of a generated chunk
    print("Chunk Metadata: ", chunks[0]["chunk_metadata"])