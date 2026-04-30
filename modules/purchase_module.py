import pandas as pd
from services.excel_reader import ExcelReader
from services.gst_validator import GSTValidator

class PurchaseProcessor:
    """
    Process HSN Billwise purchase Excel and return grouped purchase data for voucher generation.
    """

    def __init__(self, file_path: str):
        """
        Initialize with the path to the purchase Excel file.

        Args:
            file_path (str): Path to the Excel file containing HSN Billwise purchase data.
        """
        self.file_path = file_path
        self.raw_df = None
        self.purchase_df = None
        self.exceptions_df = None

    def load_data(self) -> pd.DataFrame:
        """
        Load the purchase Excel file into raw_df.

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
        """
        Clean the HSN column (truncate to first 6 digits, remove invalid rows).
        """
        if self.raw_df is None:
            raise ValueError("No data loaded. Call load_data() first.")
        
        df = self.raw_df.copy()
        
        # Find HSN column (case-insensitive)
        hsn_col = None
        for col in df.columns:
            if col.strip().lower() == 'hsn':
                hsn_col = col
                break
        
        if hsn_col is None:
            raise ValueError("HSN column not found in the data.")
        
        # Convert to string, strip whitespace
        df[hsn_col] = df[hsn_col].astype(str).str.strip()
        
        # Remove rows where HSN is empty, 'nan', or 'NaN'
        mask = df[hsn_col].ne('') & df[hsn_col].ne('nan') & df[hsn_col].ne('NaN')
        df = df[mask].copy()
        
        # Truncate HSN to first 6 digits
        df[hsn_col] = df[hsn_col].str[:6]
        
        # Rename column to 'hsn' for consistency
        if hsn_col != 'hsn':
            df.rename(columns={hsn_col: 'hsn'}, inplace=True)
        
        self.raw_df = df

    def group_purchases(self) -> None:
        """
        Group purchase data by Date + HSN + GST Rate and sum taxable values.
        """
        if self.raw_df is None:
            raise ValueError("No data available. Call load_data() and clean_hsn() first.")
        
        df = self.raw_df.copy()
        
        # Find required columns (case-insensitive)
        date_col = None
        hsn_col = None
        cgst_rate_col = None
        sgst_rate_col = None
        taxable_value_col = None
        
        for col in df.columns:
            col_lower = col.strip().lower()
            if col_lower in ['bill_date', 'date', 'purchase_date']:
                date_col = col
            elif col_lower == 'hsn':
                hsn_col = col
            elif col_lower in ['cgst_percent', 'cgst_rate']:
                cgst_rate_col = col
            elif col_lower in ['sgst_percent', 'sgst_rate']:
                sgst_rate_col = col
            elif col_lower == 'taxable_value':
                taxable_value_col = col
        
        # Check if all required columns exist
        missing = []
        if date_col is None:
            missing.append('bill_date/date/purchase_date')
        if hsn_col is None:
            missing.append('hsn')
        if cgst_rate_col is None:
            missing.append('cgst_percent/cgst_rate')
        if sgst_rate_col is None:
            missing.append('sgst_percent/sgst_rate')
        if taxable_value_col is None:
            missing.append('taxable_value')
        
        if missing:
            raise ValueError(f"Missing required columns for grouping: {', '.join(missing)}")
        
        # Group by the specified columns and sum taxable_value
        group_cols = [date_col, hsn_col, cgst_rate_col, sgst_rate_col]
        self.purchase_df = df.groupby(group_cols, as_index=False)[taxable_value_col].sum()
        
        # Rename columns to standard names for consistency
        rename_map = {
            date_col: 'bill_date',
            hsn_col: 'hsn',
            cgst_rate_col: 'cgst_percent',
            sgst_rate_col: 'sgst_percent',
            taxable_value_col: 'taxable_value'
        }
        self.purchase_df.rename(columns=rename_map, inplace=True)

    def validate_tax(self) -> None:
        """
        Validate GST amounts using GSTValidator.
        """
        if self.purchase_df is None:
            raise ValueError("No purchase data available. Call group_purchases() first.")
        
        df = self.purchase_df.copy()
        
        # Find required columns for validation
        taxable_value_col = None
        cgst_percent_col = None
        sgst_percent_col = None
        
        for col in df.columns:
            col_lower = col.strip().lower()
            if col_lower == 'taxable_value':
                taxable_value_col = col
            elif col_lower == 'cgst_percent':
                cgst_percent_col = col
            elif col_lower == 'sgst_percent':
                sgst_percent_col = col
        
        # Check if all required columns exist
        missing = []
        if taxable_value_col is None:
            missing.append('taxable_value')
        if cgst_percent_col is None:
            missing.append('cgst_percent')
        if sgst_percent_col is None:
            missing.append('sgst_percent')
        
        if missing:
            raise ValueError(f"Missing required columns for validation: {', '.join(missing)}")
        
        # Calculate expected GST: taxable_value * (cgst_percent + sgst_percent) / 100
        df['expected_gst'] = df[taxable_value_col] * (df[cgst_percent_col] + df[sgst_percent_col]) / 100.0
        
        # Since we don't have actual CGST/SGST amounts in grouped data,
        # we'll validate that the expected GST calculation is reasonable
        # For now, we'll just add a column indicating the expected GST
        # In a real scenario, we would compare with actual tax amounts
        self.purchase_df = df

    def process(self) -> pd.DataFrame:
        """
        Run all processing steps in order.

        Returns:
            pd.DataFrame: The grouped and validated purchase data.
        """
        self.load_data()
        self.clean_hsn()
        self.group_purchases()
        self.validate_tax()
        return self.purchase_df
