import os
import sys
import urllib.request
import py7zr

URL = "https://github.com/FreeCAD/FreeCAD/releases/download/1.1.3/FreeCAD_1.1.3-Windows-x86_64-py311.7z"
DEST_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "FreeCAD")
ARCHIVE_PATH = os.path.join(os.environ.get("TEMP", ""), "FreeCAD.7z")

def main():
    print(f"Downloading FreeCAD from {URL}...")
    try:
        urllib.request.urlretrieve(URL, ARCHIVE_PATH)
        print("Download complete.")
    except Exception as e:
        print(f"Download failed: {e}")
        return

    print(f"Extracting to {DEST_DIR}...")
    os.makedirs(DEST_DIR, exist_ok=True)
    try:
        with py7zr.SevenZipFile(ARCHIVE_PATH, mode='r') as z:
            z.extractall(path=DEST_DIR)
        print("Extraction complete.")
    except Exception as e:
        print(f"Extraction failed: {e}")
        return

    # FreeCAD .7z might extract into a subfolder like "FreeCAD_1.1.3-Windows-x86_64-py311".
    # Let's find the 'bin' folder to verify.
    bin_path = None
    for root, dirs, files in os.walk(DEST_DIR):
        if "FreeCAD.exe" in files:
            bin_path = root
            break
            
    if bin_path:
        print(f"FreeCAD installed successfully at: {bin_path}")
    else:
        print("Warning: Could not find FreeCAD.exe in extracted files.")

if __name__ == "__main__":
    main()
