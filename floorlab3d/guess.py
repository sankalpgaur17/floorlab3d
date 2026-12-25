"""Which drawing groups hold walls, doors and windows. A guess the user confirms."""
import re
from .model import Drawing, LayerMap

def guess_layers(drawing: Drawing) -> LayerMap:
    def match(pattern):
        return [g for g in drawing.groups if re.search(pattern, g, re.I)]
    return LayerMap(match(r"wall"), match(r"door"), match(r"glaz|window|(^|[-_ ])win($|[-_ ])"))
