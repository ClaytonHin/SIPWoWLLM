# Import the required libraries
# OS is for reading/writing files
import os
# SQLite3 is used for database management and queries
import sqlite3

# Define the project's root folder
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Define the db file path
db_path = os.path.join(project_root, "data", "talents.db")

# Create a function for connecting to the database
def connect():
    # Establish a connection based on the database file path
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection

# Create a function that returns a dictionary of every class name sorted alphabetically
def get_all_classes(connection):
    rows = connection.execute("SELECT id, name FROM classes ORDER BY name").fetchall()
    # Return all rows into a python dictionary
    return [dict(row) for row in rows]

# Create a function that gets all specializations for a given class
def get_specs_for_class(connection, class_id):
    rows = connection.execute(
        "SELECT id, name, role, apex_talent_name FROM specs WHERE class_id = ? ORDER BY name",
        (class_id,),
    ).fetchall()
    # Return a dictionary of every spec associated with their classes
    return [dict(row) for row in rows]

# Create a function to get all builds for a given specialization
def get_builds_for_spec(connection, spec_id):
    rows = connection.execute(
        """
        SELECT b.id, b.content_type, b.import_code, b.description, b.is_recommended, b.screenshot_path, ht.name AS hero_talent_name
        FROM builds b
        JOIN hero_talents ht ON ht.id = b.hero_talent_id
        WHERE ht.spec_id = ?
        ORDER BY ht.filter_index_prefix, b.filter_index
        """,
        (spec_id,),
    ).fetchall()
    # Return a dictionary of every build for an associated specialization
    return [dict(row) for row in rows]