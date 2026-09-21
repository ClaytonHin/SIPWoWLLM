# Exclude the "Changelog", and "In the Same Category" sections from the guide webpages
excluded_headings = {"Changelog", "In The Same Category"}

# Define the tab names to grab the rotation, and stats subpages from the larger guide webpage
guide_tabs = [
    ("rotation", "Rotation"),
    ("stats", "Stats"),
]

# Create a script to walk through the page, grabbing all of the valuable information
# While excluding all of the junk boilerplate, and redudant data on the webpage
walk_page_content_script = """
    () => {
        // Grab the main, or body elements of the website and store its data 
        const main = document.querySelector('main') || document.body;

        // Create an empty list of items
        const items = [];

        // Define a function for walking the webpage structure
        const  walk = (node) => {

            // Loop through all of the children of the parent node, so all of the elements included on the webpage
            for (const child of node.children) {

                // Standardize the tags associated with each child node
                const tag = child.tagName.toLowerCase();

                // Find the h2, and h3 elements on the page, and grab the text data
                if (tag === 'h2' || tag === 'h3') {
                    // Push the found text data into the items list
                    items.push({tag, text: child.textContent.trim()});
                } 
                // Find the h4 element on the page, and grab the text data
                else if (tag === 'h4') {
                    // Push the found text data into the items list
                    items.push({tag: 'h3', text: child.textContent.trim()});
                }
                // Find any paragraph element on the page, and grab the text data
                else if (tag === 'p') {
                    // Grab the text data
                    const text = child.textContent.trim();
                    // If there is text data, then push the paragraph data into the items list
                    if (text.length > 0) items.push({tag: 'p', text});
                }
                // Find any unordered lists elements on the page, and grab the text data
                else if (tag === 'ul') {
                    // Loop through every point in the list
                    for (const li of child.querySelectorAll('li')) {
                        // Grab the text data
                        const text = li.textContent.trim();
                        // If the text data was not empty, push the text data into the items list
                        if (text.length > 0) items.push({tag: 'li', text})
                    }
                }
                // Find the data located within the FAQ block each webpage
                else if (tag === 'details' && child.classList.contains('faq-block__dropdown')) {
                    // Grab the question title for each of the FAQ, before grabbing the answer to each question
                    const headerElement = child.querySelector('.faq-block__header');
                    // Create a variable to store the question answer text
                    let question = '';
                    if (headerElement) {
                        // Clone the entire text, including the question title and answer text
                        const clone = headerElement.cloneNode(true);
                        // Create a variable for the FAQ block text, so it can be removed from the text before saving
                        const badge = clone.querySelector('.faq-block__badge');
                        // If the badge if found in the cloned text, then remove it 
                        if (badge) badge.remove();
                        // Save the question without the FAQ block text
                        question = clone.textContent.trim();
                    }
                    // Check to ensure that data is not null, if the data exists then save it in the items list
                    if (question.length > 0) items.push({tag: 'faq_question', text: question});
                    // Grab the paragraph/answer text from the FAQ block
                    for (const p of child.querySelectorAll('p')) {
                        // Trim the text of boilerplate structure
                        const text = p.textContent.trim();
                        // If the text data exists, then save it to the items list
                        if (text.length > 0) items.push({tag: 'p', text});
                    }
                }
                // Find the data located in the table element on the webpage (This is the talent data specifically)
                else if (tag === 'table') {
                    // Loop through all of the child elements in the table
                    for (const tr of child.querySelectorAll('tr')) {
                        // Grab the row of elements from the table
                        const cells = Array.from(tr.querySelectorAll(':scope > td'));
                        // Skip over the header rows of the table, as this data is not useful
                        if (cells.length === 0) continue;
                        // Create a map of the table data
                        const cellText = cells.map((td) => {
                            // Grab the web links included in the table
                            const links = td.querySelectorAll('a');
                            // Check to ensure the link actually has data
                            if (links.length > 0) {
                                // Return the links in an array structure
                                return Array.from(links).map((a) => a.textContent.trim()).join(', ');
                            }
                            // Return the trimmed table text
                            return td.textContent.trim()
                        });
                        // Grab the text for a row in the table, and join it in the celltext map
                        const rowText = cellText.join(': ').trim();
                        // If the rowText data exists, then push it into the items list
                        if (rowText.length > 0) items.push({tag: 'p', text: rowText});
                    }
                }
                // Grab the remaining table elements data (Legend Data)
                else if (tag === 'fieldset') {
                    // Create a clone of the child elements data
                    const clone = child.cloneNode(true);
                    // Create a clone of the legend child elements data
                    const legendClone = clone.querySelector('legend');
                    // Create an empty label
                    let label = '';
                    // If a legendClone was found, then trim the text that was grabbed
                    if (legendClone) {
                        label = legendClone.textContent.trim();
                        legendClone.remove();
                    }
                    // If there is label text data, then push it into the items list
                    if (label.length > 0) items.push({tag: 'h3', text: label});
                    // Trim the remaining text data
                    const remainingText = clone.textContent.trim();
                    // If there is any remaining text data, then push it into the items list
                    if (remainingText.length > 0) items.push({tag: 'p', text: remainingText});
                }
                else {
                    // Walk through the children nodes
                    walk(child);
                }
            }
        };
        // Walk through the main elements on the page
        walk(main);
        // Return the list of items/text captured
        return items;
    }
"""

