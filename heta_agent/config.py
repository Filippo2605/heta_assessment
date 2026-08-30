from pydantic import BaseModel
from typing import Literal, Dict
from pathlib import Path
import json 
import os


# -----------------------------------------------------------------


class ManifestConfig(BaseModel):
    """
    Manifest configuration for a specific implementation from the manifest.json file.
    **Args**
        name: Name of the implementation.
        geopackage: Path to the geopackage file.
        catalogue: Path to the task catalogue JSON file.
        crs: Coordinate reference system.
        layer_count: Number of layers in the geopackage.
        split: Data split, either "dev" or "blind".
    """
    name: str
    geopackage: Path
    catalogue: Path
    crs: str
    layer_count: int
    split: Literal["dev", "blind"] # Could also be a simple str type


# -----------------------------------------------------------------


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# -----------------------------------------------------------------


def load_manifest(
        root_dir: Path = Path(ROOT)
    ) -> Dict[str, ManifestConfig]:
    
    """
    Function to load the manifest.json file and parse it into a dictionary of ManifestConfig objects.
    **Args**
        root_dir: Root directory where the manifest.json file is located.

    **Returns**
        Dictionary mapping implementation names to ManifestConfig objects.
    """

    file_path: Path = root_dir / "manifest.json"

    if not file_path.exists():
        raise FileNotFoundError(f"Manifest file not found at {file_path}")

    with open(file_path, encoding="utf-8") as f:
        json_file = json.load(f)

    return {
        name: ManifestConfig(
            name=name,
            geopackage=root_dir / Path(config["geopackage"]), # NOTE: I might want to add a validator here to check if the file exists
            catalogue=root_dir / Path(config["catalogue"]),
            crs=config["crs"],
            layer_count=config["layer_count"],
            split=config["split"]
        )
        for name, config in json_file.items()
    }

