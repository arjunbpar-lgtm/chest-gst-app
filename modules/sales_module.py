import pandas as pd
from services.excel_reader import ExcelReader
from services.gst_validator import GSTValidator

class SalesProcessor:
    """
    Process HSN Billwise sales Excel and return grouped sales and sales-return datasets.
    """

    def __init__(self, file_path: str):
        """
        Initialize with the path to the sales Excel file.

        Args:
            file_path (str): Path to the Excel file containing HSN Billwise sales data.
        """
        self.file_path = file_path
        self.raw_df = None
        self.sales_df = None
        self.returns_df = None
        self.exceptions_df = None

    def load_data(self) -> pd.DataFrame:
        """
        Load the sales Excel file into raw_df.

        Returns:
            pd.DataFrame: The loaded data.

        Raises:
            ValueError: If the loaded DataFrame is empty.
        """
        reader = ExcelReader()
        self.raw_df = reader.load_excel(self.file_path)
        if self.raw_df.empty:
            raise ValueError("The loaded DataFrame is empty.")
        return self.raw_df

    def clean_hsn(self) -> None:
        """ Validate and clean the HSN column. HSN must be numeric and at least 6 digits. Invalid rows are moved to exceptions_df. """
        if self.raw_df is None:
            raise ValueError("No data loaded. Call load_data() first.")
        df = self.raw_df.copy()
        # Locate HSN column
        hsn_col = None
        for col in df.columns:
            if col.strip().lower() == "hsn":
                hsn_col = col
                break
        if hsn_col is None:
            raise ValueError("HSN column not found.")
        # Extract numeric digits
        df[hsn_col] = df[hsn_col].astype(str).str.extract(r"(\d+)")
        # Identify invalid rows
        invalid_mask = df[hsn_col].isna() | (df[hsn_col].str.len() < 6)
        # Store exceptions
        self.exceptions_df = df[invalid_mask].copy()
        # Keep valid rows
        df = df[~invalid_mask].copy()
        # Truncate to 6 digits
        df[hsn_col] = df[hsn_col].str[:6]
        # Normalize column name
        if hsn_col != "hsn":
            df.rename(columns={hsn_col: "hsn"}, inplace=True)
        self.raw_df = df

    def split_sales_returns(self) -> None:
        """ Split dataset into sales and sales returns.
Rule: taxable_value > 0 → sales taxable_value < 0 → returns """
        if self.raw_df is None:
            raise ValueError("No data loaded. Call load_data() first.")
        df = self.raw_df.copy()
        # Locate taxable_value column
        taxable_col = None
        for col in df.columns:
            if col.strip().lower() == "taxable_value":
                taxable_col = col
                break
        if taxable_col is None:
            raise ValueError("taxable_value column not found.")
        # Split sales and returns
        self.sales_df = df[df[taxable_col] > 0].copy()
        self.returns_df = df[df[taxable_col] < 0].copy()

    def group_sales(self) -> None:
        """
        Group sales data by HSN + CGST% + SGST% and sum taxable values, CGST, SGST.
        """
        if self.sales_df is None:
            raise ValueError("No sales data available. Call split_sales_returns() first.")
        
        df = self.sales_df.copy()
        
        # Find required columns (case-insensitive)
        hsn_col = None
        cgst_rate_col = None
        sgst_rate_col = None
        taxable_value_col = None
        cgst_amount_col = None
        sgst_amount_col = None
        
        for col in df.columns:
            col_lower = col.strip().lower()
            if col_lower == 'hsn':
                hsn_col = col
            elif col_lower in ['cgst_percent', 'cgst_rate']:
                cgst_rate_col = col
            elif col_lower in ['sgst_percent', 'sgst_rate']:
                sgst_rate_col = col
            elif col_lower == 'taxable_value':
                taxable_value_col = col
            elif col_lower == 'cgst_amount':
                cgst_amount_col = col
            elif col_lower == 'sgst_amount':
                sgst_amount_col = col
        
        # Check if all required columns exist
        missing = []
        if hsn_col is None:
            missing.append('hsn')
        if cgst_rate_col is None:
            missing.append('cgst_percent/cgst_rate')
        if sgst_rate_col is None:
            missing.append('sgst_percent/sgst_rate')
        if taxable_value_col is None:
            missing.append('taxable_value')
        if cgst_amount_col is None:
            missing.append('cgst_amount')
        if sgst_amount_col is None:
            missing.append('sgst_amount')
        
        if missing:
            raise ValueError(f"Missing required columns for grouping: {', '.join(missing)}")
        
        # Group by the specified columns and sum
        group_cols = [hsn_col, cgst_rate_col, sgst_rate_col]
        agg_dict = {
            taxable_value_col: 'sum',
            cgst_amount_col: 'sum',
            sgst_amount_col: 'sum'
        }
        grouped = df.groupby(group_cols, as_index=False, sort=False).agg(agg_dict)
        
        # Rename columns to standard names for consistency
        rename_map = {
            hsn_col: 'hsn',
            cgst_rate_col: 'cgst_percent',
            sgst_rate_col: 'sgst_percent',
            taxable_value_col: 'taxable_value',
            cgst_amount_col: 'cgst_amount',
            sgst_amount_col: 'sgst_amount'
        }
        grouped.rename(columns=rename_map, inplace=True)
        
        self.sales_df = grouped

    def validate_tax(self) -> None:
        """
        Validate GST amounts using GSTValidator.
        """
        if self.sales_df is None:
            raise ValueError("No sales data available. Call group_sales() first.")
        
        df = self.sales_df.copy()
        
        # Find required columns for validation
        taxable_value_col = None
        cgst_percent_col = None
        sgst_percent_col = None
        cgst_amount_col = None
        sgst_amount_col = None
        
        for col in df.columns:
            col_lower = col.strip().lower()
            if col_lower == 'taxable_value':
                taxable_value_col = col
            elif col_lower == 'cgst_percent':
                cgst_percent_col = col
            elif col_lower == 'sgst_percent':
                sgst_percent_col = col
            elif col_lower == 'cgst_amount':
                cgst_amount_col = col
            elif col_lower == 'sgst_amount':
                sgst_amount_col = col
        
        # Check if all required columns exist
        missing = []
        if taxable_value_col is None:
            missing.append('taxable_value')
        if cgst_percent_col is None:
            missing.append('cgst_percent')
        if sgst_percent_col is None:
            missing.append('sgst_percent')
        if cgst_amount_col is None:
            missing.append('cgst_amount')
        if sgst_amount_col is None:
            missing.append('sgst_amount')
        
        if missing:
            raise ValueError(f"Missing required columns for validation: {', '.join(missing)}")
        
        # Vectorized validation
        expected_cgst = df[taxable_value_col] * df[cgst_percent_col] / 100.0
        expected_sgst = df[taxable_value_col] * df[sgst_percent_col] / 100.0
        
        # Validate each row; raise exception on first failure
        for idx in df.index:
            try:
                GSTValidator.validate_gst_difference(
                    expected_cgst.iloc[idx], 
                    df[cgst_amount_col].iloc[idx], 
                    tolerance=10.0
                )
                GSTValidator.validate_gst_difference(
                    expected_sgst.iloc[idx], 
                    df[sgst_amount_col].iloc[idx], 
                    tolerance=10.0
                )
            except Exception as e:
                raise ValueError(f"GST validation failed at row index {idx}: {str(e)}")
        
        # If we get here, all validations passed; we can keep the dataframe as is
        self.sales_df = df

    def process(self) -> tuple:
        """
        Run all processing steps in order.

        Returns:
            tuple: (sales_df, returns_df, exceptions_df)
        """
        self.load_data()
        self.clean_hsn()
        self.split_sales_returns()
        self.group_sales()
        self.validate_tax()
        return self.sales_df, self.returns_df, self.exceptions_df
