import io

import docx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

RESUME = """RAVI KUMAR
Senior Python Developer
Hyderabad, India | +91 98765 43210 | ravi.k@example.com | linkedin.com/in/ravik

Professional Summary
Backend developer who builds payment systems.

Work Experience
Senior Python Developer | Acme Payments Pvt Ltd | Jan 2022 - Dec 2024
- Built Django and PostgreSQL services for banking clients, cut latency by 40%.
- Led a team of 4.
Software Engineer
Globex Technologies, Pune
01/2020 - 12/2021
- Developed Flask REST APIs and Celery workers for fintech banking payments.

Education
B.Tech in Computer Science, JNTU University, 2019

Technical Skills
Languages: Python, SQL, JavaScript
Tools: Docker, AWS, Git, Odoo

Certifications
AWS Certified Developer Associate
"""

JD = """About the role
You will build payment services used by banks.

Requirements:
- 4 to 7 years of experience in backend development
- Strong Python and Django
- PostgreSQL and REST APIs
- Bachelor's degree in Computer Science

Nice to have:
- Kafka, Kubernetes
"""


def pdf(text=RESUME) -> bytes:
    out = io.BytesIO()
    c = Canvas(out, pagesize=A4)
    y = 800
    for line in text.split("\n"):
        c.drawString(50, y, line)
        y -= 15
    c.save()
    return out.getvalue()


def word(text=RESUME) -> bytes:
    d = docx.Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()
