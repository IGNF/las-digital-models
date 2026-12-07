import shutil
import tempfile
from pathlib import Path

import hydra
from omegaconf import DictConfig
from pdaltools.add_points_in_pointcloud import add_points_from_geometry_to_las

from las_digital_models.tasks import (
    mark_points_to_use_for_digital_models_with_new_dimension,
)


@hydra.main(config_path="../configs/", config_name="config.yaml", version_base="1.2")
def preprocess_mnx(config: DictConfig):
    """Launch preprocessing before calculating MNX
    Used parameters from config folder:
        io.input_dir / io.input_filename (str): Path to the input LIDAR `.las/.laz` file.
        io.constraint_lines_geometry (str): Path to the input GeoJSON file with 3D points (if None or "",
            only points marking is enabled)
        preprocess.constraint_lines.spacing (float): spacing between points generated along the geometry if it
            contains lines. in meters (default. 25 cm)
        preprocess.constraint_lines.altitude_column (str): altitude column name from input geometry
            (use point.z if altitude_column is empty)
        io.preprocessed_las_dir (str): Path to save the updated LIDAR file (LAS/LAZ format).
        preprocess.mark_points.dsm_dimension (str): Dimension name for the output DSM marker
        preprocess.mark_points.dtm_dimension (str): Dimension name for the output DTM marker
        preprocess.output_dsm (str): output dsm tiff file
        preprocess.output_dtm (str): output dtm tiff file
        preprocess.mark_points.keep_temporary_dims (bool): If set, do not delete temporary dimensions
        buffer.size (float): width of the border to add to the tile (in meters)
        io.spatial_reference (str): CRS's value of the data in 'EPSG:XXXX' format
        preprocess.constraint_lines.virtual_points_classes (int):  The classification value to assign
            to those virtual points (default: 66).
        tile_geometry.tile_width (int): Width of the tile in meters (default: 1000).
        tile_geometry.tile_coord_scale (int): scale used in the filename to describe coordinates in meters
            (default: 1000).
        preprocess.mark_points.reset_tags (bool): If set, reset tags at the beginning of the process (default: False).
    """

    # If no GeoJSON input is provided, we cannot add or mark points
    input_las = Path(config.io.input_dir) / config.io.input_filename
    with tempfile.NamedTemporaryFile(
        prefix=Path(input_las).stem, suffix="_intermediate.laz", dir=".", delete_on_close=False
    ) as tmp_las:
        if config.io.constraint_lines_geometry:
            mark_points_input_path = tmp_las.name

            add_points_from_geometry_to_las(
                config.io.constraint_lines_geometry,
                input_las,
                mark_points_input_path,
                config.preprocess.constraint_lines.virtual_points_classes,
                config.io.spatial_reference,
                config.tile_geometry.tile_width,
                config.preprocess.constraint_lines.spacing,
                config.preprocess.constraint_lines.altitude_column,
            )
        else:
            print("No GeoJSON input provided. Skip adding points.")
            mark_points_input_path = input_las

        if config.preprocess.mark_points.apply:
            mark_points_to_use_for_digital_models_with_new_dimension.main(
                mark_points_input_path,
                Path(config.io.preprocessed_las_dir) / config.io.input_filename,
                config.preprocess.mark_points.dsm_dimension,
                config.preprocess.mark_points.dtm_dimension,
                config.preprocess.mark_points.keep_temporary_dims,
                skip_buffer=not (bool(config.buffer.size)),
                buffer_width=config.buffer.size,
                spatial_ref=config.io.spatial_reference,
                tile_width=config.tile_geometry.tile_width,
                tile_coord_scale=config.tile_geometry.tile_coord_scale,
                reset_tags=config.preprocess.mark_points.reset_tags,
            )
        else:
            shutil.copy2(mark_points_input_path, Path(config.io.preprocessed_las_dir) / config.io.input_filename)


if __name__ == "__main__":
    preprocess_mnx()
