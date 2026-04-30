import pandas as pd
from services.excel_reader import ExcelReader
from services.gst_validator import GSTValidator

class SalesProcessor:
    """
    Process HSN Billwise sales Excel and return grouped sales data for voucher generation.
    """

    def __init__(self, file_path: str):
        """
        Initialize with the path to the sales Excel file.

        Args:
            file_path (str): Path to the Excel file containing HSN Billwise sales data.
        """
        self.file_path = file_path

    def load_sales_data(self) -> pd.DataFrame:
        """
        Load the sales Excel file using ExcelReader.

        Returns:
            pd.DataFrame: Raw sales data from the Excel file.
        """
        return ExcelReader.load_excel(self.file_path)

    @staticmethod
    def filter_valid_hsn(df: pd.DataFrame) -> pd.DataFrame:
        """
        Remove rows where HSN is missing or empty.
        Also truncate HSN to first 6 digits as per business rules.

        Args:
            df (pd.DataFrame): Input DataFrame containing HSN column.

        Returns:
            pd.DataFrame: DataFrame with valid HSN values truncated to 6 digits.
        """
        df_copy = df.copy()
        # Ensure HSN column exists; if not, return empty DataFrame
        if 'hsn' not in df_copy.columns:
            # Try case-insensitive match
            hsn_cols = [col for col in df_copy.columns if col.strip().lower() == 'hsn']
            if hsn_cols:
                df_copy['hsn'] = df_copy[hsn_cols[0]]
            else:
                # No HSN column found, return empty DataFrame
                return pd.DataFrame()
        # Convert to string, strip, and filter out empty or NaN
        df_copy['hsn'] = df_copy['hsn'].astype(str).str.strip()
        # Filter out rows where hsn is empty string or 'nan' (string representation of NaN)
        mask = df_copy['hsn'].ne('') & df_copy['hsn'].ne('nan')
        df_copy = df_copy[mask].copy()
        # Truncate HSN to first 6 digits as per business rules
        df_copy['hsn'] = df_copy['hsn'].str[:6]
        return df_copy

    @staticmethod
    def prepare_columns(df: pd.DataFrame) -> pd.DataFrame:
        """
        Keep only required columns: bill_date hsn taxable_value cgst_percent sgst_percent cgst_amount sgst_amount

        Args:
            df (pd.DataFrame): Input DataFrame.

        Returns:
            pd.DataFrame: DataFrame with only the required columns.
        """
        required = ['bill_date', 'hsn', 'taxable_value', 'cgst_percent', 'sgst_percent', 'cgst_amount', 'sgst_amount']
        # Check which required columns exist (case-insensitive)
        df_copy = df.copy()
        # Normalize column names to lower case for matching
        col_mapping = {col: col.strip().lower() for col in df_copy.columns}
        df_copy.rename(columns=col_mapping, inplace=True)
        # Now check for required columns (already lowercased)
        missing = [col for col in required if col not in df_copy.columns]
        if missing:
            # If any required column is missing, we cannot proceed; return empty DataFrame with required columns
            return pd.DataFrame(columns=required)
        # Select only the required columns
        return df_copy[required].copy()

    @staticmethod
    def group_sales(df: pd.DataFrame) -> pd.DataFrame:
        """
        Group by: bill_date hsn cgst_percent sgst_percent
        Aggregate: taxable_value sum cgst_amount sum sgst_amount sum

        Args:
            df (pd.DataFrame): Input DataFrame with required columns.

        Returns:
            pd.DataFrame: Grouped DataFrame with summed values.
        """
        if df.empty:
            return df
        group_cols = ['bill_date', 'hsn', 'cgst_percent', 'sgst_percent']
        agg_dict = {
            'taxable_value': 'sum',
            'cgst_amount': 'sum',
            'sgst_amount': 'sum'
        }
        # Ensure group columns exist
        for col in group_cols:
            if col not in df.columns:
                # If missing, return empty DataFrame with group columns and agg columns
                return pd.DataFrame(columns=group_cols + list(agg_dict.keys()))
        result = df.groupby(group_cols, as_index=False).agg(agg_dict)
        return result

    @staticmethod
    def validate_tax(df: pd.DataFrame) -> pd.DataFrame:
        """
        For each row calculate expected GST and validate against actual GST (cgst_amount + sgst_amount).
        Use GSTValidator logic (vectorized) to avoid loops.

        Args:
            df (pd.DataFrame): Input DataFrame with columns: taxable_value, cgst_percent, sgst_percent, cgst_amount, sgst_amount.

        Returns:
            pd.DataFrame: DataFrame with an additional column 'gst_valid' indicating validation passed.
        """
        if df.empty:
            return df
        df_copy = df.copy()
        # Calculate expected GST amount: taxable_value * (cgst_percent + sgst_percent) / 100
        df_copy['expected_gst'] = df_copy['taxable_value'] * (df_copy['cgst_percent'] + df_copy['sgst_percent']) / 100.0
        df_copy['actual_gst'] = df_copy['cgst_amount'] + df_copy['sgst_amount']
        # Calculate difference and compare to tolerance (default 10.0 from GSTValidator)
        tolerance = 10.0
        difference = abs(df_copy['expected_gst'] - df_copy['actual_gst'])
        df_copy['gst_valid'] = difference <= tolerance
        # Drop helper columns to keep output clean
        df_copy.drop(columns=['expected_gst', 'actual_gst'], inplace=True)
        return df_copy

    def process(self) -> pd.DataFrame:
        """
        Run all steps in order and return final grouped dataset.

        Steps:
        1. Load sales data
        2. Filter valid HSN (and truncate to 6 digits)
        3. Prepare columns
        4. Group sales
        5. Validate tax

        Returns:
            pd.DataFrame: Processed and grouped sales data with GST validation column.
        """
        df = self.load_sales_data()
        df = self.filter_valid_hsn(df)
        df = self.prepare_columns(df)
        df = self.group_sales(df)
        df = self.validate_tax(df)
        return df
