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

    def load_data(self) -> None:
        """
        Load the sales Excel file into raw_df.
        """
        pass

    def clean_hsn(self) -> None:
        """
        Clean the HSN column (truncate to first 6 digits, remove invalid rows).
        """
        pass

    def split_sales_returns(self) -> None:
        """
        Split the data into sales and returns based on transaction type.
        """
        pass

    def group_sales(self) -> None:
        """
        Group sales data by Date + HSN + GST Rate and sum taxable values.
        """
        pass

    def validate_tax(self) -> None:
        """
        Validate GST amounts using GSTValidator.
        """
        pass

    def process(self) -> None:
        """
        Run all processing steps in order.
        """
        pass
