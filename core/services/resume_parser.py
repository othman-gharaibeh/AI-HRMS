

class ResumeParser:
    @staticmethod
    def extract_text(file_field):

        name = (getattr(file_field, 'name', '') or "").lower()

        try:
            if name.endswith('.pdf'):
                return ResumeParser._extract_pdf(file_field)
            if name.endswith('.docx'):
                return ResumeParser._extract_docx(file_field)
            
            file_field.open('rb')
            data = file_field.read()
            file_field.close()
            return data.decode('utf-8', errors='ignore')
        except Exception as e:
            raise ValueError(f"Could not read resume file: {e}") from e

    @staticmethod
    def _extract_pdf(file_field):
        import pdfplumber
        text_parts = []
        file_field.open('rb')
        with pdfplumber.open(file_field) as pdf:
            for page in pdf.pages:
                text_parts.append(page.extract_text() or "")
            file_field.close()
        return "\n".join(text_parts).strip()

    @staticmethod
    def _extract_docx(file_field) -> str:
        import docx
        file_field.open("rb")
        document = docx.Document(file_field)
        file_field.close()
        return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
    