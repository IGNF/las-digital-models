import os
import test.utils.raster_utils as ru

import laspy
import numpy as np
import pytest
from hydra import compose, initialize

from las_digital_models.main import main_las_digital_models
from las_digital_models.preprocess_las_for_dxm import main as main_preprocess_mnx


@pytest.fixture(scope="module")
def tmp_path(base_tmp_path):
    return base_tmp_path / "main"


def get_2d_bounding_box(path):
    """Get bbox for a las file (x, y only)"""
    with laspy.open(path) as f:
        mins = f.header.mins
        maxs = f.header.maxs

    return mins[:2], maxs[:2]


def test_main_intermediate_files(tmp_path, base_data_path, test_tile):
    in_mins, in_maxs = get_2d_bounding_box(test_tile.input_path)
    buffer_size = 10
    output_dir = tmp_path / "main_intermediate_files"
    output_dtm_dir = output_dir / "DTM"
    output_dsm_dir = output_dir / "DSM"
    output_dhm_dir = output_dir / "DHM"
    output_las_dir = output_dir / "las"

    with initialize(version_base="1.2", config_path="../configs"):
        # config is relative to a module
        cfg = compose(
            config_name="test",
            overrides=[
                f"io.input_filename={test_tile.input_filename}",
                f"io.input_dir={base_data_path}",
                f"io.output_dir={output_dir}",
                f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                f"tile_geometry.tile_width={test_tile.tile_width}",
                f"buffer.size={buffer_size}",
                f"io.preprocessed_las_dir={output_las_dir}",
                "preprocess.mark_points.reset_tags=true",
            ],
        )
        main_las_digital_models(cfg)

    # Check out files have the same size as input
    output_las_path = output_las_dir / test_tile.input_filename
    assert os.path.isfile(output_las_path)
    out_mins, out_maxs = get_2d_bounding_box(output_las_path)
    assert np.all(out_mins == in_mins)
    assert np.all(out_maxs == in_maxs)

    # Check output tif files are correct
    output_dtm_path = output_dtm_dir / test_tile.output_filename
    assert os.path.isfile(output_dtm_path)
    dtm_bounds = ru.get_tif_extent(output_dtm_path)

    assert dtm_bounds == test_tile.expected_raster_bounds

    output_dsm_path = output_dsm_dir / test_tile.output_filename
    assert os.path.isfile(output_dsm_path)
    dsm_bounds = ru.get_tif_extent(output_dsm_path)

    assert dsm_bounds == test_tile.expected_raster_bounds

    output_dhm_path = output_dhm_dir / test_tile.output_filename
    assert os.path.isfile(output_dhm_path)
    dhm_bounds = ru.get_tif_extent(output_dhm_path)

    assert dhm_bounds == test_tile.expected_raster_bounds


def test_main_without_intermediate_files(tmp_path, base_data_path, test_tile):
    """Compute only dhm, and check buffer / dsm / dtm files are only temporary files"""
    buffer_size = 10
    output_dir = tmp_path / "main_without_intermediate_files"
    output_buffer_dir = output_dir / "buffer"
    output_dtm_dir = output_dir / "DTM"
    output_dsm_dir = output_dir / "DSM"
    output_dhm_dir = output_dir / "DHM"
    with initialize(version_base="1.2", config_path="../configs"):
        # config is relative to a module
        cfg = compose(
            config_name="test",
            overrides=[
                f"io.input_filename={test_tile.input_filename}",
                f"io.input_dir={base_data_path}",
                f"io.output_dir={output_dir}",
                f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                f"tile_geometry.tile_width={test_tile.tile_width}",
                f"buffer.size={buffer_size}",
                "tasks.dtm=false",
                "tasks.dsm=false",
                "tasks.dhm=true",
                "io.preprocessed_las_dir=''",
            ],
        )
        main_las_digital_models(cfg)

    # Check outputs are correct
    assert not os.path.exists(output_buffer_dir)
    assert not os.path.exists(output_dtm_dir)
    assert not os.path.exists(output_dsm_dir)
    assert os.path.exists(output_dhm_dir / test_tile.output_filename)


def test_main_expected_output_wo_preprocessing(tmp_path, base_data_path, test_tile):
    output_dir = tmp_path / "main_expected_output_wo_preprocessing"
    input_dir = base_data_path / "main_output" / "preprocessed"
    for input_filename in [test_tile.input_filename] + test_tile.neighbors:
        tilename = os.path.splitext(input_filename)[0] + "_default"
        with initialize(version_base="1.2", config_path="../configs"):
            # config is relative to a module
            cfg = compose(
                config_name="config",
                overrides=[
                    f"io.input_filename={tilename}.laz",
                    f"io.input_dir={input_dir}",
                    f"io.output_dir={output_dir}",
                    f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                    f"tile_geometry.tile_width={test_tile.tile_width}",
                    "tasks.dtm=true",
                    "tasks.dsm=true",
                    "tasks.dhm=true",
                    "tile_geometry.pixel_size=0.5",
                    "io.preprocessed_las_dir=''",
                    # disable preprocessing
                    "io.constraint_lines_geometry=''",
                    "preprocess.mark_points.apply=false",
                ],
            )
            main_las_digital_models(cfg)
            for out_type in ["DTM", "DSM", "DHM"]:
                assert ru.tif_values_all_close(
                    output_dir / out_type / (tilename + "_50CM.tif"),
                    base_data_path / "main_output" / "expected_separate_steps" / out_type / (tilename + "_50CM.tif"),
                )


