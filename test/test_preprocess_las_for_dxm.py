import tempfile
from pathlib import Path

import numpy as np
import pdal
import pytest
from hydra import compose, initialize
from pdaltools.las_info import las_info_metadata

from las_digital_models.preprocess_las_for_dxm import preprocess_mnx


@pytest.mark.parametrize(
    "ini_las, ini_geojson, spacing, altitude_column, skip_buffer, nb_points_added",
    [
        (
            # File that does not have points with class 66 yet
            "test/data/test_data_77055_627760_LA93_IGN69.laz",
            "test/data/constraint_lines/points_3d/Points_virtuels_77055_627760.geojson",
            0,
            "RecupZ",
            False,
            3,
        ),
        (
            "test/data/test_data_77055_627760_LA93_IGN69.laz",
            "",  # No geojson
            0,
            "",
            False,
            0,
        ),
        (
            # Geojson that don't have points inside the las tile area
            "test/data/test_data_77055_627755_LA93_IGN69.laz",
            "test/data/constraint_lines/points_3d/Points_virtuels_77055_627760.geojson",
            0,
            "RecupZ",
            False,
            0,
        ),
        (
            # Filename that does not contain coordinates should work if skip_buffer=True
            "test/data/mark_points/input/crop_1.laz",
            "test/data/constraint_lines/points_3d/points_virtuels.geojson",
            0,
            "RecupZ",
            True,
            0,
        ),
        (
            # input geometry with 2d lines
            "test/data/test_data_77055_627760_LA93_IGN69.laz",
            "test/data/constraint_lines/lines_3d/Points_virtuels_lines_2d_77055_627760.geojson",
            1,
            "RecupZ",
            False,
            53,
        ),
        (
            # input geometry with 3d lines
            "test/data/test_data_77055_627760_LA93_IGN69.laz",
            "test/data/constraint_lines/lines_3d/Points_virtuels_lines_3d_77055_627760.geojson",
            1,
            "",
            False,
            53,
        ),
        (
            # laz with extra dimensions
            "test/data/las_with_extra_dims/test_data_77055_627760_LA93_IGN69_extra_dims.laz",
            "test/data/constraint_lines/points_3d/Points_virtuels_77055_627760.geojson",
            0,
            "RecupZ",
            False,
            3,
        ),
    ],
)
def test_preprocess_mnx(ini_las, ini_geojson, spacing, altitude_column, skip_buffer, nb_points_added):
    dsm_dimension = "dsm_marker"
    dtm_dimension = "dtm_marker"

    metadata_input = las_info_metadata(ini_las)
    input_dimensions = metadata_input["dimensions"]
    input_filename = Path(ini_las).name
    with tempfile.TemporaryDirectory(suffix="_preprocessed_output") as las_output_dir:
        with initialize(version_base="1.2", config_path="../configs"):
            cfg = compose(
                config_name="config",
                overrides=[
                    f"io.input_filename={input_filename}",
                    f"io.input_dir={Path(ini_las).parent}",
                    f"io.constraint_lines_geometry={ini_geojson}",
                    f"io.preprocessed_las_dir={las_output_dir}",
                    "tile_geometry.tile_coord_scale=10",
                    "tile_geometry.tile_width=50",
                    f"io.buffer_size={0 if skip_buffer else 25}",
                    f"preprocess.constraint_lines.altitude_column={altitude_column}",
                    f"preprocess.constraint_lines.spacing={spacing}",
                    f"preprocess.mark_points.dtm_dimension={dtm_dimension}",
                    f"preprocess.mark_points.dsm_dimension={dsm_dimension}",
                ],
            )
            preprocess_mnx(Path(ini_las), Path(las_output_dir) / input_filename, cfg)
            las_output_path = Path(las_output_dir) / input_filename

        metadata_output = las_info_metadata(las_output_path)
        output_dimensions = metadata_output["dimensions"]

        # preprocess_mnx shoud preserve all dimensions from the input file
        assert input_dimensions in output_dimensions

        pipeline_mtd = pdal.Reader.las(las_output_path).pipeline()
        metadata = pipeline_mtd.quickinfo["readers.las"]["dimensions"]
        assert dsm_dimension in metadata, "DSM marker dimension not found"
        assert dtm_dimension in metadata, "DTM marker dimension not found"

        # pipeline.quickinfo done before need that we re create the pipeline
        pipeline_output = pdal.Reader.las(las_output_path).pipeline()
        pipeline_output.execute()
        arr = pipeline_output.arrays[0]

        classif_values, counts = np.unique(arr["Classification"], return_counts=True)
        count_66 = counts[classif_values == 66] if 66 in classif_values else 0
        assert count_66 == nb_points_added, f"Expected {nb_points_added} points added with class 66, got {count_66}"

        assert np.any(arr[dsm_dimension] == 1), "No points marked for DSM"
        assert np.any(arr[dtm_dimension] == 1), "No points marked for DTM"
        assert not np.all(arr["Intensity"] == 0), "Lost Intensity value"


