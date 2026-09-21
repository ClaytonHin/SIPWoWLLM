# Import the required libraries
# OS is for reading/writing files
import os
# Subprocess is for running a powershell command to detect the GPU vendor
import subprocess

# Create a function to dynamically determine the recommended thread count for a users computer
def recommend_thread_count():
    # Return the total amount of CPU threads, or if it is not detected then default the thread count to 4
    return os.cpu_count() or 4

# Create a function to detect which GPU vendor a user has
def detect_gpu_vendor():
    try:
        result = subprocess.run(
            # Run a powershell script to determine which GPU vendor the user has
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"],
            capture_output = True, text = True, timeout = 10,
        )
    # If a GPU vendor was not detected
    except Exception:
        # Return that there was no GPU found
        return None

    # Compare the GPU name to Nvidida or AMD, as these are the two biggest GPU vendors
    names = result.stdout.lower()
    # If a Nvidia GPU is detected
    if "nvidia" in names:
        return "nvidia"
    # If an AMD GPU is detected
    if "amd" in names or "radeon" in names:
        return "amd"
    # If no GPU is detected
    return None