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
#
# The window of chiplet_xml_composer (command chiplet_xml_composer_gui). It needs PySide6 and
# setupEM: pip install "chiplet-xml-composer[gui]"

import argparse
import sys

from .._version import __version__


def main (argv=None):
  parser = argparse.ArgumentParser(prog="chiplet_xml_composer_gui",
                                   description="Combine the stackups of an interposer and the dies on it.")
  parser.add_argument("file", nargs="?", help=".chiplet file to open")
  parser.add_argument("--version", action="version", version=f"chiplet_xml_composer {__version__}")
  args = parser.parse_args(argv)
  try:
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication, QStyleFactory
  except ImportError:
    print('chiplet_xml_composer_gui needs PySide6: pip install "chiplet-xml-composer[gui]"')
    return 1
  app = QApplication.instance() or QApplication(sys.argv[:1])
  try:      # the pictures are drawn on white
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
  except AttributeError:
    pass    # PySide6 before 6.8
  app.setStyle(QStyleFactory.create("Fusion"))
  from .main_window import MainWindow
  window = MainWindow(QSettings("chiplet_xml_composer", "gui"))
  if args.file:
    window.open_file(args.file)
  window.show()
  return app.exec()
