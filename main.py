"""Astral Age Sprint — entry program.

Copies the pre-made still sheet (keyframes.jpg, built from video.mp4 with
the exact commands in the competition rules) to /output/entry.png and
prints that path. Standard library only.
"""

import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")

shutil.copyfile(os.path.join(HERE, "keyframes.jpg"), OUT)
print(OUT)
