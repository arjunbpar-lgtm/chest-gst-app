from services.excel_reader import ExcelReader
from services.gst_validator import GSTValidator
from modules.supplier_master import SupplierMaster
from modules.gst_engine import GSTEngine
import pandas as pd


class PurchaseProcessor:
    def __init__(self, file_path):
        self.file_path = file_path
        self.raw_df = None
        self.purchase_df = None
        self.exceptions_df = pd.DataFrame()
        self.gst_engine = GSTEngine(" 29AABCS1234C1Z5\)

    def _append_exceptions(self, df, reason):
        if df is None or df.empty:
            return
        exception_df = df.copy()
        exception_df["exception_reason"] = reason
        self.exceptions_df = pd.concat(
            [self.exceptions_df, exception_df],
            ignore_index=True,
            sort=False,
        )

    def _resolve_column(self, df, candidates, target_name=None, required=True):
        for candidate in candidates:
            if candidate in df.columns:
                if target_name and candidate != target_name:
                    df.rename(columns={candidate: target_name}, inplace=True)
                    return target_name
                return candidate
        if required:
            raise ValueError(f"Missing required column. Expected one of: {', '.join(candidates)}")
        return None

    def _prepare_numeric_columns(self, df, columns):
        for column in columns:
            if column not in df.columns:
                df[column] = 0.0
            df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0.0)
        return df

    def load_data(self):
        reader = ExcelReader()
        self.raw_df = reader.load_excel(self.file_path)
        if self.raw_df.empty:
            raise ValueError("The loaded DataFrame is empty.")
        return self.raw_df

    def normalize_columns(self):
        if self.raw_df is None:
            raise ValueError("No data loaded. Call load_data() first.")
        self.raw_df = ExcelReader.normalize_columns(self.raw_df)

    def validate_gstin(self):
        if self.raw_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        df = self.raw_df.copy()
        self._resolve_column(df, ["gstin"], target_name="gstin")
        df["gstin"] = df["gstin"].fillna("").astype(str).str.strip().str.upper()

        invalid_mask = df["gstin"].str.len() != 15
        self._append_exceptions(df.loc[invalid_mask], "INVALID_GSTIN")
        self.raw_df = df.loc[~invalid_mask].copy()

    def validate_invoice_fields(self):
        if self.raw_df is None:
            raise ValueError("No data loaded. Call previous steps first.")

        df = self.raw_df.copy()
        self._resolve_column(
            df,
            ["invoice_number", "invoice_no", "bill_no"],
            target_name="invoice_number",
        )
        df["invoice_number"] = df["invoice_number"].fillna("").astype(str).str.strip()

        invalid_mask = df["invoice_number"].eq("")
        self._append_exceptions(df.loc[invalid_mask], "INVALID_INVOICE_NUMBER")
        self.raw_df = df.loc[~invalid_mask].copy()

    def validate_dates(self):
        if self.raw_df is None:
            raise ValueError("No data loaded. Call previous steps first.")

        df = self.raw_df.copy()
        date_column = self._resolve_column(
            df,
            ["invoice_date", "date", "bill_date", "purchase_date"],
            target_name="invoice_date",
        )
        df[date_column] = pd.to_datetime(df[date_column], errors="coerce")

        invalid_mask = df[date_column].isna()
        self._append_exceptions(df.loc[invalid_mask], "INVALID_INVOICE_DATE")
        self.raw_df = df.loc[~invalid_mask].copy()

    def aggregate_invoice_totals(self):
        if self.raw_df is None:
            raise ValueError("No data available. Call validation steps first.")

        df = self.raw_df.copy()

        self._resolve_column(df, ["gstin"], target_name="gstin")
        self._resolve_column(
            df,
            ["invoice_number", "invoice_no", "bill_no"],
            target_name="invoice_number",
        )
        self._resolve_column(
            df,
            ["supplier_name", "supplier", "vendor_name", "vendor"],
            target_name="supplier_name",
            required=False,
        )
        self._resolve_column(
            df,
            ["invoice_date", "date", "bill_date", "purchase_date"],
            target_name="invoice_date",
            required=False,
        )
        self._resolve_column(df, ["taxable_value"], target_name="taxable_value")
        self._resolve_column(df, ["cgst_amount"], target_name="cgst_amount", required=False)
        self._resolve_column(df, ["sgst_amount"], target_name="sgst_amount", required=False)
        self._resolve_column(df, ["igst_amount"], target_name="igst_amount", required=False)
        self._resolve_column(df, ["cgst_rate", "cgst_percent"], target_name="cgst_rate", required=False)
        self._resolve_column(df, ["sgst_rate", "sgst_percent"], target_name="sgst_rate", required=False)
        self._resolve_column(df, ["igst_rate", "igst_percent"], target_name="igst_rate", required=False)

        if "supplier_name" not in df.columns:
            df["supplier_name"] = ""

        if "invoice_date" not in df.columns:
            df["invoice_date"] = pd.NaT

        numeric_columns = [
            "taxable_value",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "cgst_rate",
            "sgst_rate",
            "igst_rate",
        ]
        df = self._prepare_numeric_columns(df, numeric_columns)

        df["expected_cgst_amount"] = GSTValidator.calculate_tax_amount(
            df["taxable_value"], df["cgst_rate"]
        )
        df["expected_sgst_amount"] = GSTValidator.calculate_tax_amount(
            df["taxable_value"], df["sgst_rate"]
        )
        df["expected_igst_amount"] = GSTValidator.calculate_tax_amount(
            df["taxable_value"], df["igst_rate"]
        )

        aggregated_df = (
            df.groupby(["gstin", "invoice_number"], as_index=False, sort=False)
            .agg(
                {
                    "taxable_value": "sum",
                    "cgst_amount": "sum",
                    "sgst_amount": "sum",
                    "igst_amount": "sum",
                    "supplier_name": "first",
                    "invoice_date": "first",
                    "expected_cgst_amount": "sum",
                    "expected_sgst_amount": "sum",
                    "expected_igst_amount": "sum",
                }
            )
        )

        aggregated_df["date"] = aggregated_df["invoice_date"]
        self.purchase_df = aggregated_df

    def validate_tax(self):
        if self.purchase_df is None:
            raise ValueError("No purchase data available. Call aggregate_invoice_totals() first.")

        df = self.purchase_df.copy()
        df = self._prepare_numeric_columns(
            df,
            [
                "taxable_value",
                "cgst_amount",
                "sgst_amount",
                "igst_amount",
                "expected_cgst_amount",
                "expected_sgst_amount",
                "expected_igst_amount",
            ],
        )

        cgst_diff = (df["expected_cgst_amount"] - df["cgst_amount"]).abs()
        sgst_diff = (df["expected_sgst_amount"] - df["sgst_amount"]).abs()
        igst_diff = (df["expected_igst_amount"] - df["igst_amount"]).abs()

        invalid_mask = (cgst_diff > 10) | (sgst_diff > 10) | (igst_diff > 10)
        self._append_exceptions(df.loc[invalid_mask], "INVALID_TAX")

        valid_df = df.loc[~invalid_mask].copy()
        valid_df.drop(
            columns=[
                "expected_cgst_amount",
                "expected_sgst_amount",
                "expected_igst_amount",
            ],
            inplace=True,
            errors="ignore",
        )
        self.purchase_df = valid_df

    def apply_supplier_mapping(self):
        if self.purchase_df is None:
            raise ValueError("No purchase data available. Call aggregate_invoice_totals() first.")

        df = self.purchase_df.copy()
        if "supplier_name" not in df.columns:
            df["supplier_name"] = ""

        try:
            if self.supplier_master.master_df is None:
                self.supplier_master.load_master()
            master_df = self.supplier_master.master_df.copy()
            master_df = ExcelReader.normalize_columns(master_df)
            if "gstin" not in master_df.columns:
                raise ValueError("Supplier master is missing gstin column.")
            if "supplier_name_final" not in master_df.columns:
                master_df["supplier_name_final"] = ""
            master_df["gstin"] = master_df["gstin"].fillna("").astype(str).str.strip().str.upper()
            master_df["supplier_name_final"] = (
                master_df["supplier_name_final"].fillna("").astype(str).str.strip()
            )
            master_map = (
                master_df[["gstin", "supplier_name_final"]]
                .drop_duplicates(subset=["gstin"], keep="first")
                .rename(columns={"supplier_name_final": "supplier_name_master"})
            )
        except Exception:
            master_map = pd.DataFrame(columns=["gstin", "supplier_name_master"])

        merged_df = df.merge(master_map, on="gstin", how="left")
        supplier_found = merged_df["supplier_name_master"].notna()
        merged_df["supplier_name_master"] = merged_df["supplier_name_master"].fillna("").astype(str)

        merged_df["supplier_name_final"] = merged_df["supplier_name_master"].where(
            merged_df["supplier_name_master"].str.strip().ne(""),
            merged_df["supplier_name"],
        )
        merged_df["supplier_warning"] = supplier_found.map(
            {True: "", False: "NOT_IN_MASTER"}
        )
        merged_df.drop(columns=["supplier_name_master"], inplace=True, errors="ignore")

        self.purchase_df = merged_df

    def process(self):
        self.load_data()
        self.normalize_columns()
        self.validate_gstin()
        self.validate_invoice_fields()
        self.validate_dates()
        self.aggregate_invoice_totals()
        self.validate_tax()
        self.purchase_df = self.gst_engine.process(self.purchase_df)
        self.apply_supplier_mapping()

        return self.purchase_df, self.exceptions_df
