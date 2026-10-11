# Import the required libraries
# OS is used for file reading/writing
import os
# Queue is used to queue up the loading process for the models
import queue
# RE allows for the use of regular expressions
import re
# Threading allows for model responses and the GUI app to run on seperate threads
import threading
# Any is used to tell the editor that the style dictionaries below can hold different types of values
from typing import Any

# CustomTkinter is the libarary used to create the GUI, it gives us modern looking widgets with rounded corners
import customtkinter as ctk

# PIL is used to open the talent tree screenshots, and resize them to fit the GUI
from PIL import Image

# Import function from helper scripts
from app.database import connect, get_all_classes, get_specs_for_class, get_builds_for_spec
from app.chat import ask_question_stream

# Define the project's root folder
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Define the screenshots root folder
screenshots_root = os.path.join(project_root, "data", "screenshots")

# Define the default width for images, before the reference panel reports its real width
default_screenshot_width = 500

# Define the WoW based color palette
# Dark purple for the main background
# A lighter purple for cards/panels sitting on top of it so there's still visual depth,
# Gold for headers,
# A soft cream for body text
COLOR_BG_DARK = "#2E1650"
COLOR_BG_PANEL = "#6B34A8"
# A slightly lighter version of the panel purple, for hovering over buttons and dropdown items
COLOR_PANEL_HOVER = "#8152B8"
COLOR_HEADER_GOLD = "#FFD100"
COLOR_BODY_TEXT = "#EDE3CC"
# A bright sky-blue for the player's own questions
COLOR_USER_BLUE = "#4FC3F7"
# A soft lavender for the "Thinking..." text
COLOR_MUTED_TEXT = "#B7A5D3"

# Define the font sizes
BODY_FONT_SIZE = 15
HEADER_FONT_SIZE = 18

# Define how rounded the corners are on the cards, buttons, dropdowns, and input fields
CORNER_RADIUS = 12
# Define the empty space between the edge of a build card, and the content inside of the card (screenshot, description, and import code)
CARD_PADDING = 14
# The space taken up by everything surrounding the screenshots (scrollbar, borders, and card padding)
REFERENCE_SIDE_SPACE = 75

# Default text that is shown in the dropdown menus before anything has been selected
CLASS_PLACEHOLDER = "Select a class"
SPEC_PLACEHOLDER = "Select a spec"

# Define a look for the gold buttons (Ask, and Copy Code)
BUTTON_STYLE: dict[str, Any] = dict(
    corner_radius=CORNER_RADIUS,
    fg_color=COLOR_HEADER_GOLD,
    hover_color=COLOR_BODY_TEXT,
    text_color=COLOR_BG_DARK,
    text_color_disabled=COLOR_BODY_TEXT,
)

# Define a look for the Class and Spec dropdown menus
MENU_STYLE: dict[str, Any] = dict(
    corner_radius=CORNER_RADIUS,
    fg_color=COLOR_BG_PANEL,
    button_color=COLOR_BG_PANEL,
    button_hover_color=COLOR_PANEL_HOVER,
    text_color=COLOR_BODY_TEXT,
    dropdown_fg_color=COLOR_BG_PANEL,
    dropdown_hover_color=COLOR_PANEL_HOVER,
    dropdown_text_color=COLOR_BODY_TEXT,
    dynamic_resizing=False,
    height=36,
)

