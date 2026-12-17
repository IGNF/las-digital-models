import shutil
import tempfile
import warnings
from pathlib import Path

import hydra
from omegaconf import DictConfig
from pdaltools.add_points_in_pointcloud import add_points_from_geometry_to_las

from las_digital_models.tasks import (
    mark_points_to_use_for_digital_models_with_new_dimension,
)


def preprocess_mnx(input_las: Path, output_las: Path, config: DictConfig, skip_buffer: bool = False):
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
        io.buffer_size (float): width of the border to add to the tile (in meters)
        io.spatial_reference (str): CRS's value of the data in 'EPSG:XXXX' format
        preprocess.constraint_lines.virtual_points_classes (int):  The classification value to assign
            to those virtual points (default: 66).
        tile_geometry.tile_width (int): Width of the tile in meters (default: 1000).
        tile_geometry.tile_coord_scale (int): scale used in the filename to describe coordinates in meters
            (default: 1000).
        preprocess.mark_points.reset_tags (bool): If set, reset tags at the beginning of the process (default: False).
    """

    # If no GeoJSON input is provided, we cannot add or mark points
    with tempfile.TemporaryDirectory(prefix="tmp_digital_models", dir=".") as tmpdir:
        temporary_dir = Path(tmpdir)
        tmp_las = temporary_dir / Path(input_las).name
        if config.io.constraint_lines_geometry:
            mark_points_input_path = tmp_las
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
            if config.io.constraint_lines_geometry and (
                config.preprocess.constraint_lines.virtual_points_classes != 66
            ):
                raise NotImplementedError(
                    "Unhandled case: Virtual point added from geometry have class "
                    + str(config.preprocess.constraint_lines.virtual_points_classes)
                    + "(from config) != 66, but the point marking script only handles virtual points with class 66. "
                    + "Ask the developer team if needed"
                )
            if config.io.constraint_lines_geometry and not skip_buffer:
                warnings.warn(
                    "Points marking is applied on a temporary file which is not the original file, "
                    "neighors won't be seen during buffer computation"
                )
            mark_points_to_use_for_digital_models_with_new_dimension.main(
                mark_points_input_path,
                output_las,
                config.preprocess.mark_points.dsm_dimension,
                config.preprocess.mark_points.dtm_dimension,
                config.preprocess.mark_points.keep_temporary_dims,
                skip_buffer=skip_buffer,
                buffer_width=config.io.buffer_size,
                spatial_ref=config.io.spatial_reference,
                tile_width=config.tile_geometry.tile_width,
                tile_coord_scale=config.tile_geometry.tile_coord_scale,
                reset_tags=config.preprocess.mark_points.reset_tags,
            )

        else:
            shutil.copy2(mark_points_input_path, output_las)


@hydra.main(config_path="../configs/", config_name="config.yaml", version_base="1.2")
def main(config: DictConfig):
    input_las = Path(config.io.input_dir) / config.io.input_filename
    output_las = Path(config.io.preprocessed_las_dir) / config.io.input_filename
    output_las.parent.mkdir(exist_ok=True, parents=True)
    preprocess_mnx(input_las, output_las, config)


if __name__ == "__main__":
    main()