# Create a function to find the rotation, and stats page using the guide's Table of Contents (TOC)
def find_tab_url(page, tab_name):
    # Loop through every link inside of the TOC for the webpage
    for link in page.locator(".table-of-contents a").all():
        # Strip all of the boilerplate text
        if link.inner_text().strip() == tab_name:
            href = link.get_attribute("href")
            # Return the full website URL
            return href if href.startswith("http") else f"https://www.icy-veins.com{href}"
    # Return nothing if no links were found that matched either Rotation, or Stats
    return None

# Create a function to scrape the webpage, and store/convert its contents into chunks
def extract_page_sections(page, url):
    # Navigate to the main guide webpage
    page.goto(url, wait_until = "networkidle", timeout = 30000)

    # Walk the webpage and grab every heading, paragraph, and list in a top to bottom page order
    items = page.evaluate(walk_page_content_script)

    # Create empty variables for use during the item loop
    sections = []
    current_section = None
    current_h3_label = None

    # Go through every scraped item, in the order that it appeared (TOP TO BOTTOM)
    for item in items:
        if item["tag"] == "h2":
            # Skip the changelog section, as it only holds redundant or useless data
            if item["text"] in excluded_headings:
                current_section = None
                current_h3_label = None
                continue
            # Create a new chunk for the heading data
            current_section = {"heading": item["text"], "parts": []}
            # Append the section to the sections list
            sections.append(current_section)
            # Update the h3 label
            current_h3_label = None

        # If the current tag is pointing to Header 3
        elif item["tag"] == "h3":
            # Update the h3 label with the found text data
            current_h3_label = item["text"]
            # Check to ensure the current section has data, and is not in the excluded headings list
            if current_section is not None and current_h3_label not in excluded_headings:
                # Append the current section data into the parts list
                current_section["parts"].append(f"{current_h3_label}:")

        # If the current tag is pointed to the FAQ section
        elif item["tag"] == "faq_question":
            # Label the question for the FAQ, so the associated answer is tied to the question
            if current_section is not None:
                # Append the question data into the FAQ section chunk
                current_section["parts"].append(f"Q: {item['text']}")

        # If the current tag is pointed to the paragraph, or list elements
        elif item["tag"] in ("p", "li"):
            # Append the paragraph or list data into their associated chunks
            if current_section is not None:
                current_section["parts"].append(item["text"])

    # Create a empty results list to store each chunk inside of
    results = []
    # Condense each chunk into one larger block of text
    for section in sections:
        content = "\n".join(section["parts"]).strip()
        # Skip any chunk that is Null or has no content/text data
        if content:
            results.append({"heading": section["heading"], "content": content})

    # Return the list of chunks
    return results

# Create a function that scrapes all of the Roatation and Stats guide webpages for their data
def extract_guide_sections(page):
    # Create an empty dictionary to store the chunks
    results = []

    # Loop through each of the tabs on the guide webpage
    for section_type, tab_name in guide_tabs:
        # Grab the webpage URL
        url = find_tab_url(page, tab_name)
        # If there was no tab found on the webpage
        if not url:
            continue

        sections = extract_page_sections(page, url)
        # Loop through each section on the guide webpage and scrape the text data
        for section in sections:
            # Append the results in a dictionary format
            results.append({
                "section_type": section_type,
                "heading": section["heading"],
                "content": section["content"],
                "source_url": url,
            })

    # Return the chunks in a dictionary format
    return results