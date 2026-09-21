# Create a intercept_script string that is javascript code for the playwright headless browser 
# This code is injected by playwright to copy the import code to the clipboard from the talent webpages
intercept_script = """
    window.__originalWriteText = navigator.clipboard.writeText.bind(navigator.clipboard);
    window.__captured_copy = null;
    navigator.clipboard.writeText = (text) => {
        window.__captured_copy = text;
        return window.__originalWriteText(text);
    };
"""

# Create a function that injects/installs the intercept script into the playwrite browser
def install_intercept_script(context):
    # Add the intercept script to the context of the browers, so the talent code can be captured on all webpages
    context.add_init_script(intercept_script)


# Create a function that automates the clicking of the export talents button on the talents webpage
def capture_export_code(page):
    # Find the export talents button on the talent page
    export_button = page.locator(".talent-calculator-wrapper.selected .export-talents")
    # If a talent export button does not exist on the page
    if export_button.count() == 0:
        # Return nothing and exit
        return None

    # Reset/Empty the captured export code in preparation for another code capture
    page.evaluate("() => { window.__captured_copy = null; }")

    # If a new export talents button was discovered on the webpage, then click on it to copy the export code to the clipboard
    export_button.click()
    # Add a timed delay to not spam the website, and to not overcapture over other export codes
    page.wait_for_timeout(500)

    # Return the captured talent export code
    return page.evaluate("() => window.__captured_copy")