@pytest.mark.parametrize(
    "ini_las, ini_geojson, skip_buffer, error_type",
    [
        (
            # Filename that does not contain coordinates should work if skip_buffer=True
            "test/data/mark_points/input/crop_1.laz",
            "",  # No geojson
            False,
            ValueError,
        ),
        (
            # Geojson file is 2d lines, but no altitude_column is provided
            "test/data/test_data_77055_627760_LA93_IGN69.laz",
            "test/data/constraint_lines/lines_3d/Points_virtuels_lines_2d_77055_627760.geojson",
            True,
            NotImplementedError,
        ),
    ],
)
def test_preprocess_mnx_fail(ini_las, ini_geojson, skip_buffer, error_type):
    dsm_dimension = "dsm_marker"
    dtm_dimension = "dtm_marker"
    input_filename = Path(ini_las).name

    with pytest.raises(error_type):
        with tempfile.TemporaryDirectory(suffix="_preprocessed_output.laz") as las_output_dir:
            with initialize(version_base="1.2", config_path="../configs"):
                cfg = compose(
                    config_name="config",
                    overrides=[
                        f"io.input_filename={Path(ini_las).name}",
                        f"io.input_dir={Path(ini_las).parent}",
                        f"io.constraint_lines_geometry={ini_geojson}",
                        f"io.preprocessed_las_dir={las_output_dir}",
                        "tile_geometry.tile_coord_scale=10",
                        "tile_geometry.tile_width=50",
                        f"io.buffer_size={0 if skip_buffer else 25}",
                        "preprocess.constraint_lines.altitude_column=''",
                        "preprocess.constraint_lines.spacing=0",
                        f"preprocess.mark_points.dtm_dimension={dtm_dimension}",
                        f"preprocess.mark_points.dsm_dimension={dsm_dimension}",
                    ],
                )
                preprocess_mnx(Path(ini_las), Path(las_output_dir) / input_filename, cfg)


def test_preprocess_mnx_no_marking(test_tile):
    dsm_dimension = "dsm_marker"
    dtm_dimension = "dtm_marker"

    metadata_input = las_info_metadata(test_tile.input_path)
    geojson_path = "test/data/constraint_lines/points_3d/Points_virtuels_77055_627760.geojson"
    altitude_column = "RecupZ"
    nb_points_added = 3

    input_dimensions = metadata_input["dimensions"]
    with tempfile.TemporaryDirectory(suffix="_preprocessed_output") as las_output_dir:
        with initialize(version_base="1.2", config_path="../configs"):
            cfg = compose(
                config_name="config",
                overrides=[
                    f"io.input_filename={test_tile.input_filename}",
                    f"io.input_dir={test_tile.input_dir}",
                    f"io.constraint_lines_geometry={geojson_path}",
                    f"io.preprocessed_las_dir={las_output_dir}",
                    "tile_geometry.tile_coord_scale=10",
                    "tile_geometry.tile_width=50",
                    "io.buffer_size=25",
                    f"preprocess.constraint_lines.altitude_column={altitude_column}",
                    f"preprocess.mark_points.dtm_dimension={dtm_dimension}",
                    f"preprocess.mark_points.dsm_dimension={dsm_dimension}",
                    "preprocess.mark_points.apply=false",
                ],
            )
            las_output_path = Path(las_output_dir) / test_tile.input_filename
            preprocess_mnx(test_tile.input_path, las_output_path, cfg)

        metadata_output = las_info_metadata(las_output_path)
        output_dimensions = metadata_output["dimensions"]

        # preprocess_mnx shoud preserve all dimensions from the input file but not create markers
        assert input_dimensions == output_dimensions

        # constraint lines points should still be added
        pipeline_output = pdal.Reader.las(las_output_path).pipeline()
        pipeline_output.execute()
        arr = pipeline_output.arrays[0]

        classif_values, counts = np.unique(arr["Classification"], return_counts=True)
        count_66 = counts[classif_values == 66] if 66 in classif_values else 0
        print("COUNTS", classif_values, counts)
        assert count_66 == nb_points_added, f"Expected {nb_points_added} points added with class 66, got {count_66}"
