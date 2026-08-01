"""Utilities for loading movie records from the project XLSX dataset."""

from __future__ import annotations

from os import PathLike
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from openpyxl import load_workbook


MovieRecord = Dict[str, Any]
PathValue = Union[str, PathLike[str]]
TITLE_COLUMNS = ("title", "movie_title", "name")


def load_movies_xlsx(
    path: PathValue,
    *,
    limit: Optional[int] = None,
    sheet_name: Optional[str] = None,
) -> List[MovieRecord]:
    """Load movie records from an XLSX file.

    Column names are normalized to lowercase. A usable title column must be
    named ``title``, ``movie_title``, or ``name``. Empty titles are skipped,
    and every returned record exposes the normalized key ``title``.
    """
    dataset_path = Path(path)
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer or None.")

    workbook = load_workbook(dataset_path, read_only=True, data_only=True)
    try:
        if sheet_name is not None:
            if sheet_name not in workbook.sheetnames:
                available = ", ".join(workbook.sheetnames)
                raise ValueError(
                    f"Worksheet '{sheet_name}' was not found. "
                    f"Available worksheets: {available}"
                )
            worksheet = workbook[sheet_name]
        else:
            worksheet = workbook.active

        rows = worksheet.iter_rows(values_only=True)
        raw_header = next(rows, None)
        if raw_header is None:
            return []

        header = [
            "" if value is None else str(value).strip().lower()
            for value in raw_header
        ]
        column_indexes = {
            name: index
            for index, name in enumerate(header)
            if name and name not in header[:index]
        }

        title_column = next(
            (column_indexes[name] for name in TITLE_COLUMNS if name in column_indexes),
            None,
        )
        if title_column is None:
            expected = ", ".join(TITLE_COLUMNS)
            raise ValueError(
                f"The XLSX file must contain one of these title columns: {expected}."
            )

        records: List[MovieRecord] = []
        for row in rows:
            title_value = row[title_column] if title_column < len(row) else None
            if title_value is None:
                continue

            title = str(title_value).strip()
            if not title:
                continue

            record: MovieRecord = {
                name: row[index] if index < len(row) else None
                for name, index in column_indexes.items()
            }
            record["title"] = title
            records.append(record)

            if limit is not None and len(records) >= limit:
                break

        return records
    finally:
        workbook.close()