# Create an app class that contains all the functionality and data for the central GUI application
class App:
    # Initialize the default values of the class
    def __init__(self, root):
        # Create the root GUI window
        self.root = root
        # Give the GUI a title
        self.root.title("WoWLLM Talent Advisor")
        # Define the dimensions of the windows (Width, Height)
        self.root.geometry("1500x850")
        # Stop the window from being shrunk so small that the layout breaks
        self.root.minsize(1000, 650)
        # Set the background of the window to the dark purple
        self.root.configure(fg_color=COLOR_BG_DARK)
        # Create the fonts used throughout the GUI, this has to happen after the window exists
        self.create_fonts()

        # Local object variables that obtains its data whenever the models finish loading
        self.embedding_model = None
        self.vector_store = None
        self.chat_chain = None

        # Create a class object to connect to the database
        self.db = connect()
        # Create an object for storing all of the class names
        self.classes_by_name = {}
        # Create an object to store all specializations based on the class name
        self.specs_by_name = {}
        # Create an object to store the class id for the selected class
        self.selected_class_id = None
        # Create an object to store the spec id for the selected specialization
        self.selected_spec_id = None
        # Create an object to store the name of the select class
        self.selected_class_name = None
        # Create an object to store the specialization name for the selected specialization
        self.selected_spec_name = None

        # Define the default width of the screenshots, and descriptions inside of the reference panel
        self.reference_canvas_width = default_screenshot_width
        self._resize_after_id = None

        # Create objects to keep track of the animated "Thinking..." indicator within the chat history
        self.thinking_active = False
        self.thinking_step = 0
        self.thinking_after_id = None

        # Create an object to start the models in the queue
        self.stream_queue = queue.Queue()

        # Create a object to build the layout structure of the GUI
        self.build_layout()
        # Create a object to build the class structure in the GUI
        self.load_classes()

    # Create a method to create the fonts used throughout the GUI
    def create_fonts(self):
        # Define the regular font used for body text
        self.body_font = ctk.CTkFont(size=BODY_FONT_SIZE)
        # Define the same font, in bold, used for button text
        self.body_bold_font = ctk.CTkFont(size=BODY_FONT_SIZE, weight="bold")
        # Define the larger bold font used for headers and titles
        self.header_font = ctk.CTkFont(size=HEADER_FONT_SIZE, weight="bold")

    # Create a method to build the overall layout of the GUI
    def build_layout(self):
        # Split the window into two columns, the reference panel on the left and the chat panel on the right
        # The uniform option forces the columns to always keep a strict 3:2 ratio, no matter how wide the inner contents are
        self.root.grid_columnconfigure(0, weight=3, uniform="panels")
        self.root.grid_columnconfigure(1, weight=2, uniform="panels")
        # The top bar stays a fixed height, and the panels underneath it take up all of the remaining space
        self.root.grid_rowconfigure(1, weight=1)

        # Create a top bar to hold the dropdown menus and the status label
        top_bar = ctk.CTkFrame(self.root, fg_color="transparent")
        # Place the top bar across the entire width of the GUI
        top_bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 8))

        # Add a text label to specify the class dropdown menu
        ctk.CTkLabel(top_bar, text="Class", font=self.header_font, text_color=COLOR_HEADER_GOLD).pack(side="left")
        # Add a dropdown menu to the GUI
        self.class_menu = ctk.CTkOptionMenu(
            top_bar, values=[CLASS_PLACEHOLDER], command=self.on_class_selected, width=210,
            font=self.body_font, dropdown_font=self.body_font, **MENU_STYLE,
        )
        # Pack the dropdown menu to the left side of the screen, and add some padding
        self.class_menu.pack(side="left", padx=(10, 24))

        # Add a text label to specify the specialization dropdown menu
        ctk.CTkLabel(top_bar, text="Spec:", font=self.header_font, text_color=COLOR_HEADER_GOLD).pack(side="left")
        # Add a dropdown menu to the GUI
        self.spec_menu = ctk.CTkOptionMenu(
            top_bar, values=[SPEC_PLACEHOLDER], command=self.on_specialization_selected, width=260,
            font=self.body_font, dropdown_font=self.body_font, **MENU_STYLE,
        )
        # Pack the dropdown menu to the left side of the screen, and add some padding
        self.spec_menu.pack(side="left", padx=(10, 24))

        # Create a label to show the current status of the models (Ready, or Loading)
        self.status_label = ctk.CTkLabel(top_bar, text="Loading models...", font=self.header_font, text_color=COLOR_HEADER_GOLD)
        # Pack the label to the right side of the screen
        self.status_label.pack(side="right")

        # Create the frame that holds the talent tree screenshots on the left side of the GUI
        reference_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        reference_frame.grid(row=1, column=0, sticky="nsew", padx=(16, 8), pady=(0, 16))
        self.build_reference_panel(reference_frame)

        # Create the frame that holds the chat history on the right side of the GUI
        chat_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        chat_frame.grid(row=1, column=1, sticky="nsew", padx=(8, 16), pady=(0, 16))
        self.build_chat_panel(chat_frame)

    # Create a method to build the reference / screenshot panel
    def build_reference_panel(self, parent):
        # Create a scrollable frame to hold the build cards
        self.reference_list = ctk.CTkScrollableFrame(
            parent, fg_color=COLOR_BG_DARK, border_color=COLOR_BG_PANEL, border_width=2, corner_radius=CORNER_RADIUS,
            scrollbar_button_color=COLOR_BG_PANEL, scrollbar_button_hover_color=COLOR_PANEL_HOVER,
        )
        # Fill the entire reference frame with the scrollable frame
        self.reference_list.pack(fill="both", expand=True)

        # Whenever the reference frame is resized, update the width of the screenshots and descriptions inside of the reference panel
        parent.bind("<Configure>", self.on_reference_panel_resize)

    # Create a method that changes the width of the screenshots based on the width of the reference panel
    def on_reference_panel_resize(self, event):
        # Divide the width of the reference panel by the Windows display scaling, so the screenshots are drawn at the correct size
        scaling = ctk.ScalingTracker.get_window_scaling(self.root)
        # Define the max width for the screenshots and descriptions inside of the reference panel
        new_width = max(300, int(event.width / scaling) - REFERENCE_SIDE_SPACE)
        # If the width already matches, then don't change anything
        if new_width == self.reference_canvas_width:
            return
        # If the width is different, set the reference width to the newly calculated width
        self.reference_canvas_width = new_width

        # Re-render, and resize the screenshots whenever the main/root window is resized
        if self.selected_spec_id is not None:
            if self._resize_after_id is not None:
                # Cancel the previous render update, so dragging the window edge only updates once the dragging stops
                self.root.after_cancel(self._resize_after_id)
            # Update the resized elements in the GUI
            self._resize_after_id = self.root.after(200, lambda: self.render_reference_panel(self.selected_spec_id))

    # Create a method for building the chat panel/history GUI element
    def build_chat_panel(self, parent):
        # The chat history takes up all of the space at the top, and the question row stays at the bottom
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        # Create the chat history box
        self.chat_output = ctk.CTkTextbox(
            parent, wrap="word", state="disabled", font=self.body_font,
            fg_color=COLOR_BG_DARK, text_color=COLOR_BODY_TEXT,
            border_color=COLOR_BG_PANEL, border_width=2, corner_radius=CORNER_RADIUS,
            scrollbar_button_color=COLOR_BG_PANEL, scrollbar_button_hover_color=COLOR_PANEL_HOVER,
            padx=10, pady=8,
        )
        # Place the chat history
        self.chat_output.grid(row=0, column=0, sticky="nsew", pady=(0, 10))

        # Create tags to let different ranges of text inside of the chat history have different colors
        self.chat_output.tag_config("user", foreground=COLOR_USER_BLUE)
        self.chat_output.tag_config("advisor", foreground=COLOR_HEADER_GOLD)
        self.chat_output.tag_config("thinking", foreground=COLOR_MUTED_TEXT)

        # Create the GUI row for the input textbox
        entry_row = ctk.CTkFrame(parent, fg_color="transparent")
        # Place the row underneath the chat history
        entry_row.grid(row=1, column=0, sticky="ew")
        # Let the question box stretch to fill the row, while the Ask button stays the same size
        entry_row.grid_columnconfigure(0, weight=1)

        # Create the actual textbox used for user input
        self.question_entry = ctk.CTkEntry(
            entry_row, height=44, font=self.body_font, corner_radius=CORNER_RADIUS, border_width=0,
            fg_color=COLOR_BG_PANEL, text_color=COLOR_BODY_TEXT,
        )
        self.question_entry.grid(row=0, column=0, sticky="ew")
        self.question_entry.bind("<Return>", lambda event: self.on_ask())

        # Create the button to send the text within the user input textbox to the LLM
        self.ask_button = ctk.CTkButton(
            entry_row, text="Ask", width=90, height=44, font=self.body_bold_font, command=self.on_ask, **BUTTON_STYLE,
        )
        self.ask_button.grid(row=0, column=1, padx=(10, 0))
        # The disable the ask button until both models have finished loading
        self.set_ask_button_enabled(False)

    # Create a method to turn the Ask button on or off, and change its color so it's obvious which state it is in
    def set_ask_button_enabled(self, enabled):
        if enabled:
            # Gold button with dark purple text to show that it is active and clickable
            self.ask_button.configure(state="normal", fg_color=COLOR_HEADER_GOLD)
        else:
            # Muted purple button, so it doesn't look clickable
            self.ask_button.configure(state="disabled", fg_color=COLOR_BG_PANEL)

    # Create a method for loading all of the class names
    def load_classes(self):
        # Create a classes variable to store all of the class names
        classes = get_all_classes(self.db)
        # Recursively look for all of the class names within the database
        self.classes_by_name = {c["name"]: c for c in classes}
        # Store all of the class names into the dropdown menu, and show the placeholder text until one is picked
        self.class_menu.configure(values=list(self.classes_by_name.keys()))
        self.class_menu.set(CLASS_PLACEHOLDER)

    # Create a method for when a class is selected in the dropdown menu
    def on_class_selected(self, class_name):
        # Get the class information for the class (Specializations for that specific class)
        self.select_class(class_name)

    # Create a method for when a specialization is selected for a class in the dropdown menu
    def on_specialization_selected(self, spec_label):
        # Ignore the placeholder text, as it can still be picked from the dropdown before a class has been chosen
        if spec_label not in self.specs_by_name:
            return
        # Get the specialization information from the class (Screenshots + Descriptions for builds)
        self.select_specialization(spec_label)

    # Create a method to automatically switch which class is showing in the dropdown, when a user enters a class name into their prompt
    def select_class(self, class_name):
        # Show the class name in the class dropdown menu
        self.class_menu.set(class_name)
        # Sort the class information based on their class name
        class_row = self.classes_by_name[class_name]
        self.selected_class_id = class_row["id"]
        self.selected_class_name = class_name

        # Find the specializations available for a specific class
        specs = get_specs_for_class(self.db, class_row["id"])
        # Get the available specializations based on the name, and role
        self.specs_by_name = {f"{s['name']} ({s['role']})": s for s in specs}
        self.spec_menu.configure(values=list(self.specs_by_name.keys()))
        self.spec_menu.set(SPEC_PLACEHOLDER)
        # Create default varaibles for holding the specialization id, and name
        self.selected_spec_id = None
        self.selected_spec_name = None
        # Ensure to clear the reference panel before switching which screenshots are currently being displayed
        self.clear_reference_panel()

    # Create a method to select a specific specialization from the dropdown menu that is available to the selected class
    def select_specialization(self, spec_label):
        # Show the specialization label in the spec dropdown menu
        self.spec_menu.set(spec_label)
        # Include the specialization name
        spec_row = self.specs_by_name[spec_label]
        # Get the specialization ID
        self.selected_spec_id = spec_row["id"]
        self.selected_spec_name = spec_row["name"]
        # Auto update which panel is being rendered based on the spec ID (This can be change automatically based on user prompt context)
        self.render_reference_panel(spec_row["id"])

    # Create a method for creating specialization labels based off from their name
    def specialization_label_for_name(self, spec_name):
        # Loop through the specializations
        for label, spec_row in self.specs_by_name.items():
            # If the row has a defined specialization name
            if spec_row["name"] == spec_name:
                # Return the updated label
                return label
        return None

    # Create a method for detecting a specialization and class based off the user's prompt question
    def detect_class_and_spec_in_question(self, question):
        # Standardize the text to be lowercase
        lowered = question.lower()

        # Create an empty variable to store a detected class name
        detected_class_name = None
        # Loop through the class name sent in the user's prompt, and match it to a class name stored in the database
        for class_name in sorted(self.classes_by_name, key=len, reverse=True):
            # Use a regex search to detect for the same class name
            if re.search(r"\b" + re.escape(class_name.lower()) + r"\b", lowered):
                # If the name matches a stored name, then update the detected class name using the Database class name value
                detected_class_name = class_name
                break

        # If there is no detected class in the user's prompt
        if detected_class_name is None:
            return None, None

        # Get the class ID based off from the class name
        class_id = self.classes_by_name[detected_class_name]["id"]
        # Get the specialization choices for a specific class, using its ID as an identifier
        specs = get_specs_for_class(self.db, class_id)

        detected_spec_name = None
        # Loop through the specialization names included in the users prompt, and match it to a class name
        for spec in specs:
            # Use a regex search to detect for the same specialization name
            if re.search(r"\b" + re.escape(spec["name"].lower()) + r"\b", lowered):
                detected_spec_name = spec["name"]
                break

        # Return the class, and specialization name
        return detected_class_name, detected_spec_name

    # Create a method to automatically select class and specialization based off from the context in user's question/prompt
    def select_class_and_spec_for_question(self, question):
        # Get the detected class, and specialization name from the user's question
        detected_class_name, detected_spec_name = self.detect_class_and_spec_in_question(question)

        # If the class name is detected in both the user's prompt and in the database
        if detected_class_name and detected_class_name != self.selected_class_name:
            # Automatically select the detected class based off from its name
            self.select_class(detected_class_name)
            # Check to see if the specialization was also included and found within the users prompt
            if detected_spec_name:
                # Update the specialization label to fit the desired specialization mentioned in the user's prompt
                spec_label = self.specialization_label_for_name(detected_spec_name)
                # If the label already exists
                if spec_label:
                    # Update the specialization label
                    self.select_specialization(spec_label)
            label = f"{detected_class_name} - {detected_spec_name}" if detected_spec_name else detected_class_name
            # Let the user know if either the class or the specialization was found, and automatically change the dropdown values to match this change
            return f"[Switched selection to {label}, based on your question]"

        # If the specialization and the class name was detected within the user's prompt
        if detected_class_name and detected_spec_name and detected_spec_name != self.selected_spec_name:
            # Update the specialization label to match the specialization mentioned in the prompt
            spec_label = self.specialization_label_for_name(detected_spec_name)
            # If a specialization label already exists
            if spec_label:
                # Update the label
                self.select_specialization(spec_label)
                # Let the user know that the class, and specialization dropdowns have been automatically updated
                return f"[Switched selection to {detected_class_name} - {detected_spec_name}, based on your question]"

        return None

    # Create a method to clear all of the screenshots from the reference panel
    def clear_reference_panel(self):
        # Loop through the children build card elements in the reference panel
        for widget in self.reference_list.winfo_children():
            # Destroy / Remove the widgets (build cards)
            widget.destroy()

    # Create a method to render the updated class or specialization changes in the reference panel
    def render_reference_panel(self, spec_id):
        self.clear_reference_panel()

        # Get the available build data for a specialization
        builds = get_builds_for_spec(self.db, spec_id)
        for build in builds:
            # Render the updated build information
            self.render_build_card(build)

    # Create a method to render the individual build cards within the reference panel
    def render_build_card(self, build):
        # Create a rounded card with a gold border within the reference list
        card = ctk.CTkFrame(
            self.reference_list, fg_color=COLOR_BG_PANEL, border_color=COLOR_HEADER_GOLD,
            border_width=2, corner_radius=CORNER_RADIUS,
        )
        card.pack(side="top", fill="x", padx=6, pady=6)

        # Give the cards a title using the hero talent name, and the content type
        title = f"{build['hero_talent_name']} - {build['content_type']}"
        # If the build is recommended
        if build["is_recommended"]:
            # Notify in the title what content type the build is recommended for
            title += "  (Recommended)"
        ctk.CTkLabel(
            card, text=title, font=self.header_font, text_color=COLOR_HEADER_GOLD, anchor="w", justify="left",
            wraplength=self.reference_canvas_width,
        ).pack(fill="x", padx=CARD_PADDING, pady=(CARD_PADDING, 6))

        # Check to get the screenshot path for the build
        if build["screenshot_path"]:
            # Update the label above the screenshot
            image_label = self.load_screenshot_label(card, build["screenshot_path"])
            if image_label:
                image_label.pack(anchor="w", padx=CARD_PADDING, pady=4)

        # Check to get the description for the build
        if build["description"]:
            # Update the label below the screenshot to include a small description of the build
            ctk.CTkLabel(
                card, text=build["description"], font=self.body_font, text_color=COLOR_BODY_TEXT, anchor="w",
                justify="left", wraplength=self.reference_canvas_width,
            ).pack(fill="x", padx=CARD_PADDING, pady=(6, 10))

        # Add a row element to the bottom of each card, so import codes can be stored under the description of each build
        code_row = ctk.CTkFrame(card, fg_color="transparent")
        code_row.pack(fill="x", padx=CARD_PADDING, pady=(0, CARD_PADDING))
        # Let the import code box stretch to fill the row, while the copy button stays the same size
        code_row.grid_columnconfigure(0, weight=1)

        # Create a text box that contains the import code for each build
        code_entry = ctk.CTkEntry(
            code_row, height=38, font=self.body_font, corner_radius=CORNER_RADIUS, border_width=0,
            fg_color=COLOR_BG_DARK, text_color=COLOR_BODY_TEXT,
        )
        code_entry.insert(0, build["import_code"])
        # Make the import code read only, so it can be selected and copied, but not accidentally edited
        code_entry.configure(state="readonly")
        code_entry.grid(row=0, column=0, sticky="ew")

        # Create a copy button to automatically cope the import code to the clipboard
        copy_button = ctk.CTkButton(
            code_row, text="Copy Code", width=110, height=38, font=self.body_bold_font,
            command=lambda code=build["import_code"]: self.copy_to_clipboard(code), **BUTTON_STYLE,
        )
        copy_button.grid(row=0, column=1, padx=(10, 0))

    # Create a method to load a screenshots label/title above each screenshot in the card
    def load_screenshot_label(self, parent, relative_path):
        # Grab the relative file path for the relative class screenshot
        full_path = os.path.join(screenshots_root, relative_path)
        # If the screenshot could not be found on the system drive
        if not os.path.exists(full_path):
            # Exit without loading the label
            return None

        # Update the display size of each screenshot to fit within the reference panel
        display_width = self.reference_canvas_width
        with Image.open(full_path) as image:
            # Keep the original proportions of the screenshot, based on the new width
            display_height = int(image.height * display_width / image.width)
            # CustomTkinter multiplies image sizes by the Windows display scaling, so resize the screenshot to the exact pixel size it will be drawn at
            scaling = ctk.ScalingTracker.get_window_scaling(self.root)
            resized = image.resize((round(display_width * scaling), round(display_height * scaling)), Image.Resampling.LANCZOS)

        # Wrap the resized screenshot in a CTkImage, which is the image type CustomTkinter widgets use
        photo = ctk.CTkImage(light_image=resized, dark_image=resized, size=(display_width, display_height))
        return ctk.CTkLabel(parent, text="", image=photo)

    # Create a method to copy text (Import Code) to the clipboard
    def copy_to_clipboard(self, text):
        # Clear the clipboard of its previous contents
        self.root.clipboard_clear()
        # Copy the new text to the clipboard
        self.root.clipboard_append(text)

    # Create a method to update the model status label
    def set_status(self, text):
        # Update the status label
        self.status_label.configure(text = text)

    # Create a method to set up and initialize the models once they are ready to use
    def set_models(self, embedding_model, vector_store, chat_chain):
        # Set the embedding model to point to the file path of the nomic embedding model
        self.embedding_model = embedding_model
        # Update the vector store with the current values in the vector store
        self.vector_store = vector_store
        # Initialize the chat chain
        self.chat_chain = chat_chain
        self.set_ask_button_enabled(True)
        # Once all models have been loaded, update the status to be ready
        self.set_status("Ready")

    # Create a method to handle questions from the user, and direct it towards the LLM
    def on_ask(self):
        # Get the question/prompt that the user entered
        question = self.question_entry.get().strip()
        # If no text was in the question, then return without sending the text to the LLM
        if not question:
            return
        # If the models are still loading, then ignore the question (pressing Enter can still reach this method while the Ask button is disabled)
        if self.chat_chain is None:
            return

        # Delete the question from the temp variable
        self.question_entry.delete(0, "end")
        # Temporarily disable the ask button, while the model is generating a response
        self.set_ask_button_enabled(False)
        switch_note = self.select_class_and_spec_for_question(question)

        # Append the user's question into the chat history textbox
        self.append_chat_text(f"\nYou: {question}\n", tag="user")
        # If the model detected a class and specialization
        if switch_note:
            # Add a note in the chat history, saying that the classes and specialization has been automatically switched in the reference panel
            self.append_chat_text(f"{switch_note}\n")
        # Add the models response into the chat history
        self.append_chat_text("Advisor: ", tag="advisor")
        # Show the "Thinking..." indicator until the first words of the answer arrive
        self.start_thinking()

        # Spin up a seperate thread from the GUI, to handle LLM responses
        thread = threading.Thread(target=self.run_question, args=(question,), daemon=True)
        thread.start()
        self.root.after(50, self.poll_stream_queue)

    # Create a method to run a user's question against the vectorized reference data
    def run_question(self, question):
        try:
            # Create a variable to store the LLM response to the question
            result = ask_question_stream(
                self.vector_store, self.embedding_model, self.chat_chain, question,
                class_name=self.selected_class_name, spec_name=self.selected_spec_name,
            )
            # For every character update to the result, stream the text directly into the chat history
            for piece in result["answer_stream"]:
                self.stream_queue.put(("piece", piece))
            # When the resonse has been completely generated, link the sources and the disclaimer at the bottom of the generated text
            self.stream_queue.put(("done", (result["sources"], result["disclaimer"])))
        except Exception as error:
            # If anything goes wrong while generating the answer, tell the GUI so it can stop the "Thinking..." indicator and turn the Ask button back on
            self.stream_queue.put(("error", str(error)))

    # Create a method to update the streamed text on the chat history GUI element
    def poll_stream_queue(self):
        try:
            while True:
                # Get the streamed text as it is generated by the LLM
                kind, payload = self.stream_queue.get_nowait()
                if kind == "piece":
                    # The first words of the answer have arrived, remove the "Thinking..." indicator as it is no longer needed
                    if payload:
                        self.stop_thinking()
                    # Append the generated text into the stream queue
                    self.append_chat_text(payload, tag="advisor")
                # If all of the text has been streamed to the chat history
                elif kind == "done":
                    self.stop_thinking()
                    sources, disclaimer = payload
                    # If a disclaimer is required
                    if disclaimer:
                        # Append the disclaimer at the end of the text stream
                        self.append_chat_text(f"\n\n({disclaimer})")
                    # When the sources are required
                    if sources:
                        # Append the source text at the end of the text stream
                        self.append_chat_text(f"\n\nSources:\n{sources}\n")
                    # Reset the button, so its active again
                    self.set_ask_button_enabled(True)
                    return
                # If something went wrong while generating the answer
                elif kind == "error":
                    self.stop_thinking()
                    # Let the user know what happened
                    self.append_chat_text(f"Something went wrong while generating an answer: {payload}\n")
                    # Reset the button, so its active again
                    self.set_ask_button_enabled(True)
                    return
        # Empty the queue
        except queue.Empty:
            pass
        self.root.after(50, self.poll_stream_queue)

    # Create a method to start the animated "Thinking..." indicator in the chat history
    def start_thinking(self):
        self.thinking_active = True
        self.thinking_step = 0
        # Add the first frame of the indicator to the end of the chat history
        self.append_chat_text("Thinking.", tag="thinking")
        # Schedule the next frame of the animation
        self.thinking_after_id = self.root.after(400, self.animate_thinking)

    # Create a method to cycle the "Thinking..." indicator between one, two, and three dots
    def animate_thinking(self):
        # If the indicator was already stopped, then don't draw another frame
        if not self.thinking_active:
            return
        self.thinking_step = (self.thinking_step + 1) % 3
        # Swap the old frame of the indicator for the next one
        self.remove_thinking_text()
        self.append_chat_text("Thinking" + "." * (self.thinking_step + 1), tag="thinking")
        # Schedule the next frame of the animation
        self.thinking_after_id = self.root.after(400, self.animate_thinking)

    # Create a method to stop the "Thinking..." indicator, and remove it from the chat history
    def stop_thinking(self):
        # If the indicator isn't showing, then there is nothing to remove
        if not self.thinking_active:
            return
        self.thinking_active = False
        # Cancel the next frame of the animation
        if self.thinking_after_id is not None:
            self.root.after_cancel(self.thinking_after_id)
            self.thinking_after_id = None
        self.remove_thinking_text()

    # Create a method to delete the text that is currently tagged as the "Thinking..." indicator
    def remove_thinking_text(self):
        # Find where the indicator currently is in the chat history
        thinking_ranges = self.chat_output.tag_ranges("thinking")
        if thinking_ranges:
            self.chat_output.configure(state="normal")
            self.chat_output.delete(thinking_ranges[0], thinking_ranges[-1])
            self.chat_output.configure(state="disabled")

    # Create a function to append the chat text for the text stream
    def append_chat_text(self, text, tag=None):
        self.chat_output.configure(state="normal")
        # Insert the text one character at a time, until the text is fully complete
        if tag:
            self.chat_output.insert("end", text, tag)
        else:
            self.chat_output.insert("end", text)
        self.chat_output.see("end")
        # Disable any changes to the chat history while text is being streamed to the UI
        self.chat_output.configure(state="disabled")
