"""Main entry point for digital models generation"""

import logging as log
import shutil
import tempfile
from pathlib import Path
from typing import Optional, Tuple, Union

import hydra
from omegaconf import DictConfig
from pdaltools.las_add_buffer import run_on_buffered_las
from pdaltools.las_info import get_tile_origin_using_header_info

from las_digital_models.dhm_one_tile import run_dhm_on_tile
from las_digital_models.ip_one_tile import generate_output_filename, run_ip_on_tile
from las_digital_models.preprocess_las_for_dxm import preprocess_mnx


@hydra.main(config_path="../configs/", config_name="config.yaml", version_base="1.2")
def main_las_digital_models(config: DictConfig) -> None:
    """Generate configured digital models for one LAS tile.

    Buffering identifies neighboring tiles from filename coordinates. See the README
    for the required filename and coordinate conventions.
    """
    log.basicConfig(level=log.INFO, format="%(message)s")

    initial_las_filename = config.io.input_filename
    input_dir = config.io.input_dir
    output_dir = config.io.output_dir

    # Check input/output files and folders
    if not initial_las_filename or not input_dir or not output_dir:
        raise RuntimeError(
            """In input you have to give a las, an input directory and an output directory.
            For more info run the same command by adding --help"""
        )

    input_las_path = Path(input_dir) / initial_las_filename
    output_dir_path = Path(output_dir)
    output_dir_path.mkdir(parents=True, exist_ok=True)

    run_digital_models_for_tile(input_las_path, output_dir_path, config)


def run_digital_models_for_tile(
    input_las_path: Path,
    output_dir: Path,
    config: DictConfig,
) -> None:
    with tempfile.TemporaryDirectory(prefix="tmp_digital_models", dir=".") as tmpdir:
        temporary_dir = Path(tmpdir)
        tile_origin = get_tile_origin_using_header_info(input_las_path, tile_width=config.tile_geometry.tile_width)

        preprocessed_las_dir = (
            Path(config.io.preprocessed_las_dir) if config.io.preprocessed_las_dir else temporary_dir / "las"
        )
        preprocessed_las_dir.mkdir(parents=True, exist_ok=True)

        dtm_output_dir, dsm_output_dir = prepare_interpolation_output_dirs(config, output_dir, temporary_dir)
        compute_digital_models_with_potential_buffer(
            input_las_path,
            preprocessed_las_dir / input_las_path.name,
            config,
            dtm_output_dir,
            dsm_output_dir,
            tile_origin,
        )

        if config.tasks.dhm:
            log.info("Create DHM")
            run_dhm_on_tile(
                input_las_filename=input_las_path.name,
                input_dtm_dir=dtm_output_dir,
                input_dsm_dir=dsm_output_dir,
                output_dir=output_dir / config.dhm.output_subfolder,
                pixel_size=config.tile_geometry.pixel_size,
                no_data_value=config.tile_geometry.no_data_value,
            )


def prepare_interpolation_output_dirs(
    config: DictConfig,
    output_dir: Path,
    temporary_dir: Path,
) -> Tuple[Optional[Path], Optional[Path]]:
    dtm_output_dir: Optional[Path] = None
    dsm_output_dir: Optional[Path] = None

    if config.tasks.dtm or config.tasks.dhm:
        dtm_output_dir = (
            output_dir / config.interpolation.dtm.output_subfolder if config.tasks.dtm else temporary_dir / "dtm"
        )
        dtm_output_dir.mkdir(parents=True, exist_ok=True)

    if config.tasks.dsm or config.tasks.dhm:
        log.info("Create DSM")
        dsm_output_dir = (
            output_dir / config.interpolation.dsm.output_subfolder if config.tasks.dsm else temporary_dir / "dsm"
        )
        dsm_output_dir.mkdir(parents=True, exist_ok=True)

    return dtm_output_dir, dsm_output_dir


def compute_digital_models_with_potential_buffer(
    input_las_path: Path,
    output_las_path: Path,
    config: DictConfig,
    dtm_output_dir: Optional[Path],
    dsm_output_dir: Optional[Path],
    tile_origin: Tuple[float, float],
) -> None:
    output_filename = generate_output_filename(input_las_path.name, config.tile_geometry.pixel_size)

    def generate(input_las: Union[Path, str], output_las: Union[Path, str]) -> None:
        return compute_digital_models(
            input_las, output_las, config, dtm_output_dir, dsm_output_dir, output_filename, tile_origin
        )

    if config.io.buffer_size:
        generate = run_on_buffered_las(
            config.io.buffer_size,
            config.io.spatial_reference,
            config.tile_geometry.tile_width,
            config.tile_geometry.tile_coord_scale,
        )(generate)
    return generate(input_las_path, output_las_path)


def compute_digital_models(
    input_las_path: Union[Path, str],
    output_las_path: Union[Path, str],
    config: DictConfig,
    dtm_output_dir: Optional[Path],
    dsm_output_dir: Optional[Path],
    output_filename: str,
    tile_origin: Tuple[float, float],
) -> None:
    # Preprocess
    if config.preprocess.apply:
        preprocess_mnx(input_las_path, output_las_path, config, skip_buffer=True)
    else:
        shutil.copy2(input_las_path, output_las_path)
    output_las_path = Path(output_las_path)

    # Compute DTM
    if dtm_output_dir is not None:
        log.info("Create DTM")
        run_ip_on_tile(
            input_dir=output_las_path.parent,
            input_filename=output_las_path.name,
            origin=tile_origin,
            output_dir=dtm_output_dir,
            output_filename=output_filename,
            pixel_size=config.tile_geometry.pixel_size,
            tile_width=config.tile_geometry.tile_width,
            spatial_reference=config.io.spatial_reference,
            no_data_value=config.tile_geometry.no_data_value,
            no_data_mask_shapefile=config.io.no_data_mask_shapefile,
            filter_dimension=config.interpolation.dtm.filter.dimension,
            filter_keep_values=config.interpolation.dtm.filter.keep_values,
        )

        # Compute DSM
    if dsm_output_dir is not None:
        log.info("Create DSM")
        run_ip_on_tile(
            input_dir=output_las_path.parent,
            input_filename=output_las_path.name,
            origin=tile_origin,
            output_dir=dsm_output_dir,
            output_filename=output_filename,
            pixel_size=config.tile_geometry.pixel_size,
            tile_width=config.tile_geometry.tile_width,
            spatial_reference=config.io.spatial_reference,
            no_data_value=config.tile_geometry.no_data_value,
            no_data_mask_shapefile=config.io.no_data_mask_shapefile,
            filter_dimension=config.interpolation.dsm.filter.dimension,
            filter_keep_values=config.interpolation.dsm.filter.keep_values,
        )


if __name__ == "__main__":
    main_las_digital_models()
