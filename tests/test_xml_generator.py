import xml.etree.ElementTree as ET

import pandas as pd

from modules.xml_generator import TallyXMLGenerator


def _parse_single_voucher(xml_path):
    tree = ET.parse(xml_path)
    voucher = tree.getroot().find(".//VOUCHER")
    assert voucher is not None
    return voucher


def _entry_map(voucher):
    return {
        entry.findtext("LEDGERNAME"): entry
        for entry in voucher.findall("LEDGERENTRIES.LIST")
    }


def test_purchase_voucher_uses_accounting_view_and_balanced_signs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    df = pd.DataFrame(
        [
            {
                "gstin": "27ABCDE1234F1Z5",
                "invoice_number": "INV001",
                "supplier_name_final": "ABC Traders",
                "date": "2026-05-01",
                "taxable_value": 1000,
                "cgst_amount": 90,
                "sgst_amount": 90,
                "igst_amount": 0,
                "effective_cgst_amount": 90,
                "effective_sgst_amount": 90,
                "effective_igst_amount": 0,
            }
        ]
    )

    generator = TallyXMLGenerator(company_state_code="27")
    xml_path = generator.generate_purchase_xml(df)
    voucher = _parse_single_voucher(xml_path)
    entries = _entry_map(voucher)

    assert voucher.attrib["OBJVIEW"] == "Accounting Voucher View"
    assert voucher.findtext("PERSISTEDVIEW") == "Accounting Voucher View"
    assert voucher.findtext("ISINVOICE") == "No"
    assert voucher.findtext("PARTYLEDGERNAME") == "ABC Traders"

    supplier_entry = entries["ABC Traders"]
    assert supplier_entry.findtext("ISDEEMEDPOSITIVE") == "No"
    assert supplier_entry.findtext("ISPARTYLEDGER") == "Yes"
    assert supplier_entry.findtext("AMOUNT") == "1180.00"

    purchase_entry = entries["Purchase"]
    assert purchase_entry.findtext("ISDEEMEDPOSITIVE") == "Yes"
    assert purchase_entry.findtext("AMOUNT") == "-1000.00"

    cgst_entry = entries["CGST 9%"]
    assert cgst_entry.findtext("ISDEEMEDPOSITIVE") == "Yes"
    assert cgst_entry.findtext("AMOUNT") == "-90.00"

    sgst_entry = entries["SGST 9%"]
    assert sgst_entry.findtext("ISDEEMEDPOSITIVE") == "Yes"
    assert sgst_entry.findtext("AMOUNT") == "-90.00"

    signed_total = sum(float(entry.findtext("AMOUNT")) for entry in entries.values())
    assert signed_total == 0


def test_purchase_voucher_uses_igst_for_interstate_supplier(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    df = pd.DataFrame(
        [
            {
                "gstin": "29ABCDE1234F1Z5",
                "invoice_number": "INV002",
                "supplier_name_final": "LMN Enterprises",
                "date": "2026-05-03",
                "taxable_value": 1500,
                "cgst_amount": 0,
                "sgst_amount": 0,
                "igst_amount": 270,
                "effective_cgst_amount": 0,
                "effective_sgst_amount": 0,
                "effective_igst_amount": 270,
            }
        ]
    )

    generator = TallyXMLGenerator(company_state_code="27")
    xml_path = generator.generate_purchase_xml(df)
    voucher = _parse_single_voucher(xml_path)
    entries = _entry_map(voucher)

    assert "CGST 9%" not in entries
    assert "SGST 9%" not in entries

    igst_entry = entries["IGST 18%"]
    assert igst_entry.findtext("ISDEEMEDPOSITIVE") == "Yes"
    assert igst_entry.findtext("AMOUNT") == "-270.00"

    supplier_entry = entries["LMN Enterprises"]
    assert supplier_entry.findtext("AMOUNT") == "1770.00"
