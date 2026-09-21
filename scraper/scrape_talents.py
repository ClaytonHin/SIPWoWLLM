# Import the required libraries
# Datetime is used to timestamp when the data was scraped
import datetime
# OS is to read/write to files
import os
# Playwright to control the headless browser and to scrape the data
from playwright.sync_api import sync_playwright

# Import helper functions/scripts
from . import db
from . import clipboard
from . import validate
from .extract_talent_page import extract_full_talent_page
from .extract_guide_sections import extract_guide_sections

# Build the relative file paths
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class_urls_path = os.path.join(project_root, "Class_URLs.txt")
db_path = os.path.join(project_root, "data", "talents.db")
screenshots_path = os.path.join(project_root, "data", "screenshots")

# Create a function that reads the class URLs and turns them into a dictionary based on class names
def parse_class_urls(path):
    """Parses Class_URLs.txt into {class_name: {"talents": [...], "leveling": [...]}}."""
    # Create an empty class dict
    classes = {}
    current_class = None
    current_section = None

    # Read through the Class_URLs.txt file for the website URLs
    with open(path, encoding = "utf-8") as f:
        # Loop through each line in the text file
        for raw_line in f:
            # Grab the line text data
            line = raw_line.strip()
            # Skip any blank lines or whitespace
            if not line:
                continue

            # If the current line is a talent URL, add it to the current section
            if line == "Talents:":
                current_section = "talents"
                continue

            # If the current line is a confirmed http URL
            if line.startswith("http"):
                # If the website contains a valid http prefix, and is a confirmed talent website
                if current_class and current_section:
                    classes[current_class][current_section].append(line)
                continue

            # Remove text file formatting (This was used for visual validation)
            if line.endswith(":"):
                # Remove the title formatting in the text document
                current_class = line[:-1].strip()
                classes[current_class] = {"talents": [], "leveling": []}
                current_section = None
    return classes

# Create a function to turn the parsed class URLs into a list of class names, and url pairs
def build_full_page_list(class_urls_path):
    classes = parse_class_urls(class_urls_path)
    # Create an empty pages list
    pages = []
    # Go through each class name and append the URL for each page
    for class_name, sections in classes.items():
        for url in sections["talents"]:
            pages.append((class_name, url))
    # Return the list of class names with associated urls into the pages list
    return pages

# Create a function to fully scrape a webpage
# This should also include data validation
def scrape_page(page, connection, class_name, url, screenshots_root, report):
    # Initialize a fresh/empty report entry for later data validation
    page_report = {"class_name": class_name, "url": url, "builds_found": 0, 
                   "builds_stored": 0, "builds_excluded": [], "warnings": []}

    # Attempt to begin scraping data from the talents webpage
    try:
        # Run a validation check before saving the data to the database
        result = extract_full_talent_page(page, class_name, url, screenshots_root)
    except Exception as e:
        # If the data failed validation, report why it failed
        page_report["error"] = str(e)
        report["pages"].append(page_report)
        #  Print the error to the console
        print(f" Error on {url}: {e}")
        return

    # Check and validate all of the specialization, and class info/data are formatted correctly
    spec_validation = validate.validate_specialization_metadata({
        "class_name": result["class_name"],
        "spec_name": result["spec_name"],
        "role": result["role"],
        "apex_talent_name": result["apex_talent_name"],
        "patch_version" : result["patch_version"],
        "last_updated_raw": result["last_updated_raw"],
    })
    # Give back the warnings from the specialization metadata report (If Any)
    page_report["warnings"].extend(spec_validation.warnings)

    # If the metadata failed the validation process, log the reason and add it to the report
    if spec_validation.excluded:
        # Add the reason the metadata failed validation to the report
        page_report["error"] = f"Spec Metadata Excluded: {spec_validation.exclusion_reason}"
        # Add the report to the pages list
        report["pages"].append(page_report)
        # Print the reason why the metadata was excluded / failed validation
        print(f" Excluded Metadata on {url}: {spec_validation.exclusion_reason}")
        return

    # Insert the class and specialization info into the database if they have passed validation
    class_id = db.insert_class_name_into_db(connection, result["class_name"])
    spec_id = db.insert_spec_into_db(
        connection, class_id, result["spec_name"], result["role"], result["apex_talent_name"],
        result["source_url"], result["patch_version"], result["last_updated_raw"],
        datetime.datetime.now(datetime.UTC).isoformat(),
    )

    # Generate a page report for the apex talents
    page_report["apex_talent_name"] = result.get("apex_talent_name")
    # Generate a page report for the debug class associated with the apex talents
    page_report["apex_talent_debug_class"] = result.get("apex_talent_debug_class")
    # Generate a page report for all of the builds found
    page_report["builds_found"] = len(result["builds"])

    # Try to scrape all of the Rotation, Gear, and Stats subpages for each specialization
    try:
        guide_sections = extract_guide_sections(page)
    except Exception as e:
        guide_sections = []
        page_report["warnings"].append(f"Guide Section Scraping Has Failed: {e}")

    # Insert each of the guide section chunks into the database
    for section in guide_sections:
        db.insert_guide_section_into_db(
            connection, spec_id, section["section_type"], section["heading"], section["content"],
            section["source_url"], datetime.datetime.now(datetime.UTC).isoformat(),
        )
    # Pass all of the guides that passed or failed into the page report
    page_report["guide_sections_found"] = len(guide_sections)

    # Track the hero talent ids that are already in the database, to remove the possibility of duplicates being added
    hero_talent_ids = {}

    # Loop through every build on the webpage (Including Sub-builds for other specializations)
    for build in result["builds"]:
        # Validate the build data
        validation = validate.validate_build_data(build)

        # If the build failed validation
        if validation.excluded:
            # Add the exclusion to the page report, with the reason why it was excluded
            page_report["builds_excluded"].append({
                "hero_talent": build["hero_talent"],
                "content_type": build["content_type"],
                "reason": validation.exclusion_reason,
            })
            continue

        # Log any warnings found during data validation
        for w in validation.warnings:
            # Add the warnings to the page report
            page_report["warnings"].append(f"{build["hero_talent"]} / {build["content_type"]}: {w}")

        # Insert the builds hero talent data into the database after it has been validated
        hero_name = build["hero_talent"]
        # Check to see if the hero talent id exists
        if hero_name not in hero_talent_ids:
            filter_index_prefix = int(build["filter_index"].split("-")[0])
            hero_talent_ids[hero_name] = db.insert_hero_talent_into_db(connection, spec_id, hero_name, filter_index_prefix)
        # Update the hero talent id
        hero_talent_id = hero_talent_ids[hero_name]

        # Insert all of the validated build data into the database
        db.insert_build_into_db(
            connection, hero_talent_id, build["content_type"], build["filter_index"], build["import_code"],
            build["import_code_source"], build["description"], build["raw_extracted_text"], build["is_recommended"],
            build["recommendation_tags"], build["screenshot_path"],
        )
        # Add the number of builds stored to the page report
        page_report["builds_stored"] += 1

    # Save the newly inserted or updated data to the database
    connection.commit()
    # Print out the full page report
    report["pages"].append(page_report)
    print(f" {page_report["builds_stored"]} / {page_report["builds_found"]} Builds Stored "
          f"({len(page_report["builds_excluded"])} Excluded, {len(page_report["warnings"])} Warnings)")


