import os
import xml.etree.ElementTree as ET
from datetime import datetime

import pandas as pd


class TallyXMLGenerator:
    CGST_SGST_SLABS = [2.5, 6, 9, 14]
    IGST_SLABS = [5, 12, 18, 28]
    PURCHASE_LEDGER_NAME = "Purchase"
    ACCOUNTING_VOUCHER_VIEW = "Accounting Voucher View"

    def __init__(self, company_state_code=None, known_ledgers=None):
        env_company_state = os.getenv("COMPANY_STATE_CODE", "").strip()
        self.company_state_code = (
            str(company_state_code).strip()
            if company_state_code is not None
            else env_company_state
        )
        self.known_ledgers = {
            str(ledger).strip() for ledger in (known_ledgers or []) if str(ledger).strip()
        }
        self.last_generated_count = 0
        self.last_skipped_count = 0

    def _to_number(self, value):
        return pd.to_numeric(pd.Series([value]), errors="coerce").fillna(0.0).iloc[0]

    def _round_amount(self, value):
        return round(self._to_number(value), 2)

    def _format_date(self, value):
        parsed_date = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed_date):
            parsed_date = pd.Timestamp.now()
        return parsed_date.strftime("%Y%m%d")

    def _format_text(self, value, default=""):
        if pd.isna(value):
            return default
        text = str(value).strip()
        return text if text else default

    def _format_amount(self, value):
        return f"{round(value, 2):.2f}"

    def _calculate_rate(self, tax_amount, taxable_value):
        tax_amount = self._round_amount(tax_amount)
        taxable_value = self._round_amount(taxable_value)
        if taxable_value == 0:
            return 0.0
        return round((tax_amount / taxable_value) * 100, 2)

    def _normalize_rate(self, rate, slabs):
        rate = self._round_amount(rate)
        return min(slabs, key=lambda slab: abs(slab - rate))

    def _format_rate_label(self, rate):
        normalized_rate = self._round_amount(rate)
        if float(normalized_rate).is_integer():
            return str(int(normalized_rate))
        return f"{normalized_rate:.1f}".rstrip("0").rstrip(".")

    def _build_tax_ledger_name(self, tax_type, tax_amount, taxable_value):
        raw_rate = self._calculate_rate(tax_amount, taxable_value)
        if tax_type in {"CGST", "SGST"}:
            normalized_rate = self._normalize_rate(raw_rate, self.CGST_SGST_SLABS)
        else:
            normalized_rate = self._normalize_rate(raw_rate, self.IGST_SLABS)
        return raw_rate, f"{tax_type} {self._format_rate_label(normalized_rate)}%"

    def _extract_state_code(self, gstin):
        gstin_text = self._format_text(gstin)
        if len(gstin_text) == 15 and gstin_text[:2].isdigit():
            return gstin_text[:2]
        return ""

    def _determine_tax_mode(self, supplier_state_code, cgst_amount, sgst_amount, igst_amount):
        has_local_tax = cgst_amount > 0 or sgst_amount > 0
        has_igst = igst_amount > 0
        if self.company_state_code and supplier_state_code:
            return "intra" if supplier_state_code == self.company_state_code else "inter"
        if has_igst and not has_local_tax:
            return "inter"
        return "intra"

    def _build_effective_tax_values(self, supplier_state_code, cgst_amount, sgst_amount, igst_amount):
        tax_mode = self._determine_tax_mode(
            supplier_state_code,
            cgst_amount,
            sgst_amount,
            igst_amount,
        )
        if tax_mode == "intra":
            return (
                self._round_amount(cgst_amount),
                self._round_amount(sgst_amount),
                0.0,
            )
        return (
            0.0,
            0.0,
            self._round_amount(igst_amount),
        )

    def _collect_required_ledgers(self, df):
        required_ledgers = {self.PURCHASE_LEDGER_NAME}
        for row in df.itertuples(index=False):
            gstin = self._format_text(getattr(row, "gstin", ""))
            invoice_number = self._format_text(getattr(row, "invoice_number", ""))
            taxable_value = self._round_amount(getattr(row, "taxable_value", 0))
            if len(gstin) != 15 or not invoice_number or taxable_value <= 0:
                continue

            supplier_name = self._format_text(
                getattr(row, "supplier_name_final", getattr(row, "supplier_name", "")),
                default="Unknown Supplier",
            )
            required_ledgers.add(supplier_name)

            supplier_state_code = self._extract_state_code(gstin)
            cgst_amount = self._round_amount(getattr(row, "cgst_amount", 0))
            sgst_amount = self._round_amount(getattr(row, "sgst_amount", 0))
            igst_amount = self._round_amount(getattr(row, "igst_amount", 0))
            effective_cgst, effective_sgst, effective_igst = self._build_effective_tax_values(
                supplier_state_code,
                cgst_amount,
                sgst_amount,
                igst_amount,
            )

            if effective_cgst > 0:
                _, cgst_ledger_name = self._build_tax_ledger_name(
                    "CGST",
                    effective_cgst,
                    taxable_value,
                )
                required_ledgers.add(cgst_ledger_name)
            if effective_sgst > 0:
                _, sgst_ledger_name = self._build_tax_ledger_name(
                    "SGST",
                    effective_sgst,
                    taxable_value,
                )
                required_ledgers.add(sgst_ledger_name)
            if effective_igst > 0:
                _, igst_ledger_name = self._build_tax_ledger_name(
                    "IGST",
                    effective_igst,
                    taxable_value,
                )
                required_ledgers.add(igst_ledger_name)

        return required_ledgers

    def _warn_missing_ledgers(self, required_ledgers):
        missing_ledgers = sorted(
            ledger for ledger in required_ledgers if ledger not in self.known_ledgers
        )
        for ledger_name in missing_ledgers:
            print(f"Ledger will be created in Tally: {ledger_name}")

    def _get_signed_amount(self, amount, entry_kind):
        normalized_amount = abs(self._round_amount(amount))
        if entry_kind == "debit":
            return -normalized_amount
        if entry_kind == "credit":
            return normalized_amount
        raise ValueError(f"Unsupported entry kind: {entry_kind}")

    def _add_ledger_entry(self, voucher, ledger_name, amount, entry_kind, is_party=False):
        signed_amount = self._get_signed_amount(amount, entry_kind)
        is_deemed_positive = "Yes" if entry_kind == "debit" else "No"

        ledger_entry = ET.SubElement(voucher, "LEDGERENTRIES.LIST")
        ET.SubElement(ledger_entry, "LEDGERNAME").text = ledger_name
        ET.SubElement(ledger_entry, "ISDEEMEDPOSITIVE").text = is_deemed_positive
        if is_party:
            ET.SubElement(ledger_entry, "ISPARTYLEDGER").text = "Yes"
            ET.SubElement(ledger_entry, "ISLASTDEEMEDPOSITIVE").text = is_deemed_positive
        ET.SubElement(ledger_entry, "AMOUNT").text = self._format_amount(signed_amount)

    def generate_purchase_xml(self, df):
        if df is None or df.empty:
            raise ValueError("No purchase rows available for XML generation.")

        print("Rows received:", len(df))

        required_ledgers = self._collect_required_ledgers(df)
        self._warn_missing_ledgers(required_ledgers)

        envelope = ET.Element("ENVELOPE")
        header = ET.SubElement(envelope, "HEADER")
        ET.SubElement(header, "TALLYREQUEST").text = "Import Data"

        body = ET.SubElement(envelope, "BODY")
        import_data = ET.SubElement(body, "IMPORTDATA")
        request_desc = ET.SubElement(import_data, "REQUESTDESC")
        ET.SubElement(request_desc, "REPORTNAME").text = "Vouchers"
        request_data = ET.SubElement(import_data, "REQUESTDATA")

        generated_count = 0
        skipped_count = 0

        for row in df.itertuples(index=False):
            gstin = self._format_text(getattr(row, "gstin", ""))
            invoice_number = self._format_text(getattr(row, "invoice_number", ""))
            taxable_value = self._round_amount(getattr(row, "taxable_value", 0))

            if taxable_value <= 0:
                print(f"Skipping voucher due to non-positive taxable value: {invoice_number or 'UNKNOWN'}")
                skipped_count += 1
                continue
            if len(gstin) != 15:
                print(f"Skipping voucher due to invalid GSTIN: {invoice_number or 'UNKNOWN'}")
                skipped_count += 1
                continue
            if not invoice_number:
                print("Skipping voucher due to empty invoice number")
                skipped_count += 1
                continue

            supplier_name = self._format_text(
                getattr(row, "supplier_name_final", getattr(row, "supplier_name", "")),
                default="Unknown Supplier",
            )
            voucher_date = getattr(row, "date", getattr(row, "invoice_date", None))
            supplier_state_code = self._extract_state_code(gstin)
            cgst_amount = self._round_amount(getattr(row, "cgst_amount", 0))
            sgst_amount = self._round_amount(getattr(row, "sgst_amount", 0))
            igst_amount = self._round_amount(getattr(row, "igst_amount", 0))

            effective_cgst, effective_sgst, effective_igst = self._build_effective_tax_values(
                supplier_state_code,
                cgst_amount,
                sgst_amount,
                igst_amount,
            )
            gross_total = round(
                taxable_value + effective_cgst + effective_sgst + effective_igst,
                2,
            )

            cgst_rate, cgst_ledger_name = self._build_tax_ledger_name(
                "CGST",
                effective_cgst,
                taxable_value,
            )
            sgst_rate, sgst_ledger_name = self._build_tax_ledger_name(
                "SGST",
                effective_sgst,
                taxable_value,
            )
            igst_rate, igst_ledger_name = self._build_tax_ledger_name(
                "IGST",
                effective_igst,
                taxable_value,
            )

            print("Voucher:", invoice_number)
            print("Gross total:", gross_total)
            print("CGST rate:", cgst_rate)
            print("SGST rate:", sgst_rate)
            print("IGST rate:", igst_rate)
            print("Supplier:", gross_total)
            print("Purchase:", taxable_value)
            print("CGST:", effective_cgst)
            print("SGST:", effective_sgst)

            debit_total = round(
                taxable_value + effective_cgst + effective_sgst + effective_igst,
                2,
            )
            credit_total = gross_total
            print("Debit total:", debit_total)
            print("Credit total:", credit_total)
            if debit_total != credit_total:
                raise ValueError("Voucher not balanced")

            tally_message = ET.SubElement(
                request_data,
                "TALLYMESSAGE",
                {"xmlns:UDF": "TallyUDF"},
            )
            voucher = ET.SubElement(
                tally_message,
                "VOUCHER",
                {
                    "VCHTYPE": "Purchase",
                    "ACTION": "Create",
                    "OBJVIEW": self.ACCOUNTING_VOUCHER_VIEW,
                },
            )

            ET.SubElement(voucher, "DATE").text = self._format_date(voucher_date)
            ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Purchase"
            ET.SubElement(voucher, "VOUCHERNUMBER").text = invoice_number
            ET.SubElement(voucher, "PERSISTEDVIEW").text = self.ACCOUNTING_VOUCHER_VIEW
            ET.SubElement(voucher, "ISINVOICE").text = "No"
            ET.SubElement(voucher, "PARTYLEDGERNAME").text = supplier_name

            ledger_entries = [
                (supplier_name, gross_total, "credit", True),
                (self.PURCHASE_LEDGER_NAME, taxable_value, "debit", False),
            ]

            if effective_cgst > 0:
                ledger_entries.append((cgst_ledger_name, effective_cgst, "debit", False))

            if effective_sgst > 0:
                ledger_entries.append((sgst_ledger_name, effective_sgst, "debit", False))

            if effective_igst > 0:
                ledger_entries.append((igst_ledger_name, effective_igst, "debit", False))

            signed_total = round(
                sum(self._get_signed_amount(amount, entry_kind) for _, amount, entry_kind, _ in ledger_entries),
                2,
            )
            if signed_total != 0:
                raise ValueError(
                    f"Voucher not balanced after Tally sign mapping for {invoice_number}: {signed_total}"
                )

            for ledger_name, amount, entry_kind, is_party in ledger_entries:
                self._add_ledger_entry(
                    voucher,
                    ledger_name,
                    amount,
                    entry_kind,
                    is_party=is_party,
                )

            generated_count += 1

        self.last_generated_count = generated_count
        self.last_skipped_count = skipped_count

        if generated_count == 0:
            raise ValueError("No valid vouchers available for XML generation.")

        output_dir = os.path.join("output", "xml")
        os.makedirs(output_dir, exist_ok=True)

        file_name = f"purchase_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xml"
        file_path = os.path.join(output_dir, file_name)

        tree = ET.ElementTree(envelope)
        try:
            ET.indent(tree, space="  ")
        except AttributeError:
            pass
        tree.write(file_path, encoding="utf-8", xml_declaration=True)

        return file_path
