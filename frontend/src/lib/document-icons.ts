import { FileImage, FileJson, FileSpreadsheet, FileText, FileType2 } from "../components/icons";

export const KIND_ICON: Record<string, typeof FileText> = {
  text: FileText, csv: FileSpreadsheet, xlsx: FileSpreadsheet, json: FileJson, hl7: FileType2, pdf: FileType2, image: FileImage,
};
