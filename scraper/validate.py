# Define the maxiumum and minimum length required for import codes, to ensure data quality (In Characters)
min_import_code_length = 40
max_import_code_length = 250

# Create a class to hold the result of the data validation check
# This will be used to track when data is lost or is not captured correctly
class ValidationResult:
    # Intitialize a validationresult with no exclusion or warnings by default
    def __init__(self):
        self.excluded = False
        self.exclusion_reason = None
        self.warnings = []

    # Create a method to mark data results as excluded, and provide the reason why it was excluded
    def exclude(self, reason):
        self.excluded = True
        # Provide the reasoning for the exclusion
        self.exclusion_reason = reason

    # Create a method to add a warning message when the data was partially lost or corrupted, without directly excluding it
    def warning(self, message):
        # Append the message to the warnings list
        self.warnings.append(message)

# Create a function that checks a build before entering its data into the database
def validate_build_data(build):
    # Create a result object to run the validation tests on
    result = ValidationResult()

    # Get the builds import code from the build dictionary
    import_code = build.get("import_code")
    # If there is no import code for the build, then exclude the build from being adding to the database
    if not import_code:
        # Exclude this import code from being inserted into the database
        result.exclude("Missing Import Code")
        return result

    # Check to ensure that the import code is a printable string, so its data can be viewed
    if not isinstance(import_code, str) or not import_code.isprintable():
        # Exclude this import code from being inserted into the database
        result.exclude("Import Code Contains Non-Printable Characters")
        return result

    # Check to ensure the the import codes length matches what is expected (Between 40-250 Characters)
    if len(import_code) < min_import_code_length or len(import_code) > max_import_code_length:
        result.warning(
            f"Import Code Length {len(import_code)} is outside of the expected 40 - 250 Character Range"
            "Import Code was still stored within the database"
        )

    # Check to ensure the build has a hero talent name
    if not build.get("hero_talent"):
        # If the build does not, then exclude this build from being added into the database
        result.exclude("Missing Hero Talent Name")
        return result

    # Check to ensure the build has a content type label
    if not build.get("content_type"):
        # If the build does not, then exclude this build from being added into the database
        result.exclude("Missing Content Type Label")
        return result

    # Check to ensure the build has a description
    if not build.get("description"):
        # If the build does not, then exclude this build from being added into the database
        result.exclude("Missing Description")
        return result

    # Check to ensure that the build has a screenshot attached
    if not build.get("screenshot_saved"):
        # If the build does not have a screenshot, then give a warning that the screenshot was not captured
        result.warning("Screenshot Has Failed To Capture For This Build")

    # Pass the results of the validation check 
    return result

# Create a function that checks the metadata associated with a specialization before it is stored in the database
def validate_specialization_metadata(spec):
    # Create a result object to run the validation tests on
    result = ValidationResult()

    # Check to ensure the build has a class name and specialization name attached
    if not spec.get("class_name") or not spec.get("spec_name"):
        # If the build does not have a class name or specialization name, then exclude it from being added to the database
        result.exclude("No Class Name Or Specialization Name Found")
        return result

    # Check to ensure the build has a apex talent name attached
    if not spec.get("apex_talent_name"):
        # If the build does not have an apex talent name attached, then include a warning before storing in the database
        result.warning("No Apex Talent Name Found For This Specialization")

    # Check to ensure the build has a current patch version attached
    if not spec.get("patch_version"):
        # If the build does not have an patch version attached, then include a warning before storing in the database
        result.warning("No Patch Version Found")

    # Check to ensure the build has the last updated data for when the guide was last updated
    if not spec.get("last_updated_raw"):
        # If the build does not have an last updated date attached, then include a warning before storing in the database
        result.warning("No Last Updated Date Found")

    # Give the results of the metadata validation checks back
    return result