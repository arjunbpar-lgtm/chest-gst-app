from modules.purchase_module import PurchaseProcessor
from modules.xml_generator import TallyXMLGenerator

def main():
    processor = PurchaseProcessor("input/test.xlsx")
    purchase_df, exceptions_df = processor.process()

    xml_gen = TallyXMLGenerator()
    path = xml_gen.generate_purchase_xml(purchase_df.head(5))

    print("Rows exported:", len(purchase_df))
    print("Exceptions:", len(exceptions_df))
    print("XML generated at:", path)


if __name__ == "__main__":
    main()
