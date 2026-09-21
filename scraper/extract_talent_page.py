# Import the required libraries
# OS is used to read/write files
import os
# RE is used to parse the specialized spec info from the talent webpage
import re
# Import the helper files
from . import clipboard
from . import screenshot as screenshot_mod

# Define the pattern found for each of the class titles to label the data to its associated class
# Every class title starts with a Prefix, Role, Spec, Build, and Patch Version in that order
# Utilize a regex expression, and the compile function to reutilze this pattern across every talent webpage
role_pattern = re.compile(
    r"^(?P<prefix>.+?)\s+(?P<role>Tank|Healing|DPS)\s+"
    r"Spec, Builds,(?: and Talents| Talents, and Pet Talents)\s*[—-]\s*(?P<patch>[\d.]+)\s*$"
)

# Find when the talent guide was last updated
last_updated_pattern = re.compile(r"Last Updated:\s*([^\n]+)")

# Create a function to slugify all of the webpage text into its own file
def slugify_text(text):
    # Standardize the characters by removing all non letter or number characters, and replacing them with underscores
    # This is to ensure all files are created without whitespace errors
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    # Return the slugified text
    return slug or "unknown"

# Create a function that reads the class nname, spec name, role, and current patch version from the talent page
def parse_page_metadata(page, class_name):
    # Grab the pages title text (Header 1 text)
    page_title = page.locator("h1").first.inner_text().strip()
    # Match the title against the pattern expected by the role pattern
    matched_title = role_pattern.match(page_title)

    # Create empty variables to store the page data in
    spec_name = None
    role = None
    patch_version = None

    # Check to see if the actual title matched the pattern
    if matched_title:
        # Grab the prefix data within the title
        prefix = matched_title.group("prefix").strip()
        # Grab the role data within the title
        role = matched_title.group("role")
        # Grab the patch version data from the title
        patch_version = matched_title.group("patch")

        # Grab the name of the specialization, by removing the class name from the prefix
        if prefix.endswith(class_name):
            # Extract the class name from the prefix data
            spec_name = prefix[: -len(class_name)].strip()
        else:
            # If the class names do not line up correctly
            spec_name = prefix.replace(class_name, "").strip()
            # If a specialization name could not be found, then replace its data with the prefix data
            if not spec_name:
                spec_name = prefix

    # Grab all of the body text from the webpage
    body_text = page.evaluate("() => document.body.innerText")
    # Grab the last updated text from the webpage
    last_updated_match = last_updated_pattern.search(body_text)
    # Grab the date for when the article/guide was last updated
    last_updated_raw = last_updated_match.group(1).strip() if last_updated_match else None

    # Return the data in a dictionary format
    return {
        "h1_text": page_title,
        "class_name": class_name,
        "spec_name": spec_name,
        "role": role,
        "patch_version": patch_version,
        "last_updated_raw": last_updated_raw,
    }

# Define the pattern found for apex talents
apex_heading_pattern = re.compile(r"Apex Talents?\s*[:\-]\s*(.+)")

