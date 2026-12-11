"""Download the layout of the dies: two_die_interposer/chiplets/Metal_Test.gds (35 MB)

It is IHP's file and too large for this repository. The script gets it from IHP's repository on GitHub, in the
version that this example was tested with, and checks that the file is complete.

  python examples/04_from_kicad/get_die_layout.py
"""
import hashlib
import os
import sys
import urllib.request

URL = ("https://raw.githubusercontent.com/IHP-GmbH/ADK-Tools/fba4b8fe50073c74d56624e9de9fa174805facf2/"
       "examples/two_die_interposer/chiplets/Metal_Test.gds")
SHA256 = "4ef37b3ca225e970cae34bc689552fad653d7e2fa267f6b05d876be03977ed6c"
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "two_die_interposer", "chiplets", "Metal_Test.gds")


def is_complete ():
  if not os.path.isfile(FILE):
    return False
  with open(FILE, "rb") as f:
    return hashlib.sha256(f.read()).hexdigest() == SHA256


def main ():
  if is_complete():
    print("The file is already there:", FILE)
    return
  print("Downloading 35 MB from", URL)
  os.makedirs(os.path.dirname(FILE), exist_ok=True)
  part = FILE + ".part"
  try:
    urllib.request.urlretrieve(URL, part)
  except OSError as e:
    sys.exit(f"The download failed: {e}")
  os.replace(part, FILE)
  if not is_complete():
    os.remove(FILE)
    sys.exit("The downloaded file is not the expected one. Please try again.")
  print("Saved", FILE)


if __name__ == "__main__":
  main()
