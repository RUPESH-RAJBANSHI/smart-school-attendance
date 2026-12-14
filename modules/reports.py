from datetime import date, timedelta
from io import BytesIO
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)
from sqlalchemy import or_

from database.connection import SessionLocal
from database.models import Attendance, Student

REPORT_COLUMNS = [
    "Student ID",
    "Name",
    "Class",
    "Date",
    "Time",
    "Status",
]
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _spreadsheet_safe_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    safe_rows = []
    for row in rows:
        safe_row = {}
        for column in REPORT_COLUMNS:
            value = row[column]
            safe_row[column] = (
                f"'{value}"
                if value.startswith(FORMULA_PREFIXES)
                else value
            )
        safe_rows.append(safe_row)
    return safe_rows


def build_excel_report(rows: list[dict[str, str]]) -> bytes:
    output = BytesIO()
    pd.DataFrame(_spreadsheet_safe_rows(rows), columns=REPORT_COLUMNS).to_excel(
        output,
        index=False,
        engine="openpyxl",
    )
    return output.getvalue()


def build_pdf_report(rows: list[dict[str, str]], title: str) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=24,
        leftMargin=24,
        topMargin=24,
        bottomMargin=24,
    )
    styles = getSampleStyleSheet()
    table_data = [REPORT_COLUMNS]
    table_data.extend(
        [
            [
                row["Student ID"],
                row["Name"],
                row["Class"],
                row["Date"],
                row["Time"],
                row["Status"],
            ]
            for row in rows
        ]
    )
    table = LongTable(
        table_data,
        repeatRows=1,
        colWidths=[95, 155, 90, 75, 90, 70],
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183153")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C8D1E0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")]),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    document.build(
        [
            Paragraph(escape(title), styles["Title"]),
            Spacer(1, 12),
            table,
        ]
    )
    return output.getvalue()


def _report_dates(period: str) -> tuple[date, date]:
    today = date.today()
    if period == "Daily":
        return today, today
    if period == "Weekly":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if period == "Monthly":
        start = today.replace(day=1)
        if start.month == 12:
            next_month = start.replace(year=start.year + 1, month=1)
        else:
            next_month = start.replace(month=start.month + 1)
        return start, next_month - timedelta(days=1)
    raise ValueError(f"Unknown attendance report period: {period}")


def _load_report_rows(
    start_date: date,
    end_date: date,
    search: str,
    class_name: str | None,
    status: str | None,
) -> list[dict[str, str]]:
    db = SessionLocal()
    try:
        query = (
            db.query(Attendance, Student)
            .join(Student, Attendance.student_id == Student.id)
            .filter(
                Attendance.attendance_date >= start_date,
                Attendance.attendance_date <= end_date,
            )
        )
        if search.strip():
            search_term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Student.student_code.ilike(search_term),
                    Student.full_name.ilike(search_term),
                )
            )
        if class_name and class_name != "All classes":
            query = query.filter(Student.class_name == class_name)
        if status and status != "All statuses":
            query = query.filter(Attendance.status == status)

        records = query.order_by(
            Attendance.attendance_date.desc(),
            Attendance.attendance_time.desc(),
        ).all()
        return [
            {
                "Student ID": student.student_code,
                "Name": student.full_name,
                "Class": student.class_name,
                "Date": attendance.attendance_date.isoformat(),
                "Time": attendance.attendance_time.strftime("%I:%M:%S %p"),
                "Status": attendance.status,
            }
            for attendance, student in records
        ]
    finally:
        db.close()


def render_reports_page() -> None:
    st.title("Attendance reports")
    period = st.selectbox(
        "Date range",
        ["Daily", "Weekly", "Monthly", "Custom"],
    )
    if period == "Custom":
        today = date.today()
        first_col, second_col = st.columns(2)
        with first_col:
            start_date = st.date_input(
                "Start date",
                value=today.replace(day=1),
                key="report_start_date",
            )
        with second_col:
            end_date = st.date_input(
                "End date",
                value=today,
                key="report_end_date",
            )
    else:
        start_date, end_date = _report_dates(period)
        st.caption(
            f"Showing {start_date.isoformat()} through {end_date.isoformat()}."
        )

    filter_col1, filter_col2, filter_col3 = st.columns(3)
    with filter_col1:
        search = st.text_input("Search student name or ID")
    with filter_col2:
        db = SessionLocal()
        try:
            class_names = [
                row[0]
                for row in db.query(Student.class_name)
                .distinct()
                .order_by(Student.class_name)
                .all()
            ]
        finally:
            db.close()
        selected_class = st.selectbox(
            "Class",
            ["All classes"] + class_names,
        )
    with filter_col3:
        selected_status = st.selectbox(
            "Status",
            ["All statuses", "Present", "Absent", "Late", "Leave", "Sick"],
        )

    if start_date > end_date:
        st.error("The start date must be on or before the end date.")
        return

    rows = _load_report_rows(
        start_date,
        end_date,
        search,
        selected_class,
        selected_status,
    )
    if not rows:
        st.info("No attendance records match these filters.")
        return

    present_count = sum(row["Status"] == "Present" for row in rows)
    st.metric("Matching attendance records", len(rows))
    st.caption(f"Present: {present_count} | Other statuses: {len(rows) - present_count}")
    st.dataframe(pd.DataFrame(rows, columns=REPORT_COLUMNS), hide_index=True)

    range_label = f"{start_date.isoformat()}_{end_date.isoformat()}"
    csv_bytes = pd.DataFrame(
        _spreadsheet_safe_rows(rows),
        columns=REPORT_COLUMNS,
    ).to_csv(
        index=False
    ).encode("utf-8-sig")
    st.download_button(
        "Download CSV",
        data=csv_bytes,
        file_name=f"attendance_{range_label}.csv",
        mime="text/csv",
    )
    st.download_button(
        "Download Excel",
        data=build_excel_report(rows),
        file_name=f"attendance_{range_label}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.download_button(
        "Download PDF",
        data=build_pdf_report(
            rows,
            f"Attendance report: {start_date.isoformat()} to {end_date.isoformat()}",
        ),
        file_name=f"attendance_{range_label}.pdf",
        mime="application/pdf",
    )
