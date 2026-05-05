import pandas as pd

class SupplierMaster:
    def __init__(self, file_path):
        self.file_path = file_path
        self.master_df = None
        self.state_map_df = None

    def load_master(self):
        """Read Excel file and load master and state_map sheets."""
        self.master_df = pd.read_excel(self.file_path, sheet_name='master')
        self.state_map_df = pd.read_excel(self.file_path, sheet_name='state_map')

    def extract_state_code(self, gstin):
        """Return first 2 digits of GSTIN."""
        return gstin[:2] if gstin and len(gstin) >= 2 else ''

    def enrich_with_state(self):
        """Add state_code column and map to state_name using state_map_df."""
        if self.master_df is None:
            raise ValueError("Master data not loaded. Call load_master() first.")
        
        # Extract state code from GSTIN
        self.master_df['state_code'] = self.master_df['gstin'].apply(self.extract_state_code)
        
        # Create mapping from state_code to state_name
        state_map = dict(zip(self.state_map_df['state_code'], self.state_map_df['state_name']))
        
        # Map state_code to state_name
        self.master_df['state_name'] = self.master_df['state_code'].map(state_map)

    def generate_template(self, purchase_df):
        """
        Extract unique gstin + supplier_name from purchase_df and create template.
        
        Args:
            purchase_df: DataFrame containing purchase data with gstin and supplier_name columns
            
        Returns:
            None (saves template to supplier_master_template.xlsx)
        """
        # Extract unique gstin and supplier_name combinations
        unique_suppliers = purchase_df[['gstin', 'supplier_name']].drop_duplicates()
        
        # Create template DataFrame
        template_df = pd.DataFrame()
        template_df['gstin'] = unique_suppliers['gstin']
        template_df['supplier_name_raw'] = unique_suppliers['supplier_name']
        template_df['supplier_name_final'] = ''  # Empty as per requirement
        template_df['state_code'] = template_df['gstin'].apply(self.extract_state_code)
        
        # Map state_code to state_name if state_map_df is available
        if self.state_map_df is not None:
            state_map = dict(zip(self.state_map_df['state_code'], self.state_map_df['state_name']))
            template_df['state_name'] = template_df['state_code'].map(state_map)
        else:
            template_df['state_name'] = ''
            
        template_df['supplier_type'] = ''  # Empty as per requirement
        
        # Save to Excel
        template_df.to_excel('supplier_master_template.xlsx', index=False)

    def import_updates(self, updated_df):
        """
        Update master_df using gstin as key for rows where supplier_name_final is not empty.
        
        Args:
            updated_df: DataFrame containing updates with gstin and supplier_name_final columns
            
        Returns:
            dict: Counts of total, updated, and pending records
        """
        if self.master_df is None:
            raise ValueError("Master data not loaded. Call load_master() first.")
        
        # Filter rows where supplier_name_final is not empty
        updates_to_apply = updated_df[updated_df['supplier_name_final'].notna() & 
                                      (updated_df['supplier_name_final'] != '')]
        
        total = len(updates_to_apply)
        updated = 0
        pending = 0
        
        # Create a copy of master_df to avoid warnings
        master_copy = self.master_df.copy()
        
        for _, row in updates_to_apply.iterrows():
            gstin = row['gstin']
            new_name = row['supplier_name_final']
            
            # Find matching gstin in master_df
            mask = master_copy['gstin'] == gstin
            if mask.any():
                # Update the supplier_name_final
                master_copy.loc[mask, 'supplier_name_final'] = new_name
                updated += 1
            else:
                pending += 1
        
        # Update the instance's master_df
        self.master_df = master_copy
        
        return {
            'total': total,
            'updated': updated,
            'pending': pending
        }

    def get_supplier_name(self, gstin, raw_name):
        """
        Get supplier name from master_df if gstin exists, otherwise return raw_name.
        
        Args:
            gstin: GSTIN to look up
            raw_name: Raw supplier name to return if gstin not found
            
        Returns:
            tuple: (supplier_name, warning_flag) where warning_flag is True if gstin not found
        """
        if self.master_df is None:
            raise ValueError("Master data not loaded. Call load_master() first.")
        
        # Look for gstin in master_df
        match = self.master_df[self.master_df['gstin'] == gstin]
        
        if not match.empty:
            # Return supplier_name_final if available, otherwise raw_name
            supplier_name = match.iloc[0]['supplier_name_final']
            if pd.isna(supplier_name) or supplier_name == '':
                supplier_name = raw_name
            return supplier_name, False
        else:
            # gstin not found, return raw_name and flag warning
            return raw_name, True