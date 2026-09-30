# Import the required libraries
# OS is used for file reading/writing
import os
# Queue is used to queue up the loading process for the models
import queue
# RE allows for the use of regular expressions
import re
# Threading allows for model responses and the GUI app to run on seperate threads
import threading
# Tkinter is the libarary used to create the GUI
import tkinter as tk
from tkinter import ttk

# PIL is used to grab the talent tree image, and crop it to fit the GUI
from PIL import Image, ImageTk

# Import function from helper scripts
from app.database import connect, get_all_classes, get_specs_for_class, get_builds_for_spec
from app.chat import ask_question_stream

# Define the project's root folder
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Define the screenshots root folder
screenshots_root = os.path.join(project_root, "data", "screenshots")

# Define the default width for images, before the canvas automatically resizes it
default_screenshot_width = 500

# Define the WoW based color palette 
# dark purple for the main background
# a lighter purple for cards/panels sitting on top of it so there's still visual depth,
# gold for headers,
# A soft cream for body text
COLOR_BG_DARK = "#2E1650"
COLOR_BG_PANEL = "#6B34A8"
COLOR_HEADER_GOLD = "#FFD100"
COLOR_BODY_TEXT = "#EDE3CC"
# A bright sky-blue for the player's own chat lines - high contrast against the dark purple
COLOR_USER_BLUE = "#4FC3F7"

