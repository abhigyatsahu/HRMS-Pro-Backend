import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_payslip_pdf_bytes(payslip):
    """Render a formatted PDF payslip document using ReportLab."""
    record = payslip.payroll_record
    period = record.payroll_period
    employee = record.employee
    organization = period.organization

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Payslip {payslip.payslip_number}",
    )

    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{organization.name}</b>", styles["Title"]),
        Paragraph(
            f"Payslip #{payslip.payslip_number} &mdash; {period.month:02d}/{period.year}",
            styles["Heading2"],
        ),
        Spacer(1, 8),
    ]

    info_rows = [
        ["Employee Name", employee.full_name, "Employee Code", employee.employee_code],
        [
            "Department",
            employee.department.name if employee.department else "-",
            "Designation",
            employee.designation.name if employee.designation else "-",
        ],
        [
            "Payment Status",
            record.payment_status,
            "Currency",
            record.currency,
        ],
        [
            "Generated At",
            payslip.generated_at.strftime("%Y-%m-%d %H:%M UTC"),
            "Paid At",
            record.paid_at.strftime("%Y-%m-%d %H:%M UTC") if record.paid_at else "-",
        ],
    ]

    info_table = Table(info_rows, colWidths=[35 * mm, 52 * mm, 35 * mm, 52 * mm])
    info_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
                ("BACKGROUND", (2, 0), (2, -1), colors.whitesmoke),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.extend([info_table, Spacer(1, 14)])

    salary_rows = [
        ["Component", f"Amount ({record.currency})"],
        ["Basic Salary", f"{record.basic_salary:.2f}"],
        ["House Rent Allowance (HRA)", f"{record.hra:.2f}"],
        ["Other Allowances", f"{record.other_allowances:.2f}"],
        ["Gross Salary", f"{record.gross_salary:.2f}"],
        ["Other Deductions", f"-{record.other_deductions:.2f}"],
        ["Net Salary Payable", f"{record.net_salary:.2f}"],
    ]

    salary_table = Table(salary_rows, colWidths=[114 * mm, 60 * mm])
    salary_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 4), (-1, 4), "Helvetica-Bold"),
                ("BACKGROUND", (0, 6), (-1, 6), colors.HexColor("#f1f5f9")),
                ("FONTNAME", (0, 6), (-1, 6), "Helvetica-Bold"),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.extend(
        [
            salary_table,
            Spacer(1, 16),
            Paragraph(
                "<i>This is a system-generated payslip and does not require a physical signature.</i>",
                styles["Normal"],
            ),
        ]
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