# Create a function to print out the full scraper report, once every webpage has been scraped
def print_scraper_report_summary(report):
    print("\n" + "=" * 70)
    print("Scrape Report & Validation Summary")
    print("\n" + "=" * 70)

    # Get the total number of pages scraped
    total_pages = len(report["pages"])
    # Get the total number of pages that failed validation
    failed_pages = [p for p in report["pages"] if "error" in p]
    print(f"\nPages Attempted: {total_pages} | Pages Failed: {len(failed_pages)}")

    # Print a summary of every webpage that was scraped from
    for p in report["pages"]:
        print(f"\n{p['class_name']}: {p['url']}")
        # If there was an error during the scraping process or validation of that page, print the error
        if "error" in p:
            print(f" ERROR: {p['error']}")
            continue
        # Print the total number of builds found
        print(f" Builds Found: {p['builds_found']} Builds Stored: {p['builds_stored']}")
        # Print the total number of guide pages found
        print(f" Guide Sections Found: {p.get('guide_sections_found', 0)}")
        # Print the total number of apex talent names that were found on the webpages
        print(f" Apex Talent Names: {p.get('apex_talent_name')!r}")
        # Check to see if the backup debug class was used
        if p.get("apex_talent_debug_class"):
            print(f" Apex Talents Debug Class (Fallback Was Used): {p['apex_talent_debug_class']}")
        # Print out the total number of builds that were excluded
        for excluded in p["builds_excluded"]:
            print(f" Excluded: {excluded['hero_talent']} / {excluded['content_type']} - {excluded['reason']}")
        # Print out the total number of warnings that were generated during validation
        for w in p["warnings"]:
            print(f" Warning: {w}")

# Create the main function
def main():
    # Build the full list of every webpage that needs to be scraped
    pages_to_scrape = build_full_page_list(class_urls_path)
    print(f"Scraping {len(pages_to_scrape)} pages...")

    # Check to ensure the data folder exists, if not then create it
    os.makedirs(os.path.dirname(db_path), exist_ok = True)

    # Establish a connection to the database
    connection = db.connect_to_database(db_path)

    # Create a blank page report list 
    report = {"pages": []}

    # Open a playwright browser, and begin scraping the data
    with sync_playwright() as p:
        # Launch a headless chromium browser
        browser = p.chromium.launch()
        context = browser.new_context(device_scale_factor = 2)
        # Install the clipboard intercept script so its ready to be executed as soon as a page is loaded
        clipboard.install_intercept_script(context)
        page = context.new_page()

        # Go through each URL based on their class names and scrape the necessary data
        for class_name, url in pages_to_scrape:
            # Print to the console that the scraping is in progress
            print(f"\nScraping {class_name}: {url}")
            scrape_page(page, connection, class_name, url, screenshots_path, report)

        # When there are no more classes to scrape, then close the browser
        browser.close()

    # Close the database connection
    connection.close()
    # Print out a full scraper report
    print_scraper_report_summary(report)

if __name__ == "__main__":
    main()