"""Service module for loading Excel files and returning normalized pandas DataFrames.

This module provides the ExcelReader class with utility functions to:
- Load an Excel file using pandas and openpyxl
- Normalize column names (lowercase, remove spaces)
- Validate that required columns are present
- Safely convert date columns to datetime

No business logic is included; only file reading and normalization.
"""

from __future__ import annotations

import pandas as pd
from typing import List, Sequence


class ExcelReaderError(RuntimeError):
    """Custom exception for readable errors in ExcelReader."""

    pass


class ExcelReader:
    """Utility class for loading and normalizing Excel data."""

    @staticmethod
    def load_excel(file_path: str) -> pd.DataFrame:
        """
        Load an Excel file into a pandas DataFrame.

        Parameters
        ----------
        file_path: str
            Path to the Excel (.xlsx) file.

        Returns
        -------
        pd.DataFrame
            The data from the first sheet of the Excel file.

        Raises
        ------
        ExcelReaderError
            If the file cannot be read or is not a valid Excel file.
        """
        try:
            # Using openpyxl engine explicitly for .xlsx files
            df = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pragma: no cover - defensive
            raise ExcelReaderError(f"Failed to load Excel file '{file_path}': {exc}") from exc
        return df

    @staticmethod
    def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize DataFrame column names.

        Conversion steps:
        - Strip leading/trailing whitespace
        - Convert to lowercase
        - Replace internal spaces with underscores

        Parameters
        ----------
        df: pd.DataFrame
            Input DataFrame.

        Returns
        -------
        pd.DataFrame
            A copy of df with normalized column names.
        """
        df_copy = df.copy()
        new_columns = {
            col: col.strip().lower().replace(" ", "_") for col in df_copy.columns
        }
        df_copy.rename(columns=new_columns, inplace=True)
        return df_copy

    @staticmethod
    def ensure_columns(df: pd.DataFrame, required_columns: Sequence[str]) -> None:
        """
        Validate that all required columns are present in the DataFrame.

        Parameters
        ----------
        df: pd.DataFrame
            DataFrame to check.
        required_columns: sequence of str
            Column names that must exist in df (after normalization).

        Raises
        ------
        ExcelReaderError
            If any required column is missing.
        """
        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            raise ExcelReaderError(
                f"Missing required column(s): {', '.join(missing)}. "
                f"Available columns: {', '.join(df.columns)}"
            )

    @staticmethod
    def convert_dates(df: pd.DataFrame, column: str) -> pd.DataFrame:
        """
        Safely convert a column to datetime.

        Errors during conversion are coerced to NaT.

        Parameters
        ----------
        df: pd.DataFrame
            DataFrame containing the column to convert.
        column: str
            Name of the column to convert (should exist in df).

        Returns
        -------
        pd.DataFrame
            A copy of df with the specified column converted to datetime.

        Raises
        ------
        ExcelReaderError
            If the specified column does not exist in df.
        """
        if column not in df.columns:
            raise ExcelReaderError(
                f"Column '{column}' not found for date conversion. "
                f"Available columns: {', '.join(df.columns)}"
            )
        df_copy = df.copy()
        df_copy[column] = pd.to_datetime(df_copy[column], errors="coerce")
        return df_copy
```