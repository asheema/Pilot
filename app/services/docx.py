from pathlib import Path
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from datetime import datetime
from app.config import settings

class ProposalDocument:
    def build(self,session_id,client_name,sections,qa_issues=None):
        Path(settings.output_dir).mkdir(parents=True,exist_ok=True)
        doc=Document(); sec=doc.sections[0]
        sec.top_margin=Inches(.7); sec.bottom_margin=Inches(.7); sec.left_margin=Inches(.85); sec.right_margin=Inches(.85)
        styles=doc.styles
        styles['Normal'].font.name='Aptos'; styles['Normal'].font.size=Pt(10)
        styles['Title'].font.name='Aptos Display'; styles['Title'].font.size=Pt(30); styles['Title'].font.color.rgb=RGBColor(31,78,121)
        styles['Heading 1'].font.color.rgb=RGBColor(31,78,121)
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r=p.add_run('CLIENT PROPOSAL'); r.bold=True; r.font.size=Pt(12); r.font.color.rgb=RGBColor(91,155,213)
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r=p.add_run(client_name or 'Client name to confirm'); r.bold=True; r.font.size=Pt(28); r.font.color.rgb=RGBColor(31,78,121)
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        p.add_run('Prepared '+datetime.now().strftime('%d %B %Y')).italic=True
        doc.add_page_break()
        for title,body in sections.items():
            if title.lower()=='cover': continue
            doc.add_heading(title,level=1)
            for para in str(body).split('\n'):
                if para.strip(): doc.add_paragraph(para.strip())
        if qa_issues:
            doc.add_page_break(); doc.add_heading('Internal review notes — resolve before sending',level=1)
            doc.add_paragraph('The following checks require consultant attention. Remove this page from the client-facing version after resolution.')
            for issue in qa_issues: doc.add_paragraph(issue,style='List Bullet')
        footer=sec.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
        footer.add_run('CONFIDENTIAL • Prepared for discussion; scope and commercial terms subject to confirmation').font.size=Pt(8)
        path=str(Path(settings.output_dir)/f'proposal_{session_id[:8]}.docx'); doc.save(path); return path

docx_service=ProposalDocument()