def test_main_expected_output_full(tmp_path, base_data_path, test_tile):
    output_dir = tmp_path / "main_expected_output_full"

    for input_filename in [test_tile.input_filename] + test_tile.neighbors:
        tilename = os.path.splitext(input_filename)[0]
        with initialize(version_base="1.2", config_path="../configs"):
            # config is relative to a module
            cfg = compose(
                config_name="config",
                overrides=[
                    f"io.input_filename={input_filename}",
                    f"io.input_dir={test_tile.input_dir}",
                    f"io.output_dir={output_dir}",
                    f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                    f"tile_geometry.tile_width={test_tile.tile_width}",
                    "tasks.dtm=true",
                    "tasks.dsm=true",
                    "tasks.dhm=true",
                    "tile_geometry.pixel_size=0.5",
                    f"io.preprocessed_las_dir={output_dir / 'las'}",
                    "buffer.size=25",
                    # enable preprocessing
                    "io.constraint_lines_geometry=''",
                    "preprocess.mark_points.apply=true",
                ],
            )
            main_las_digital_models(cfg)
        for out_type in ["DTM", "DSM", "DHM"]:
            assert ru.tif_values_all_close(
                output_dir / out_type / (tilename + "_50CM.tif"),
                base_data_path / "main_output" / "expected_merged_steps" / out_type / (tilename + "_50CM.tif"),
            )


@pytest.mark.xfail(
    reason="Both method don't return the same result due to different points selection "
    "if using the points selected in the buffered las or the points selected in the neighbor tile"
)
def test_main_is_same_with_and_without_preprocessing(tmp_path, test_tile):
    output_dir = tmp_path / "main_is_same_with_and_without_preprocessing"
    output_separate = output_dir / "separate"
    output_preprocessing = output_separate / "preprocessing"
    output_merged = output_dir / "merged"
    for d in [output_separate, output_preprocessing, output_merged]:
        d.mkdir(parents=True)

    # First run preprocessing + interpolation as separate steps
    # Requires running preprocessing on neighbors too
    with initialize(version_base="1.2", config_path="../configs"):
        for input_file in [test_tile.input_filename] + test_tile.neighbors:
            cfg = compose(
                config_name="config",
                overrides=[
                    f"io.input_filename={input_file}",
                    f"io.input_dir={test_tile.input_dir}",
                    "io.constraint_lines_geometry=''",
                    f"io.preprocessed_las_dir={output_preprocessing}",
                    f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                    f"tile_geometry.tile_width={test_tile.tile_width}",
                    "buffer.size=25",
                    "preprocess.constraint_lines.altitude_column=''",
                    f"preprocess.constraint_lines.spacing={0}",
                    "preprocess.mark_points.dtm_dimension=dtm_marker",
                    "preprocess.mark_points.dsm_dimension=dsm_marker",
                ],
            )
            main_preprocess_mnx(cfg)

        cfg = compose(
            config_name="config",
            overrides=[
                f"io.input_filename={test_tile.input_filename}",
                f"io.input_dir={output_preprocessing}",
                f"io.output_dir={output_separate}",
                f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                f"tile_geometry.tile_width={test_tile.tile_width}",
                "tasks.dtm=true",
                "tasks.dsm=true",
                "tasks.dhm=true",
                "tile_geometry.pixel_size=0.5",
                "io.preprocessed_las_dir=''",
                # disable preprocessing
                "io.constraint_lines_geometry=''",
                "preprocess.mark_points.apply=false",
                "buffer.size=25",
            ],
        )
        main_las_digital_models(cfg)

    # Second run preprocessing and interpolation combined
    with initialize(version_base="1.2", config_path="../configs"):
        cfg = compose(
            config_name="config",
            overrides=[
                f"io.input_filename={test_tile.input_filename}",
                f"io.input_dir={test_tile.input_dir}",
                f"io.output_dir={output_merged}",
                f"tile_geometry.tile_coord_scale={test_tile.tile_coord_scale}",
                f"tile_geometry.tile_width={test_tile.tile_width}",
                "tasks.dtm=true",
                "tasks.dsm=true",
                "tasks.dhm=true",
                "tile_geometry.pixel_size=0.5",
                "io.preprocessed_las_dir=''",
                "buffer.size=25",
            ],
        )
        main_las_digital_models(cfg)

    for out_type in ["DTM", "DSM", "DHM"]:
        assert ru.tif_values_all_close(
            output_separate / out_type / (test_tile.tilename + "_50CM.tif"),
            output_merged / out_type / (test_tile.tilename + "_50CM.tif"),
        )
