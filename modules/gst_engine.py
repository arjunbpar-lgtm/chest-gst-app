import pandas as pd
import numpy as np


class GSTEngine:
    """
    GST Decision Engine for determining tax type and validating correctness.
    
    Responsibilities:
    - Determine tax type (IGST vs CGST+SGST) based on amounts
    - Validate correctness using GSTIN state logic
    - Return structured results for XML generation
    - Does NOT modify input data
    - Does NOT depend on Tally or XML layer
    """
    
    def __init__(self, company_gstin: str):
        """
        Initialize GST Engine with company GSTIN.
        
        Args:
            company_gstin: Company GSTIN string
            
        Raises:
            ValueError: If company_gstin is None or not 15 characters
        """
        if company_gstin is None or len(company_gstin.strip()) != 15:
            raise ValueError("Invalid company GSTIN")
        self.company_gstin = company_gstin.strip()
        self.company_state_code = self._extract_state_code(self.company_gstin)
    
    def process(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Process DataFrame to determine tax type and validate GST correctness.
        
        Args:
            df: pandas DataFrame with columns:
                - gstin (supplier GSTIN)
                - taxable_value
                - cgst_amount
                - sgst_amount
                - igst_amount
                
        Returns:
            DataFrame with additional columns:
                - tax_type ("IGST" or "CGST_SGST")
                - supplier_state_code
                - company_state_code
                - gst_warning (string or None)
                - effective_cgst_amount (CGST_SGST only, else 0)
                - effective_sgst_amount (CGST_SGST only, else 0)
                - effective_igst_amount (IGST only, else 0)
        """
        # Debug output
        print("GST Engine processed rows:", len(df))
        
        # Create a copy to avoid modifying input data
        result_df = df.copy()
        
        # Extract supplier state code from GSTIN using vectorized operations
        gstin_str = result_df['gstin'].astype(str).str.strip()
        result_df['supplier_state_code'] = gstin_str.str[:2]
        # Set to None for invalid GSTINs (length != 15 or originally null/NaN)
        result_df.loc[(result_df['gstin'].isna()) | (gstin_str.str.len() != 15), 'supplier_state_code'] = None
        
        # Add company state code (same for all rows)
        result_df['company_state_code'] = self.company_state_code
        
        # Determine tax type using DATA FIRST approach with NO_TAX handling
        conditions = [
            result_df['igst_amount'] > 0,
            (result_df['cgst_amount'] > 0) | (result_df['sgst_amount'] > 0)
        ]
        choices = ["IGST", "CGST_SGST"]
        result_df['tax_type'] = np.select(conditions, choices, default="NO_TAX")
        
        # Initialize warning column
        result_df['gst_warning'] = None
        
        # Safe GSTIN handling for validation
        gstin_str = result_df['gstin'].astype(str).str.strip()
        
        # Validation logic
        # Check for invalid GSTIN first
        invalid_gstin_mask = (
            result_df['gstin'].isna() | 
            (gstin_str.str.len() != 15)
        )
        result_df.loc[invalid_gstin_mask, 'gst_warning'] = "INVALID_GSTIN"
        
        # For valid GSTINs, check state-based warnings (only where no warning yet)
        valid_gstin_mask = ~invalid_gstin_mask
        no_warning_mask = result_df['gst_warning'].isna()
        
        # Same state AND tax_type == IGST -> INTRA_STATE_WITH_IGST
        same_state_mask = (
            valid_gstin_mask & 
            no_warning_mask &
            (result_df['supplier_state_code'] == result_df['company_state_code']) &
            (result_df['tax_type'] == "IGST")
        )
        result_df.loc[same_state_mask, 'gst_warning'] = "INTRA_STATE_WITH_IGST"
        
        # Different state AND tax_type == CGST_SGST -> INTER_STATE_WITH_CGST
        different_state_mask = (
            valid_gstin_mask & 
            no_warning_mask &
            (result_df['supplier_state_code'] != result_df['company_state_code']) &
            (result_df['tax_type'] == "CGST_SGST")
        )
        result_df.loc[different_state_mask, 'gst_warning'] = "INTER_STATE_WITH_CGST"
        
        # Determine effective tax values based on tax_type
        # IGST → zero out CGST/SGST; CGST_SGST → zero out IGST; NO_TAX → zero all
        result_df['effective_cgst_amount'] = np.where(
            result_df['tax_type'] == "CGST_SGST",
            result_df['cgst_amount'],
            0.0
        )
        result_df['effective_sgst_amount'] = np.where(
            result_df['tax_type'] == "CGST_SGST",
            result_df['sgst_amount'],
            0.0
        )
        result_df['effective_igst_amount'] = np.where(
            result_df['tax_type'] == "IGST",
            result_df['igst_amount'],
            0.0
        )
        
        return result_df
    
    def _extract_state_code(self, gstin: str) -> str:
        """
        Extract state code from GSTIN (first 2 digits).
        
        Args:
            gstin: GSTIN string
            
        Returns:
            State code as string, or None if invalid
        """
        if pd.isna(gstin) or not isinstance(gstin, str):
            return None
        gstin_clean = gstin.strip()
        if len(gstin_clean) >= 2:
            return gstin_clean[:2]
        return None