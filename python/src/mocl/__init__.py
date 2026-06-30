"""Python module which parses and emits MOCL.

Released under MIT License
"""

from mocl import encoder
from mocl import decoder

MOCLDecodeError = decoder.MOCLDecodeError
MOCLResolveError = decoder.MOCLResolveError

load = decoder.load
loads = decoder.loads
