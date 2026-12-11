#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################
# Find KLayout on this computer.

import ctypes
import os
import shutil
import sys

# where its installers put it
_PLACES = {"win32": [os.path.join(os.environ.get(v, ""), "KLayout", "klayout_app.exe")
                     for v in ("ProgramFiles", "ProgramFiles(x86)", "APPDATA")],
           "darwin": ["/Applications/klayout.app/Contents/MacOS/klayout",
                      "/Applications/KLayout/klayout.app/Contents/MacOS/klayout"]}


def _opens_gds ():
  """The program that Windows opens GDS files with, or \"\""""
  try:
    text, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
    failed = ctypes.windll.shlwapi.AssocQueryStringW(0, 2, ".gds", None, text, ctypes.byref(size))
    return "" if failed else text.value
  except (AttributeError, OSError):      # not Windows
    return ""


def find (chosen=""):
  """
  Args:
      chosen (string): the program that the user has chosen before, or ""
  Returns:
      string: the path of the KLayout program, or ""
  """
  found = [chosen, os.environ.get("KLAYOUT", ""), shutil.which("klayout"), shutil.which("klayout_app"), _opens_gds()]
  for path in found + _PLACES.get(sys.platform, []):
    if path and os.path.isfile(path) and (path == chosen or "klayout" in os.path.basename(path).lower()):
      return path
  return ""