# Create a function to find the name of the apex talent from the talent webpage
def extract_apex_talent_name(page):
    # Look for a heading that matches the apex_heading_pattern
    heading = page.locator("h2, h3").filter(has_text = apex_heading_pattern).first
    # If there was a heading that was found
    if heading.count() > 0:
        match = apex_heading_pattern.search(heading.inner_text().strip())
        # If the apex talent name was found
        if match:
            # Return the apex talent name
            return match.group(1).strip(), None

    # If the heading wasnt found on the webpage, fall back to the icon for the apex talent
    container = page.locator(".talent-calculator-wrapper.selected .apex-talent-container")
    if container.count() == 0:
        return None, None

    # Check the parent elements to find the apex talent name
    for attribute in ("title", "aria-label", "data-tooltip", "data-name"):
        val = container.get_attribute(attribute)
        # If the parent has a value, then return its text value stripped of whitespace
        if val:
            return val.strip(), None

    # Check the child elements to find the apex talent name
    for selector in [".apex-talent-name", "[class*='name']", "img"]:
        child_element = container.locator(selector).first
        # If there were child elements found on the page
        if child_element.count() > 0:
            # Loop through the attributes in the element
            for attribute in ("title", "aria-label", "alt"):
                # Get the value of the attribute
                val = child_element.get_attribute(attribute)
                # If a value has data, then return the scraped data stripped of whitespace
                if val:
                    return val.strip(), None

            # Strip the element text
            text = child_element.inner_text().strip()
            # If there was text data, then return the found text
            if text:
                return text, None

    # If both the parent or the child elements of the apex talent title did not have the name of the apex talent
    # Attempt to parse the data from the CSS elements on the webpage
    icon_element = container.locator("[class*='apextalent']").first
    # If there were icon elements found on the webpage
    if icon_element.count() > 0:
        # Get the class attribute from the CSS icon
        class_attribute = icon_element.get_attribute("class") or ""

        # Try to match the apextalent name from the class attribute
        match = re.search(r"apextalent_\w+?_(\w+)", class_attribute)

        # If a apex talent name match was found
        if match:
            # Create a slug from the matched name
            slug = match.group(1)

            # Use a regex to find the words in the slug, and capitalize each word to create a name guess
            words = re.findall(r"[A-Za-z][a-z]*[0-9]+", slug)

            # Create a name guess by capitalizing each word in the slug, and joining them together with spaces
            name_guess = " ".join(w.capitalize() for w in words)

            # Return the name guess, and the class attribute 
            return name_guess, class_attribute
        # If a match was not found, then return None, and the class attribute
        return None, class_attribute

    # If the apex talent name could not be found, then return None for both values
    return None, None

# Create a function to collect the hero talents for each specialization
def collect_hero_talents(page):
    # Create a list to store the hero talents
    hero_talents = []
    # Loop through each of the hero talent elements on the page
    for outer in page.locator(".filter-outer").all():
        # Grab the name of the hero talent from the outer element
        name_element = outer.locator(".hero-talent-name").first

        # If the name element was not found, then skip this hero talent
        if name_element.count() == 0:
            continue
        # Get the inner text of the name element and strip whitespace
        hero_name = name_element.inner_text().strip()

        sections = []
        # Loop through each of the sections within the outer element
        for section in outer.locator(".filter-sections .filter-section[data-filter-index]").all():
            # Grab the filter index prefix from the section element
            filter_index = section.get_attribute("data-filter-index")

            # Grab the section name element from the section element
            section_name_element = section.locator(".section-name").first

            # Grab the section name text from the section name element, if it exists
            content_type = section_name_element.inner_text().strip() if section_name_element.count() > 0 else None

            # Check if the build is recommended
            is_recommended = section.locator(".tag.best_choice").count() > 0

            # Grab any tags associated with the builds
            recommendation_tags = [
                tag.inner_text().strip() for tag in section.locator(".iv-tag").all()
            ]
            # Append the section data to the sections list
            sections.append({
                "filter_index": filter_index,
                "content_type": content_type,
                "is_recommended": is_recommended,
                "recommendation_tags": recommendation_tags,
            })
        # Append the hero talent data to the hero talents list
        hero_talents.append({"name": hero_name, "sections": sections})
    # Return the list of hero talents
    return hero_talents

# Create a function to collect all of the description text assoicated with each build
def collect_description_by_index(page):
    # Create a dictionary to store the description text for each build
    description = {}
    # Loop through each of the root selectors that contain the build description text
    for root_selector in [
        ".talent-calculator-filters-content .filter-content-wrapper[data-filter-index]",
        ".talent-calculator-filters-content-bottom .filter-content-wrapper[data-filter-index]",
    ]:
        #
        for wrapper in page.locator(root_selector).all():
            # Grab the filter index from the wrapper element
            filter_index = wrapper.get_attribute("data-filter-index")

            # Grab the heading element from the wrapper element
            heading_element = wrapper.locator(".heading_container h3").first

            # Grab the heading text from the heading element, if it exists
            heading = heading_element.inner_text().strip() if heading_element.count() > 0 else None

            # Grab the paragraph elements from the wrapper element
            paragraphs = [p.inner_text().strip() for p in wrapper.locator("p").all() if p.inner_text().strip()]

            # Build the entry for the description, based on its filter index
            entry = description.setdefault(filter_index, {"heading": None, "paragraphs": []})
            # If a heading was found
            if heading and not entry["heading"]:
                # Save the heading as an entry
                entry["heading"] = heading
            entry["paragraphs"].extend(paragraphs)
    # Return the description text for every building using the filter_index as a key
    return description

