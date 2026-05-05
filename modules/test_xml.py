from modules.purchase_module import PurchaseProcessor
from modules.xml_generator import TallyXMLGenerator


def main():
    processor = PurchaseProcessor("input/test.xlsx")
    purchase_df, exceptions_df = processor.process()

    xml_generator = TallyXMLGenerator()
    output_file_path = xml_generator.generate_purchase_xml(purchase_df)

    print("Number of vouchers:", xml_generator.last_generated_count)
    print("XML file path:", output_file_path)


if __name__ == "__main__":
    main()
