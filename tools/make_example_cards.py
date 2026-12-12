"""The pictures of examples/README.md: one card per example, all of one size, so that the rows of the page line up.

Each card is the example's own picture, fitted into the card on white (nothing cut off). Run again after one of these
pictures changed:

    python tools/make_example_cards.py
"""

import os

from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")
SIZE = (800, 500)
MARGIN = 16

CARDS = {
    "01_direct_bond.png": "01_direct_bond/model_3d.png",
    "02_flip_chip_cupillar.png": "02_flip_chip_cupillar/model_3d.png",
    "03_two_dies.png": "03_two_dies/model_3d.png",
    "04_from_kicad.png": "04_from_kicad/images/7_model.png",
    "05_thermal.png": "05_thermal/images/7_heat_flux_y110.png",
    "06_em_split.png": "06_em_split/images/5_split.png",
}


def card (source, target):
  image = Image.open(source).convert("RGB")
  box = ImageChops.difference(image, Image.new("RGB", image.size, "white")).getbbox()
  image = image.crop(box)                                         # no white border of its own: all cards fill alike
  scale = min((SIZE[0] - 2 * MARGIN) / image.width, (SIZE[1] - 2 * MARGIN) / image.height)
  image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
  out = Image.new("RGB", SIZE, "white")
  out.paste(image, ((SIZE[0] - image.width) // 2, (SIZE[1] - image.height) // 2))
  out.save(target, optimize=True)


def main ():
  folder = os.path.join(EXAMPLES, "images")
  os.makedirs(folder, exist_ok=True)
  for name, source in CARDS.items():
    card(os.path.join(EXAMPLES, source), os.path.join(folder, name))
    print("wrote", os.path.join("examples", "images", name))


if __name__ == "__main__":
  main()
