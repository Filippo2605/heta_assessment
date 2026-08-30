"""

Here I will define different tools for the agent, in order to gather information and interact with various components of the system.

I will start with three tools, one for listing layers, one for describe layers and one for sampling features.
"""

import json
from typing import Dict, Any, List
from .config import ManifestConfig
import geopandas as gpd


# -------------------------------------------------------------------


def list_layers(
        impl: ManifestConfig
    ) -> List[Dict[str, str]]:
    """
    List all layers in the given GeoPackage implementation.

    **Args**:
        impl (ManifestConfig): The manifest configuration for the GeoPackage.

    **Returns**:
        List[Dict[str, str]]: A list of dictionaries containing layer information.

    **Example**:
        [
            {
                "layer": "example_layer",
                "geometry_type": "Point"
            }
        ]
    
    """
    layers_df = gpd.list_layers(impl.geopackage)
    return layers_df.rename(columns={"name": "layer"}).to_dict(orient="records") # Rename the "name" column to "layer" for consistency


# -------------------------------------------------------------------


def describe_layer(
        impl: ManifestConfig,
        layer: str
    ) -> Dict[str, Any]:
    """
    Describe the specified layer in the given GeoPackage implementation.

    **Args**:
        impl (ManifestConfig): The manifest configuration for the GeoPackage.
        layer (str): The name of the layer to describe.

    **Returns**:
        Dict[str, Any]: A dictionary containing layer description information.

    **Example**:
        {
            "layer": "example_layer",
            "geometry_type": "Point",
            "feature_count": 100,
            "attributes": {
                "chamber_type": "str",
                "int_dim_mm": "int64",
                "cover_class": "str",
                "depth_m": "float64"
            }
        }
    
    """
    gdf = gpd.read_file(impl.geopackage, layer=layer)

    # Collect the geometry type and attributes of the layer
    geometry_type = next((t for t in gdf.geom_type.unique() if t is not None), None)  # geometry_type is unique for each layer (checked in tests.py)
    attributes = {col: str(dtype) for col, dtype in gdf.dtypes.items() if col != "geometry"}

    return {
        "layer": layer,
        "feature_count": len(gdf),
        "geometry_type": geometry_type,
        "attributes": attributes,
    }


# -------------------------------------------------------------------


def sample_features(
        impl: ManifestConfig, 
        layer: str, 
        sample_size: int = 5
    ) -> List[Dict[str, Any]]:
    """
    This function samples a specified number of features from the given layer in the GeoPackage implementation.

    **Args**:
        impl (ManifestConfig): The manifest configuration for the GeoPackage.
        layer (str): The name of the layer to sample features from.
        sample_size (int, optional): The number of features to sample. Defaults to 5.

    **Returns**:
        List[Dict[str, Any]]: A list of dictionaries containing the sampled features.

    **Example**:
        [
            {
                "length_m": 207.6,
                "config": '12x10',
                "duct_od_mm": 12,
                "material": 'HDPE'
            }
        ]
    """
    # Read and sample the features from the specified layer
    geo_df = gpd.read_file(impl.geopackage, layer=layer)
    sample = geo_df.drop(columns="geometry", errors="ignore").head(sample_size)

    # Output the sampled features as a JSON-compatible list of dictionaries
    json_output = json.loads(sample.to_json(orient="records", date_format="iso")) # We should not have dates but for consistency with potential datetime attributes I am using ISO format
    return json_output


# -------------------------------------------------------------------


def load_catalogue(
        impl: ManifestConfig
    ) -> Dict[str, Any]:
    """
    Return the implementation's catalogue, unmodified, as a dictionary.
    """

    return json.loads(impl.catalogue.read_text(encoding="utf-8"))


# -------------------------------------------------------------------