# Create a function to perform a full data extraction for a talent build webpage
def extract_full_talent_page(page, class_name, url, screenshots_root):
    # Navigate/open the talent webpage, and wait until it is idle/fully loaded
    page.goto(url, wait_until = "networkidle", timeout = 30000)
    # Wait for the talent element to fully load on the page, which is the last element loaded on the webpage
    page.wait_for_selector(".talent-calculator-filters-inner", timeout = 15000)

    # Read the specialization specific metadata from the webpage
    metadata = parse_page_metadata(page, class_name)

    # If no specialization was found, then return an empty build dict
    if not metadata["spec_name"]:
        return {
            **metadata,
            "apex_talent_name": None,
            "apex_talent_debug_class": None,
            "source_url": url,
            "builds": [],
        }

    # Since the webpage has been fully loaded, and validated. Start grabbing the talent and description text
    hero_talents = collect_hero_talents(page)
    description_by_index = collect_description_by_index(page)

    # Build the folder path for the slugified screenshot data
    # This folder will be where the talent screenshots are saved to
    specialization_slug = slugify_text(metadata["spec_name"] or "unknown_spec")
    class_slug = slugify_text(class_name)
    screenshot_directory = os.path.join(screenshots_root, class_slug, specialization_slug)

    # Ensure that the screenshots folder exists before saving any screenshots into it
    os.makedirs(screenshot_directory, exist_ok = True)

    # Initialize the apex talent name and build list variables
    apex_talent_name = None
    apex_talent_debug = None
    builds = []

    # Loop through every hero talent available on the talent webpage
    for hero_talent in hero_talents:
        hero_name = hero_talent["name"]

        # Loop through every section under the hero talents to grab the import code and talent tree screenshot
        for section in hero_talent["sections"]:
            # Match each sections filter index for the collected hero talents
            filter_index = section["filter_index"]
            content_type = section["content_type"] or "unknown"

            # Click on the hero talents tab to 100% ensure the correct talent tree is shown for screenshotting
            page.locator(".filter-hero-talent").filter(has_text = hero_name).first.click()
            page.locator(f'.filter-section[data-filter-index = "{filter_index}"]').click()
            # Create a timer to ensure the webpage has fully rendered/loaded
            page.wait_for_timeout(500)

            # Since the apex talent name is the same for every build under one specialization, it only needs to be extracted once per specialization
            if apex_talent_name is None and apex_talent_debug is None:
                # Extract the apex talent name
                apex_talent_name, apex_talent_debug = extract_apex_talent_name(page)

            # Grab the build's import code from the clipboard
            import_code = clipboard.capture_export_code(page)

            # Slugify the scraped text
            hero_slug = slugify_text(hero_name)
            content_slug = slugify_text(content_type)
            filter_index_slug = filter_index.replace("-", "_")
            screenshot_file_name = f"{hero_slug}_{content_slug}_{filter_index_slug}.png"
            screenshot_path = os.path.join(screenshot_directory, screenshot_file_name)

            # Take a screenshot of the shown talent tree
            screenshot_saved = screenshot_mod.capture_build_screenshot(page, screenshot_path)
            relative_screenshot_path = os.path.relpath(screenshot_path, screenshots_root).replace(os.sep, "/")

            # Grab the builds description using the filter index
            description_data = description_by_index.get(filter_index, {"heading": None, "paragraphs": []})
            description = " ".join(description_data["paragraphs"]) if description_data["paragraphs"] else None
            raw_extracted_text = "\n".join(
                filter(None, [description_data["heading"]] + description_data["paragraphs"])
            ) or None

            # Add all of the build data into the list of builds
            builds.append({
                "hero_talent": hero_name,
                "content_type": content_type,
                "filter_index": filter_index,
                "import_code": import_code,
                "import_code_source": "clipboard",
                "description": description,
                "raw_extracted_text": raw_extracted_text,
                "is_recommended": section["is_recommended"],
                "recommendation_tags": section["recommendation_tags"],
                "screenshot_path": relative_screenshot_path if  screenshot_saved else None,
                "screenshot_saved": screenshot_saved,
            })

    # Give back all of the specialization metadata for each build
    return {
        **metadata,
        "apex_talent_name": apex_talent_name,
        "apex_talent_debug_class": apex_talent_debug,
        "source_url": url,
        "builds": builds,
    }