# Font sizes 
FONT_FAMILY = ""
BODY_FONT_SIZE = 11
HEADER_FONT_SIZE = 13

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
        # Apply the WoW-inspired color palette and larger fonts to every widget in the window
        self.apply_theme()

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

        # Create an object to store the screenshot image names for all screenshots
        self.screenshot_images = []

        # Define the default width of the GUI
        self.reference_canvas_width = default_screenshot_width
        self._resize_after_id = None

        # Create an object to start the models in the queue
        self.stream_queue = queue.Queue()

        # Create a object to build the layout structure of the GUI
        self.build_layout()
        # Create a object to build the class structure in the GUI
        self.load_classes()

    # Create a method to apply the color palette and font sizes to every ttk widget style used in the app
    def apply_theme(self):
        self.root.configure(background=COLOR_BG_DARK)

        body_font = (FONT_FAMILY, BODY_FONT_SIZE)
        header_font = (FONT_FAMILY, HEADER_FONT_SIZE, "bold")

        style = ttk.Style(self.root)
        style.theme_use("clam")

        # Base style every other widget style inherits from, unless overridden below
        style.configure(".", background=COLOR_BG_DARK, foreground=COLOR_BODY_TEXT, font=body_font)

        style.configure("TFrame", background=COLOR_BG_DARK)
        style.configure("TPanedwindow", background=COLOR_BG_DARK)
        style.configure("TLabel", background=COLOR_BG_DARK, foreground=COLOR_BODY_TEXT, font=body_font)
        # Used for the Class/Spec labels and the model status label in the top bar
        style.configure("Header.TLabel", background=COLOR_BG_DARK, foreground=COLOR_HEADER_GOLD, font=header_font)

        # Used for each build card - a lighter purple panel sitting on top of the dark background,
        # with a thin gold border to match the "gold border on header/title elements" look
        style.configure("Card.TFrame", background=COLOR_BG_PANEL, bordercolor=COLOR_HEADER_GOLD, borderwidth=1, relief="solid")
        # Same panel color but no border, for containers nested inside a card that shouldn't get
        # their own separate gold outline (e.g. the import-code row)
        style.configure("CardInner.TFrame", background=COLOR_BG_PANEL)
        style.configure("CardTitle.TLabel", background=COLOR_BG_PANEL, foreground=COLOR_HEADER_GOLD, font=header_font)
        style.configure("CardBody.TLabel", background=COLOR_BG_PANEL, foreground=COLOR_BODY_TEXT, font=body_font)

        # Gold buttons with dark purple text, per the chosen palette
        style.configure("TButton", background=COLOR_HEADER_GOLD, foreground=COLOR_BG_DARK, font=(FONT_FAMILY, BODY_FONT_SIZE, "bold"))
        style.map("TButton",
                  background=[("disabled", COLOR_BG_PANEL), ("active", COLOR_BODY_TEXT)],
                  foreground=[("disabled", COLOR_BODY_TEXT), ("active", COLOR_BG_DARK)])

        # Entry fields (question box, import code box) use the lighter purple so they read as distinct input areas against the dark background
        style.configure("TEntry", fieldbackground=COLOR_BG_PANEL, foreground=COLOR_BODY_TEXT,
                         insertcolor=COLOR_BODY_TEXT, font=body_font)
        style.map("TEntry", fieldbackground=[("readonly", COLOR_BG_PANEL)], foreground=[("readonly", COLOR_BODY_TEXT)])

        style.configure("TCombobox", fieldbackground=COLOR_BG_PANEL, background=COLOR_BG_PANEL,
                         foreground=COLOR_BODY_TEXT, arrowcolor=COLOR_BODY_TEXT, font=body_font)
        style.map("TCombobox", fieldbackground=[("readonly", COLOR_BG_PANEL)], foreground=[("readonly", COLOR_BODY_TEXT)])

        style.configure("TScrollbar", background=COLOR_BG_PANEL, troughcolor=COLOR_BG_DARK, arrowcolor=COLOR_BODY_TEXT)

        # The Combobox dropdown list is a plain Listbox under the hood, not a ttk widget, so it has to be themed separately via option_add
        self.root.option_add("*TCombobox*Listbox.background", COLOR_BG_PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", COLOR_BODY_TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", COLOR_HEADER_GOLD)
        self.root.option_add("*TCombobox*Listbox.selectForeground", COLOR_BG_DARK)
        self.root.option_add("*TCombobox*Listbox.font", body_font)

    # Create a method to build the overall layout of the GUI
    def build_layout(self):
        # Create a top padding bar, to push the GUI elements down
        top_bar = ttk.Frame(self.root, padding = 8)
        # Pack the top bar to fit the entire width of the GUI
        top_bar.pack(side = "top", fill = "x")

        # Add a text label to specify the class dropdown menu
        ttk.Label(top_bar, text = "Class", style="Header.TLabel").pack(side = "left")
        # Add a dropdown box to the GUI
        self.class_combo = ttk.Combobox(top_bar, state = "readonly", width = 20)
        # Pack the dropdown box to the left side of the screen, and add some padding
        self.class_combo.pack(side = "left", padx = (4, 16))
        self.class_combo.bind("<<ComboboxSelected>>", self.on_class_selected)

        # Add a text label to specify the specialization dropdown menu
        ttk.Label(top_bar, text="Spec:", style="Header.TLabel").pack(side="left")
        # Add a dropdown box to the GUI
        self.spec_combo = ttk.Combobox(top_bar, state="readonly", width=24)
        # Pack the dropdown box to the left side of the screen, and add some padding
        self.spec_combo.pack(side="left", padx=(4, 16))
        self.spec_combo.bind("<<ComboboxSelected>>", self.on_specialization_selected)

        # Create a label to show the current status of the models (Ready, or Loading)
        self.status_label = ttk.Label(top_bar, text="Loading models...", style="Header.TLabel")
        # Pack the label to the right side of the screen
        self.status_label.pack(side="right")

        # Create the main talent tree screenshot window
        main_pane = ttk.PanedWindow(self.root, orient="horizontal")
        # Pack the main frame to the top element, and fill as much space as possible
        main_pane.pack(side="top", fill="both", expand=True)
        reference_frame = ttk.Frame(main_pane)

        # Add the reference frame / screenshot window to the GUI
        main_pane.add(reference_frame, weight=3)
        self.build_reference_panel(reference_frame)

        # Create the frame/window for the chat history
        chat_frame = ttk.Frame(main_pane)
        # Add the frame to the main/root GUI window
        main_pane.add(chat_frame, weight=2)
        self.build_chat_panel(chat_frame)

    # Create a method to build the reference / screenshot panel 
    def build_reference_panel(self, parent):
        # Define the canvas of the screenshot panel
        canvas = tk.Canvas(parent, highlightthickness=0, background=COLOR_BG_DARK)
        # Add a scrollbar to the side of the Screenshot panel
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        self.reference_list = ttk.Frame(canvas)

        # Create an id for the reference window
        window_id = canvas.create_window((0, 0), window=self.reference_list, anchor="nw")

        # Bind the references window to resize whenever the root window is changed
        self.reference_list.bind(
            "<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        # Bind the canvas to resize whenever the root window is changed
        canvas.bind("<Configure>", lambda event: self.on_reference_canvas_resize(canvas, window_id, event))
        # Scroll the canvas down when the scrollbar is moved
        canvas.configure(yscrollcommand=scrollbar.set)

        # Pack the canvas on the left hand size of the window
        canvas.pack(side="left", fill="both", expand=True)
        # Pack the scrollbar to add a little padding between the references GUI element, and the chat history
        scrollbar.pack(side="right", fill="y")

    # Create a method that changes the canvas item size based on the root window resolution
    def on_reference_canvas_resize(self, canvas, window_id, event):
        # Configure each canvas item using the window_id to reset the default width
        canvas.itemconfigure(window_id, width=event.width)

        # Define the max width for each canvas object inside of the root window
        new_width = max(300, event.width - 24)
        # If the width already matches, then don't change anything
        if new_width == self.reference_canvas_width:
            return
        # If the width is different, set the canvas object width to the newly calculated width
        self.reference_canvas_width = new_width

        # Re-render, and resizes screenshots whenever the root window is resized
        if self.selected_spec_id is not None:
            if self._resize_after_id is not None:
                # Resize the GUI elements based on their ID
                self.root.after_cancel(self._resize_after_id)
            # Update the resized elements in the GUI
            self._resize_after_id = self.root.after(200, lambda: self.render_reference_panel(self.selected_spec_id))

    # Create a method for building the chat panel/history GUI element
    def build_chat_panel(self, parent):
        # Create the chat history box
        self.chat_output = tk.Text(
            parent, wrap="word", state="disabled",
            background=COLOR_BG_DARK, foreground=COLOR_BODY_TEXT, insertbackground=COLOR_BODY_TEXT,
            font=(FONT_FAMILY, BODY_FONT_SIZE), relief="flat", padx=4, pady=4,
        )
        # Pack the chat history
        self.chat_output.pack(side="top", fill="both", expand=True, padx=8, pady=8)

        # Tags let different ranges of text inside the same Text widget get their own color -
        # "user" for the player's own question lines, "advisor" for the model's response lines
        self.chat_output.tag_configure("user", foreground=COLOR_USER_BLUE)
        self.chat_output.tag_configure("advisor", foreground=COLOR_HEADER_GOLD)

        # Create the GUI row for the input textbox
        entry_row = ttk.Frame(parent)
        # Pack the row to visually seperate user input from chat history
        entry_row.pack(side="bottom", fill="x", padx=8, pady=(0, 8))

        # Create the actual textbox used for user input
        self.question_entry = ttk.Entry(entry_row)
        self.question_entry.pack(side="left", fill="x", expand=True)
        self.question_entry.bind("<Return>", lambda event: self.on_ask())

        # Create the button to send the text within the user input textbox to the LLM
        self.ask_button = ttk.Button(entry_row, text="Ask", command=self.on_ask, state="disabled")
        self.ask_button.pack(side="left", padx=(8, 0))

    # Create a method for loading all of the class names
    def load_classes(self):
        # Create a classes variable to store all of the class names
        classes = get_all_classes(self.db)
        # Recursively look for all of the class names within the database
        self.classes_by_name = {c["name"]: c for c in classes}
        # Store all of the class names into a list, using a key or ID to identify between each class
        self.class_combo["values"] = list(self.classes_by_name.keys())

    # Create a method for when a class is selected in the dropdown box
    def on_class_selected(self, event):
        # Get the class combo information for the class (Specializations for that specific class)
        self.select_class(self.class_combo.get())

    # Create a method for when a specialization is selected for a class in the dropdown box
    def on_specialization_selected(self, event):
        # Get the specialization combo information from the class (Screenshots + Descriptions for builds)
        self.select_specialization(self.spec_combo.get())

    # Create a method to automatically switch which class is showing in the dropdown, when a user enters a class name into their prompt
    def select_class(self, class_name):
        # Create the class combo by adding the class name
        self.class_combo.set(class_name)
        # Sort the class information based on their class name
        class_row = self.classes_by_name[class_name]
        self.selected_class_id = class_row["id"]
        self.selected_class_name = class_name

        # Find the specializations available for a specific class
        specs = get_specs_for_class(self.db, class_row["id"])
        # Get the available specializations based on the name, and role
        self.specs_by_name = {f"{s['name']} ({s['role']})": s for s in specs}
        self.spec_combo["values"] = list(self.specs_by_name.keys())
        self.spec_combo.set("")
        # Create default varaibles for holding the specialization id, and name
        self.selected_spec_id = None
        self.selected_spec_name = None
        # Ensure to clear the reference panel before switching which screenshots are currently being displayed
        self.clear_reference_panel()

    # Create a method to select a specific specialization from the dropdown box that is available to the selected class
    def select_specialization(self, spec_label):
        # Add the specialization label to the spec_combo data
        self.spec_combo.set(spec_label)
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

    # Create a method to clear the screenshots from the reference panel
    def clear_reference_panel(self):
        # Loop through the children (Screenshot) elements of the reference panel
        for widget in self.reference_list.winfo_children():
            # Destroy / Remove the widgets (Screenshots)
            widget.destroy()
        # Empty the screenshot images list
        self.screenshot_images = []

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
        # Create a card element within the reference frame
        card = ttk.Frame(self.reference_list, padding=8, style="Card.TFrame")
        card.pack(side="top", fill="x", padx=4, pady=4)

        # Give the cards a title using the hero talent name, and the content type
        title = f"{build['hero_talent_name']} - {build['content_type']}"
        # If the build is recommended
        if build["is_recommended"]:
            # Notify in the title what content type the build is recommended for
            title += "  (Recommended)"
        ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor="w")

        # Check to get the screenshot path for the build
        if build["screenshot_path"]:
            # Update the label above the screenshot
            image_label = self.load_screenshot_label(card, build["screenshot_path"])
            if image_label:
                image_label.pack(anchor="w", pady=4)

        # Check to get the description for the build
        if build["description"]:
            # Update the label below the screenshot to include a small description of the build
            ttk.Label(
                card, text=build["description"], wraplength=self.reference_canvas_width, justify="left",
                style="CardBody.TLabel",
            ).pack(anchor="w", pady=(0, 4))

        # Add a row element to the bottom of each card, so import codes can be stored under the description of each build
        code_row = ttk.Frame(card, style="CardInner.TFrame")
        code_row.pack(side="top", fill="x")

        # Create a text box that contains the import code for each build
        code_entry = ttk.Entry(code_row)
        code_entry.insert(0, build["import_code"])
        code_entry.configure(state="readonly")
        code_entry.pack(side="left", fill="x", expand=True)

        # Create a copy button to automatically cope the import code to the clipboard
        copy_button = ttk.Button(
            code_row, text="Copy Code",
            command=lambda code=build["import_code"]: self.copy_to_clipboard(code),
        )
        copy_button.pack(side="left", padx=(4, 0))

    # Create a method to load a screenshots label/title above each screenshot in the card
    def load_screenshot_label(self, parent, relative_path):
        # Grab the relative file path for the relative class screenshot
        full_path = os.path.join(screenshots_root, relative_path)
        # If the screenshot could not be found on the system drive
        if not os.path.exists(full_path):
            # Exit without loading the label
            return None

        # Assign the talent tree image to a temp variable
        image = Image.open(full_path)
        # Update the display width of each screenshot to fit within the canvas
        display_width = self.reference_canvas_width
        # Update the scale based on the width of the entire frame divided by the width of the screenshot
        scale = display_width / image.width
        resized = image.resize((display_width, int(image.height * scale)))
        # Assign the resized screenshot to another temp variable
        photo = ImageTk.PhotoImage(resized)

        # Append the resized image to the screenshot_images list
        self.screenshot_images.append(photo)
        return ttk.Label(parent, image=photo)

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
        self.ask_button.configure(state="normal")
        # Once all models have been loaded, update the status to be ready
        self.set_status("Ready")

    # Create a method to handle questions from the user, and direct it towards the LLM
    def on_ask(self):
        # Get the question/prompt that the user entered
        question = self.question_entry.get().strip()
        # If no text was in the question, then return without sending the text to the LLM
        if not question:
            return

        # Delete the question from the temp variable
        self.question_entry.delete(0, "end")
        # Temporarily disable the ask button, while the model is generating a response
        self.ask_button.configure(state="disabled")
        switch_note = self.select_class_and_spec_for_question(question)

        # Append the user's question into the chat history textbox
        self.append_chat_text(f"\nYou: {question}\n", tag="user")
        # If the model detected a class and specialization
        if switch_note:
            # Add a note in the chat history, saying that the classes and specialization has been automatically switched in the reference panel
            self.append_chat_text(f"{switch_note}\n")
        # Add the models response into the chat history
        self.append_chat_text("Advisor: ", tag="advisor")

        # Spin up a seperate thread from the GUI, to handle LLM responses
        thread = threading.Thread(target=self.run_question, args=(question,), daemon=True)
        thread.start()
        self.root.after(50, self.poll_stream_queue)

    # Create a method to run a user's question against the vectorized reference data
    def run_question(self, question):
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

    # Create a method to update the streamed text on the chat history GUI element
    def poll_stream_queue(self):
        try:
            while True:
                # Get the streamed text as it is generated by the LLM
                kind, payload = self.stream_queue.get_nowait()
                if kind == "piece":
                    # Append the generated text into the stream queue
                    self.append_chat_text(payload, tag="advisor")
                # If all of the text has been streamed to the chat history
                elif kind == "done":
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
                    self.ask_button.configure(state="normal")
                    return
        # Empty the queue
        except queue.Empty:
            pass
        self.root.after(50, self.poll_stream_queue)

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