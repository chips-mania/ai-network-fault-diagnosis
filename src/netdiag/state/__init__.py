"""How the agent's observations are presented to JEV."""
from .readable import ReadableFormat
from .structured import StructuredFormat

FORMATS = {'structured': StructuredFormat, 'readable': ReadableFormat}


def make_format(name: str):
    return FORMATS[name]()
