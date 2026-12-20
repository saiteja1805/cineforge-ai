from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GeneratedImage:
    file_path: str
    provider: str
    mime_type: str = "image/png"


class ImageProvider(ABC):

    @abstractmethod
    def generate(
        self,
        prompt: str,
        output_path: Path,
        aspect_ratio: str = "3:2",
    ) -> GeneratedImage:
        """Generate an image and save it to output_path."""
        raise NotImplementedError