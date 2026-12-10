# Standard library imports
from typing import List, Optional
from pathlib import Path
from dataclasses import dataclass

# Project-local imports
from cli.models.task_definition.fields.property import Property

@dataclass
class TaskDefinition:
    """
        Represents the definition of a task
    """

    file_name: str
    path_to_definition: Path
    input_file: Path
    properties: List[Property]

    def __init__(self, file_name:str, path_to_definition: Path, input_file:Path, properties: List[Property]):
        self.file_name = file_name
        self.path_to_definition = path_to_definition
        self.input_file = input_file
        self.properties = [
            p if isinstance(p, Property) else Property(**p)
            for p in properties
        ]

    def inputs(self) -> list[str]:
        """
            The input files and directories of the task (saved as one string, separated by spaces)
        """

        return str(self.input_file).split()

    def property_names(self) -> list[str]:
        """
            The names of the properties of the task: the names of their property files, without extension
        """

        return [prop.name() for prop in self.properties]

    def expected(self, name: str) -> Optional[bool]:
        """
            The expected verdict of the property with the given name, or None if the task does not have it
        """

        for prop in self.properties:
            if prop.name() == name:
                return prop.expected_verdict
        return None

    def property_file(self, name: str) -> Optional[str]:
        """
            The property file of the property with the given name (an absolute path), or None if the task does not
            have it
        """

        for prop in self.properties:
            if prop.name() == name:
                return str((Path(self.path_to_definition).parent / prop.property_file).resolve())
        return None
