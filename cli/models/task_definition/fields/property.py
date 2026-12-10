# Standard library imports
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Property:
    """
        Represents a single 'properties' field of a task definition
        E.g.:
        properties:
            - property_file: ../properties/valid-assert.prp
              expected_verdict: false
    """

    property_file: str
    expected_verdict: bool

    def __init__(self, property_file: str, expected_verdict: bool):
        self.property_file = property_file
        self.expected_verdict = expected_verdict

    def name(self) -> str:
        """
            The name of the property: the name of its property file, without extension (e.g. valid-assert)
        """

        return Path(self.property_file).stem
