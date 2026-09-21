# Local Database Schema / Structure

# Import all of the required libraries
# SQLite3 is prepackaged into Python, so this will be used for database creation/mangement
import sqlite3
# Json is used to store all of the recommendation tags list in JSON as SQL does not support lists natively
import json

# Create the SQL schema for the database tables
# Before creating a table, check to ensure it does not already exist
SCHEMA = """
-- Create the Class table, which will store the name for every class
CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);

-- Create the Specialization table, which will store the specialization info for associated classes
CREATE TABLE IF NOT EXISTS specs (
    id INTEGER PRIMARY KEY,
    class_id INTEGER NOT NULL REFERENCES classes(id),
    name TEXT NOT NULL,
    role TEXT,
    apex_talent_name TEXT,
    source_url TEXT NOT NULL,
    patch_version TEXT,
    last_updated TEXT,
    scraped_at TEXT NOT NULL,
    UNIQUE(class_id, name)
);

-- Create the Hero Talents table, which will store the hero talent information associated with each specialization
CREATE TABLE IF NOT EXISTS hero_talents (
    id INTEGER PRIMARY KEY,
    spec_id INTEGER NOT NULL REFERENCES specs(id),
    name TEXT NOT NULL,
    filter_index_prefix INTEGER NOT NULL,
    UNIQUE(spec_id,name)
);

-- Create the Builds table, which will store all of information associated with each specialization build
CREATE TABLE IF NOT EXISTS builds (
    id INTEGER PRIMARY KEY,
    hero_talent_id INTEGER NOT NULL REFERENCES hero_talents(id),
    content_type TEXT NOT NULL,
    filter_index TEXT NOT NULL,
    import_code TEXT NOT NULL,
    import_code_source TEXT NOT NULL,
    description TEXT,
    raw_extracted_text TEXT,
    is_recommended INTEGER NOT NULL DEFAULT 0,
    recommendation_tags TEXT,
    screenshot_path TEXT,
    UNIQUE(hero_talent_id, filter_index)
);

-- Create the Guide Sections table, which holds all of the data/information from the specialization guides+rotation+stats
CREATE TABLE IF NOT EXISTS guide_sections (
    id INTEGER PRIMARY KEY,
    spec_id INTEGER NOT NULL REFERENCES specs(id),
    section_type TEXT NOT NULL,
    heading TEXT NOT NULL,
    content TEXT NOT NULL,
    source_url TEXT NOT NULL,
    scraped_at TEXT NOT NULL,
    UNIQUE(spec_id, section_type, heading)
);
"""

# Create a function to allow for a read and write connection to and from database
def connect_to_database(db_path):
    # Create a connection point/variable to the SQLite3 database
    connection = sqlite3.connect(db_path)
    # Start/execute the intial database connection
    connection.execute("PRAGMA foreign_keys = ON")
    # If the database was successfully created/connected to, then create the tables define in the schema above
    connection.executescript(SCHEMA)
    # Return the connection object, so it can be used to insert and update data within the database
    return connection

# Create a function to insert each of the class names into the database
def insert_class_name_into_db(connection, name):
    # Try to insert a class into the database, unless one already exists
    connection.execute("INSERT OR IGNORE INTO classes (name) VALUES (?)", (name,))
    # Grab the ID associated with each class name as a tuple
    db_row = connection.execute("SELECT id FROM classes WHERE name = ?", (name,)).fetchone()
    # Return the id associated with this class name/row
    return db_row[0]

# Create a function to insert specialization data into the database
def insert_spec_into_db(connection, class_id, name, role, apex_talent_name, source_url,
                 patch_version, last_updated, scraped_at):
    # Insert a specialization, and its required values into the database
    connection.execute(
        """
        INSERT INTO specs (class_id, name, role, apex_talent_name, source_url, patch_version,
                    last_updated, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(class_id, name) DO UPDATE SET
            role = excluded.role,
            apex_talent_name = excluded.apex_talent_name,
            source_url = excluded.source_url,
            patch_version = excluded.patch_version,
            last_updated = excluded.last_updated,
            scraped_at = excluded.scraped_at
        """,
        # Convert the scraped data into a tuple before insertion into the database
        (class_id, name, role, apex_talent_name, source_url, patch_version, last_updated, scraped_at),
    )
    # Lookup the generated ID for the specialization, to allow for talents to be attached to classes
    db_row = connection.execute(
        "SELECT id FROM specs WHERE class_id = ? AND name = ?", (class_id, name)
    ).fetchone()
    # Return the generated ID number for each specialization
    return db_row[0]

# Create a function to insert hero talent data into the database
def insert_hero_talent_into_db(connection, spec_id, name, filter_index_prefix):
    # Insert the hero talents into the database if they do not already exist
    connection.execute(
        """
        INSERT INTO hero_talents (spec_id, name, filter_index_prefix)
        VALUES (?, ?, ?)
        ON CONFLICT(spec_id, name) DO UPDATE SET
            filter_index_prefix = excluded.filter_index_prefix
        """,
        (spec_id, name, filter_index_prefix),
    )
    # Look up the generated id for the hero talents
    row = connection.execute(
        "SELECT id FROM hero_talents WHERE spec_id = ? AND name = ?", (spec_id, name)
    ).fetchone()
    # Return the ID number for the hero talents
    return row[0]

# Create a function to insert build data into the database
def insert_build_into_db(connection, hero_talent_id, content_type, filter_index, import_code,
                         import_code_source, description, raw_extracted_text, is_recommended,
                         recommendation_tags, screenshot_path):
    connection.execute(
        """
        INSERT INTO builds (hero_talent_id, content_type, filter_index, import_code,
                            import_code_source, description, raw_extracted_text,
                            is_recommended, recommendation_tags, screenshot_path)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(hero_talent_id, filter_index) DO UPDATE SET
            content_type = excluded.content_type,
            import_code = excluded.import_code,
            import_code_source = excluded.import_code_source,
            description = excluded.description,
            raw_extracted_text = excluded.raw_extracted_text,
            is_recommended = excluded.is_recommended,
            recommendation_tags = excluded.recommendation_tags,
            screenshot_path = excluded.screenshot_path
        """,
        # Convert the data into a tuple, and ensure that the recommendation tags are stored in a json file
        (hero_talent_id, content_type, filter_index, import_code, import_code_source, description,
         raw_extracted_text, int(is_recommended), json.dumps(recommendation_tags), screenshot_path),
    )

# Create a function that inserts guide (Rotation, Gear, Stats) data into the guide table
def insert_guide_section_into_db(connection, spec_id, section_type, heading, content, source_url, scraped_at):
    connection.execute(
        """
        INSERT INTO guide_sections (spec_id, section_type, heading, content, source_url, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (spec_id, section_type, heading) DO UPDATE SET
            content = excluded.content,
            source_url = excluded.source_url,
            scraped_at = excluded.scraped_at
        """,
        # Convert the data into a tuple
        (spec_id, section_type, heading, content, source_url, scraped_at),
    )