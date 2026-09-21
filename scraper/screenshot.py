# Import the required libraries
# IO is used to hold the screenshot in memory before it is automatically cropped and saved to disk
import io
# PIL is used to automatically crop images 
from PIL import Image

# Define the sharpness of the image when it is rendered using PIL
device_scale_factor = 2
# Define the padding added to the left and the right of the screenshot crop
horizontal_padding = 30
# Define the padding added above the screenshot crop
top_padding = 8
# Define the padding added below the screenshot crop
bottom_padding = 15

# Create a function that screenshots the current build's talent tree, and associated apex talent
def capture_build_screenshot(page, out_path):
    # Find the talent tree container on the open talent tree webpage
    tree_container = page.locator(".talent-calculator-wrapper.selected .outer-tree-container")
    # Find the apex talent icon for the currently open talent tree
    apex_talent = page.locator(".talent-calculator-wrapper.selected .apex-talent-container")

    # If the tree container, or the apex talent could not be found, then return false to noify the screenshot process has failed
    if tree_container.count() == 0 or apex_talent.count() == 0:
        return False

    # Reposition the potision of the webpage to the top left, to ensure proper screenshots on other embedded specialization builds
    page.evaluate("() => window.scrollTo(0, 0)")

    # Get the position and size of the talent tree container
    talent_tree_box = tree_container.bounding_box()
    # Get the position and size of the apex talent containner
    apex_box = apex_talent.bounding_box()

    # If either measurement failed, then fail and notify that the screenshot has not been captured
    if talent_tree_box is None or apex_box is None:
        return False

    # Find the left most edge of the crop box
    left_edge = min(talent_tree_box["x"], apex_box["x"]) - horizontal_padding
    # Work out the top edge of the crop box
    top_edge = min(talent_tree_box["y"], apex_box["y"]) - top_padding
    # Find the right most edge of the crop box
    right_edge = max(talent_tree_box["x"] + talent_tree_box["width"], apex_box["x"] + apex_box["width"]) + horizontal_padding
    # Find the bottom edge of the crop box
    bottom_edge = max(talent_tree_box["y"] + talent_tree_box["height"], apex_box["y"] + apex_box["height"]) + bottom_padding

    # Ensure that the crop box never starts outside of the webpage
    top_edge = max(top_edge, 0)
    left_edge = max(left_edge, 0)

    # Take a screenshot of the full webpage directly into memory, instead of writing it to disk
    full_page_screenshot = page.screenshot(full_page = True)

    # Open the screenshot using Pillow so it can begin cropping the image
    temp_image = Image.open(io.BytesIO(full_page_screenshot))
    # Scale the crop cordinates to match the screenshots actual pixel count/size
    crop_box = (
        int(left_edge * device_scale_factor),
        int(top_edge * device_scale_factor),
        int(right_edge * device_scale_factor),
        int(bottom_edge * device_scale_factor)
    )

    # Get the width and height of the full screenshot
    image_width, image_height = temp_image.size
    # Crop the crop box so it never goes over the edges of the screenshot
    crop_box = (
        max(0, crop_box[0]),
        max(0, crop_box[1]),
        min(image_width, crop_box[2]),
        min(image_height, crop_box[3]),
    )

    # Crop the full/temporary screenshot down to just the talent tree
    cropped = temp_image.crop(crop_box)
    # Save the cropped image to disk
    cropped.save(out_path)
    # Free the screenshot from memory 
    temp_image.close()

    # Return that the screenshot has been successfully cropped
    return True