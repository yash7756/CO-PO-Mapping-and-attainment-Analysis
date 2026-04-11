"""
Reports API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from typing import Optional
import pandas as pd
from io import BytesIO
from datetime import datetime
import numpy as np

from app.models.database import get_db
from app.models.co_po_models import (
    Course, CourseOutcome, LabOutcome, ProgramOutcome,
    COPOMapping, LOPOMapping,
    Assessment, StudentAssessment, AttainmentCalculation,
    Student, EndSemesterExam, EndSemesterResult, EndSemesterAttainment
)
from app.core.security import get_current_user

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper: build LO-PO matrix + attainment section
# ---------------------------------------------------------------------------

def _build_lo_po_section(course_id: int, program_outcomes, db: Session, students=None):
    """Return lab_outcomes list, lo_po_matrix, lo_averages dict, and student_lo_attainment list."""
    lab_outcomes = db.query(LabOutcome).filter(
        LabOutcome.course_id == course_id,
        LabOutcome.is_active == True
    ).order_by(LabOutcome.lo_number).all()

    if not lab_outcomes:
        return [], [], {}, []

    lo_po_matrix = []
    for lo in lab_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(LOPOMapping).filter(
                LOPOMapping.lab_outcome_id == lo.id,
                LOPOMapping.program_outcome_id == po.id
            ).first()
            row.append(mapping.mapping_strength if mapping else 0)
        lo_po_matrix.append(row)

    # Fetch all LO-mapped assessments for this course
    all_assessments = db.query(Assessment).filter(
        Assessment.course_id == course_id
    ).all()

    lo_assessments = []
    for a in all_assessments:
        if a.co_mappings:
            for key in a.co_mappings.keys():
                if key.upper().startswith('LO'):
                    lo_assessments.append(a)
                    break

    # Compute per-student LO attainment
    student_lo_attainment = []
    if students and lo_assessments:
        for student in students:
            student_row = {"student_id": student.student_id, "student_name": student.name}
            for lo in lab_outcomes:
                lo_key = f"LO{lo.lo_number}"
                total_score = max_score = 0
                for assessment in lo_assessments:
                    maps_to_lo = False
                    if assessment.co_mappings:
                        for key in (f"LO-{lo.lo_number}", f"LO{lo.lo_number}",
                                    f"lo-{lo.lo_number}", f"lo{lo.lo_number}"):
                            if key in assessment.co_mappings:
                                maps_to_lo = True
                                break
                    if maps_to_lo:
                        sa = db.query(StudentAssessment).filter(
                            StudentAssessment.assessment_id == assessment.id,
                            StudentAssessment.student_id == student.id
                        ).first()
                        if sa and sa.marks_obtained is not None:
                            total_score += float(sa.marks_obtained)
                            max_score += float(assessment.max_marks)
                student_row[lo_key] = round((total_score / max_score) * 100, 2) if max_score > 0 else 0
            student_lo_attainment.append(student_row)

    # Compute LO averages from student data
    if student_lo_attainment:
        lo_averages = {}
        for lo in lab_outcomes:
            lo_key = f"LO{lo.lo_number}"
            scores = [r[lo_key] for r in student_lo_attainment if r.get(lo_key, 0) > 0]
            lo_averages[lo_key] = round(np.mean(scores), 2) if scores else 0
    else:
        lo_averages = {f"LO{lo.lo_number}": 0 for lo in lab_outcomes}

    return lab_outcomes, lo_po_matrix, lo_averages, student_lo_attainment


# ---------------------------------------------------------------------------
# GET  /courses/{course_id}/attainment-report
# ---------------------------------------------------------------------------

@router.get("/courses/{course_id}/attainment-report")
async def generate_attainment_report(
    course_id: int,
    semester: Optional[str] = None,
    academic_year: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Generate comprehensive CO-PO (and LO-PO) attainment report"""

    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"🔍 Generating attainment report for course {course_id}")

    # ── Course ───────────────────────────────────────────────────────────────
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    logger.info(f"📚 Course: {course.code} - {course.name}")

    # ── Course Outcomes ──────────────────────────────────────────────────────
    course_outcomes = db.query(CourseOutcome).filter(
        CourseOutcome.course_id == course_id,
        CourseOutcome.is_active == True
    ).order_by(CourseOutcome.co_number).all()
    if not course_outcomes:
        raise HTTPException(status_code=404, detail="No course outcomes found")

    # ── Program Outcomes ─────────────────────────────────────────────────────
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()
    if not program_outcomes:
        raise HTTPException(status_code=404, detail="No program outcomes found")

    # ── CO-PO Mapping Matrix ─────────────────────────────────────────────────
    co_po_matrix = []
    for co in course_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(COPOMapping).filter(
                COPOMapping.course_outcome_id == co.id,
                COPOMapping.program_outcome_id == po.id
            ).first()
            row.append(mapping.mapping_strength if mapping else 0)
        co_po_matrix.append(row)

    # ── Assessments ──────────────────────────────────────────────────────────
    assessments = db.query(Assessment).filter(
        Assessment.course_id == course_id
    ).all()
    logger.info(f"📊 Found {len(assessments)} assessments")

    if not assessments:
        logger.warning("⚠️ No assessments found - returning empty report")
        _lab_outs, _, _lo_avgs, _ = _build_lo_po_section(course_id, program_outcomes, db, [])
        return {
            "course_code": course.code, "course_name": course.name,
            "semester": semester or "N/A", "academic_year": academic_year or "N/A",
            "co_averages": {f"CO{co.co_number}": 0 for co in course_outcomes},
            "po_attainment": {f"PO{po.po_number}": 0 for po in program_outcomes},
            "lo_averages": _lo_avgs, "lo_po_attainment": {f"PO{po.po_number}": 0 for po in program_outcomes},
            "student_attainment": [], "student_lo_attainment": [], "total_students": 0,
            "error": "No assessment data available"
        }

    # ── Students with submissions ────────────────────────────────────────────
    from sqlalchemy import distinct
    student_ids = [
        sid[0]
        for sid in db.query(distinct(StudentAssessment.student_id))
        .join(Assessment)
        .filter(Assessment.course_id == course_id)
        .all()
    ]
    logger.info(f"👥 Found {len(student_ids)} students with submissions")

    if not student_ids:
        _lab_outs, _, _lo_avgs, _ = _build_lo_po_section(course_id, program_outcomes, db, [])
        return {
            "course_code": course.code, "course_name": course.name,
            "semester": semester or "N/A", "academic_year": academic_year or "N/A",
            "co_averages": {f"CO{co.co_number}": 0 for co in course_outcomes},
            "po_attainment": {f"PO{po.po_number}": 0 for po in program_outcomes},
            "lo_averages": _lo_avgs, "lo_po_attainment": {f"PO{po.po_number}": 0 for po in program_outcomes},
            "student_attainment": [], "student_lo_attainment": [], "total_students": 0,
            "error": "No student submission data available"
        }

    students = db.query(Student).filter(Student.id.in_(student_ids)).all()

    # ── LO-PO Mapping Matrix + LO attainment (computed after students are known) ─
    lab_outcomes, lo_po_matrix, lo_averages, student_lo_attainment = _build_lo_po_section(
        course_id, program_outcomes, db, students
    )

    # ── Per-student CO attainment ────────────────────────────────────────────
    co_attainment_data = []
    for student in students:
        student_row = {"student_id": student.student_id, "student_name": student.name}

        for co in course_outcomes:
            co_key = f"CO{co.co_number}"
            total_score = max_score = 0

            for assessment in assessments:
                maps_to_co = False
                if assessment.co_mappings:
                    for key in (f"CO-{co.co_number}", f"CO{co.co_number}",
                                f"co-{co.co_number}", f"co{co.co_number}"):
                        if key in assessment.co_mappings:
                            maps_to_co = True
                            break

                if maps_to_co:
                    sa = db.query(StudentAssessment).filter(
                        StudentAssessment.assessment_id == assessment.id,
                        StudentAssessment.student_id == student.id
                    ).first()
                    if sa and sa.marks_obtained is not None:
                        total_score += float(sa.marks_obtained)
                        max_score += float(assessment.max_marks)

            student_row[co_key] = round((total_score / max_score) * 100, 2) if max_score > 0 else 0

        co_attainment_data.append(student_row)

    # ── CO averages ──────────────────────────────────────────────────────────
    co_averages = {}
    for co in course_outcomes:
        co_key = f"CO{co.co_number}"
        scores = [r[co_key] for r in co_attainment_data if r.get(co_key, 0) > 0]
        co_averages[co_key] = round(np.mean(scores), 2) if scores else 0

    # ── PO attainment from COs ───────────────────────────────────────────────
    po_attainment = {}
    for idx, po in enumerate(program_outcomes):
        po_key = f"PO{po.po_number}"
        score = weight = 0
        for co_idx, co in enumerate(course_outcomes):
            strength = co_po_matrix[co_idx][idx]
            co_key = f"CO{co.co_number}"
            if strength > 0 and co_key in co_averages:
                score += co_averages[co_key] * strength
                weight += strength
        po_attainment[po_key] = round(score / weight, 2) if weight > 0 else 0

    # ── LO-PO PO attainment (placeholder — 0 unless lab marks fed separately) ─
    lo_po_attainment = {}
    for idx, po in enumerate(program_outcomes):
        po_key = f"PO{po.po_number}"
        score = weight = 0
        for lo_idx, lo in enumerate(lab_outcomes):
            strength = lo_po_matrix[lo_idx][idx]
            lo_key = f"LO{lo.lo_number}"
            if strength > 0 and lo_averages.get(lo_key, 0) > 0:
                score += lo_averages[lo_key] * strength
                weight += strength
        lo_po_attainment[po_key] = round(score / weight, 2) if weight > 0 else 0

    # ── Latest saved calculation ─────────────────────────────────────────────
    latest_calc = db.query(AttainmentCalculation).filter(
        AttainmentCalculation.course_id == course_id
    ).order_by(AttainmentCalculation.calculation_date.desc()).first()

    logger.info("✅ Report generation complete")

    return {
        "course_code": course.code,
        "course_name": course.name,
        "semester": semester or (latest_calc.semester if latest_calc else "N/A"),
        "academic_year": academic_year or (latest_calc.academic_year if latest_calc else "N/A"),
        # CO section
        "course_outcomes": [
            {"co_number": co.co_number, "title": co.title, "description": co.description}
            for co in course_outcomes
        ],
        "co_po_matrix": co_po_matrix,
        "student_attainment": co_attainment_data,
        "co_averages": co_averages,
        "po_attainment": po_attainment,
        # LO section
        "lab_outcomes": [
            {"lo_number": lo.lo_number, "title": lo.title, "description": lo.description}
            for lo in lab_outcomes
        ],
        "lo_po_matrix": lo_po_matrix,
        "lo_averages": lo_averages,
        "lo_po_attainment": lo_po_attainment,
        "student_lo_attainment": student_lo_attainment,
        # Shared
        "program_outcomes": [
            {"po_number": po.po_number, "title": po.title, "description": po.description}
            for po in program_outcomes
        ],
        "total_students": len(students),
        "generated_at": datetime.now().isoformat(),
    }


# ---------------------------------------------------------------------------
# GET  /courses/{course_id}/attainment-report/excel
# ---------------------------------------------------------------------------

@router.get("/courses/{course_id}/attainment-report/excel")
async def download_attainment_report_excel(
    course_id: int,
    semester: Optional[str] = None,
    academic_year: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Download CO-PO + LO-PO attainment report as Excel file"""

    report_data = await generate_attainment_report(
        course_id, semester, academic_year, db, current_user
    )

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        # Sheet 1 – Course Info
        pd.DataFrame({
            "Course Code": [report_data["course_code"]],
            "Course Name": [report_data["course_name"]],
            "Semester": [report_data["semester"]],
            "Academic Year": [report_data["academic_year"]],
            "Total Students": [report_data["total_students"]],
            "Generated At": [report_data["generated_at"]],
        }).to_excel(writer, sheet_name="Course Info", index=False)

        # Sheet 2 – Course Outcomes
        pd.DataFrame(report_data["course_outcomes"]).to_excel(
            writer, sheet_name="Course Outcomes", index=False
        )

        # Sheet 3 – Lab Outcomes
        if report_data["lab_outcomes"]:
            pd.DataFrame(report_data["lab_outcomes"]).to_excel(
                writer, sheet_name="Lab Outcomes", index=False
            )

        # Sheet 4 – Program Outcomes
        pd.DataFrame(report_data["program_outcomes"]).to_excel(
            writer, sheet_name="Program Outcomes", index=False
        )

        # Sheet 5 – CO-PO Matrix
        pd.DataFrame(
            report_data["co_po_matrix"],
            columns=[f"PO{po['po_number']}" for po in report_data["program_outcomes"]],
            index=[f"CO{co['co_number']}" for co in report_data["course_outcomes"]],
        ).to_excel(writer, sheet_name="CO-PO Matrix")

        # Sheet 6 – LO-PO Matrix
        if report_data["lab_outcomes"] and report_data["lo_po_matrix"]:
            pd.DataFrame(
                report_data["lo_po_matrix"],
                columns=[f"PO{po['po_number']}" for po in report_data["program_outcomes"]],
                index=[f"LO{lo['lo_number']}" for lo in report_data["lab_outcomes"]],
            ).to_excel(writer, sheet_name="LO-PO Matrix")

        # Sheet 7 – Student Attainment (CO-wise)
        pd.DataFrame(report_data["student_attainment"]).to_excel(
            writer, sheet_name="Student CO Attainment", index=False
        )

        # Sheet 8 – CO Averages
        pd.DataFrame([report_data["co_averages"]]).to_excel(
            writer, sheet_name="CO Averages", index=False
        )

        # Sheet 9 – LO Averages
        if report_data["lo_averages"]:
            pd.DataFrame([report_data["lo_averages"]]).to_excel(
                writer, sheet_name="LO Averages", index=False
            )

        # Sheet 10 – PO Attainment (from COs)
        pd.DataFrame([report_data["po_attainment"]]).to_excel(
            writer, sheet_name="PO Attainment (CO)", index=False
        )

        # Sheet 11 – PO Attainment (from LOs)
        if report_data["lo_po_attainment"]:
            pd.DataFrame([report_data["lo_po_attainment"]]).to_excel(
                writer, sheet_name="PO Attainment (LO)", index=False
            )

        # Sheet 12 – Student LO Attainment
        if report_data.get("student_lo_attainment"):
            pd.DataFrame(report_data["student_lo_attainment"]).to_excel(
                writer, sheet_name="Student LO Attainment", index=False
            )

    output.seek(0)
    filename = (
        f"{report_data['course_code']}_Attainment_Report_"
        f"{datetime.now().strftime('%Y%m%d')}.xlsx"
    )
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------------------
# GET  /courses/{course_id}/end-semester-report
# ---------------------------------------------------------------------------

@router.get("/courses/{course_id}/end-semester-report")
async def generate_end_semester_report(
    course_id: int,
    semester: Optional[str] = None,
    academic_year: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Generate end-semester exam attainment report for a course"""

    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"🔍 Generating end-semester report for course {course_id}")

    # ── Course ───────────────────────────────────────────────────────────────
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    # ── Fetch exam (filter by semester/year if provided) ─────────────────────
    exam_query = db.query(EndSemesterExam).filter(
        EndSemesterExam.course_id == course_id
    )
    if semester:
        exam_query = exam_query.filter(EndSemesterExam.semester == semester)
    if academic_year:
        exam_query = exam_query.filter(EndSemesterExam.academic_year == academic_year)

    exam = exam_query.order_by(EndSemesterExam.created_at.desc()).first()
    if not exam:
        raise HTTPException(
            status_code=404,
            detail="No end-semester exam found for this course / semester / year"
        )

    # ── Results ──────────────────────────────────────────────────────────────
    results = db.query(EndSemesterResult).filter(
        EndSemesterResult.exam_id == exam.id
    ).all()

    if not results:
        raise HTTPException(
            status_code=404,
            detail="No student results found for this exam"
        )

    # ── Course & Program Outcomes ─────────────────────────────────────────────
    course_outcomes = db.query(CourseOutcome).filter(
        CourseOutcome.course_id == course_id,
        CourseOutcome.is_active == True
    ).order_by(CourseOutcome.co_number).all()

    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()

    # ── CO-PO matrix ─────────────────────────────────────────────────────────
    co_po_matrix = []
    for co in course_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(COPOMapping).filter(
                COPOMapping.course_outcome_id == co.id,
                COPOMapping.program_outcome_id == po.id
            ).first()
            row.append(mapping.mapping_strength if mapping else 0)
        co_po_matrix.append(row)

    # ── Fetch latest pre-computed attainment if available ────────────────────
    saved_attainment = db.query(EndSemesterAttainment).filter(
        EndSemesterAttainment.exam_id == exam.id
    ).order_by(EndSemesterAttainment.calculation_date.desc()).first()

    threshold = float(
        saved_attainment.threshold_percentage if saved_attainment else 60.0
    )
    threshold_ratio = threshold / 100.0

    # ── CO attainment (% students ≥ threshold on that CO) ────────────────────
    co_attainment = {}
    co_details = {}

    # Build CO-wise max marks from exam.co_distribution (if set)
    co_distribution = exam.co_distribution or {}

    for co in course_outcomes:
        co_key = f"CO-{co.co_number}"
        co_max = float(co_distribution.get(co_key, co_distribution.get(f"CO{co.co_number}", 0)))

        co_scores = []
        co_raw_marks = []
        for result in results:
            if result.co_wise_marks and co_key in result.co_wise_marks:
                raw = float(result.co_wise_marks[co_key])
                co_raw_marks.append(raw)
                # Normalise: use co_max from distribution or fall back to 20
                divisor = co_max if co_max > 0 else 20.0
                co_scores.append(raw / divisor)

        if co_scores:
            above = sum(1 for s in co_scores if s >= threshold_ratio)
            attainment_pct = round((above / len(co_scores)) * 100, 2)
            co_attainment[co_key] = round(np.mean(co_scores) * 100, 2)  # mean %
            co_details[co_key] = {
                "total_students": len(co_scores),
                "students_above_threshold": above,
                "attainment_percentage": attainment_pct,
                "mean_percentage": co_attainment[co_key],
                "max_marks": co_max if co_max > 0 else 20.0,
            }
        else:
            co_attainment[co_key] = 0
            co_details[co_key] = {
                "total_students": 0,
                "students_above_threshold": 0,
                "attainment_percentage": 0,
                "mean_percentage": 0,
                "max_marks": co_max if co_max > 0 else 20.0,
            }

    # ── PO attainment from end-sem COs ──────────────────────────────────────
    po_attainment = {}
    for idx, po in enumerate(program_outcomes):
        po_key = f"PO{po.po_number}"
        score = weight = 0
        for co_idx, co in enumerate(course_outcomes):
            co_key = f"CO-{co.co_number}"
            strength = co_po_matrix[co_idx][idx]
            if strength > 0 and co_attainment.get(co_key, 0) > 0:
                score += co_attainment[co_key] * strength
                weight += strength
        po_attainment[po_key] = round(score / weight, 2) if weight > 0 else 0

    # ── Overall statistics ───────────────────────────────────────────────────
    total_students = len(results)
    passed = sum(1 for r in results if r.passed)
    all_marks = [float(r.total_marks_obtained) for r in results]
    all_pct = [float(r.percentage) for r in results if r.percentage is not None]

    grade_dist: dict = {}
    for r in results:
        g = r.grade or "N/A"
        grade_dist[g] = grade_dist.get(g, 0) + 1

    # Per-student detail
    student_details = []
    for result in results:
        student = db.query(Student).filter(Student.id == result.student_id).first()
        student_details.append({
            "student_id": student.student_id if student else str(result.student_id),
            "student_name": student.name if student else "Unknown",
            "total_marks_obtained": float(result.total_marks_obtained),
            "percentage": float(result.percentage) if result.percentage else 0,
            "grade": result.grade,
            "passed": result.passed,
            "co_wise_marks": result.co_wise_marks or {},
        })

    logger.info("✅ End-semester report generation complete")

    return {
        "course_code": course.code,
        "course_name": course.name,
        "exam_name": exam.exam_name,
        "exam_date": exam.exam_date.isoformat() if exam.exam_date else None,
        "semester": exam.semester,
        "academic_year": exam.academic_year,
        "total_marks": float(exam.total_marks),
        "passing_marks": float(exam.passing_marks),
        "threshold_percentage": threshold,
        "co_distribution": co_distribution,
        "course_outcomes": [
            {"co_number": co.co_number, "title": co.title, "description": co.description}
            for co in course_outcomes
        ],
        "program_outcomes": [
            {"po_number": po.po_number, "title": po.title, "description": po.description}
            for po in program_outcomes
        ],
        "co_po_matrix": co_po_matrix,
        "co_attainment": co_attainment,
        "co_details": co_details,
        "po_attainment": po_attainment,
        "overall_statistics": {
            "total_students": total_students,
            "passed_students": passed,
            "failed_students": total_students - passed,
            "pass_percentage": round((passed / total_students) * 100, 2) if total_students else 0,
            "average_marks": round(np.mean(all_marks), 2) if all_marks else 0,
            "average_percentage": round(np.mean(all_pct), 2) if all_pct else 0,
            "highest_marks": round(max(all_marks), 2) if all_marks else 0,
            "lowest_marks": round(min(all_marks), 2) if all_marks else 0,
            "grade_distribution": grade_dist,
        },
        "student_results": student_details,
        "generated_at": datetime.now().isoformat(),
    }


# ---------------------------------------------------------------------------
# GET  /courses/{course_id}/end-semester-report/excel
# ---------------------------------------------------------------------------

@router.get("/courses/{course_id}/end-semester-report/excel")
async def download_end_semester_report_excel(
    course_id: int,
    semester: Optional[str] = None,
    academic_year: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Download end-semester report as Excel file"""

    data = await generate_end_semester_report(
        course_id, semester, academic_year, db, current_user
    )

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:

        # Sheet 1 – Exam Info
        pd.DataFrame({
            "Course Code": [data["course_code"]],
            "Course Name": [data["course_name"]],
            "Exam Name": [data["exam_name"]],
            "Exam Date": [data["exam_date"]],
            "Semester": [data["semester"]],
            "Academic Year": [data["academic_year"]],
            "Total Marks": [data["total_marks"]],
            "Passing Marks": [data["passing_marks"]],
            "Threshold (%)": [data["threshold_percentage"]],
            "Total Students": [data["overall_statistics"]["total_students"]],
            "Pass %": [data["overall_statistics"]["pass_percentage"]],
            "Avg Marks": [data["overall_statistics"]["average_marks"]],
            "Generated At": [data["generated_at"]],
        }).to_excel(writer, sheet_name="Exam Info", index=False)

        # Sheet 2 – Student Results
        pd.DataFrame(data["student_results"]).to_excel(
            writer, sheet_name="Student Results", index=False
        )

        # Sheet 3 – CO Attainment Detail
        co_detail_rows = []
        for co_key, detail in data["co_details"].items():
            co_detail_rows.append({"CO": co_key, **detail})
        if co_detail_rows:
            pd.DataFrame(co_detail_rows).to_excel(
                writer, sheet_name="CO Attainment", index=False
            )

        # Sheet 4 – PO Attainment
        pd.DataFrame([data["po_attainment"]]).to_excel(
            writer, sheet_name="PO Attainment", index=False
        )

        # Sheet 5 – CO-PO Matrix
        if data["course_outcomes"] and data["program_outcomes"]:
            pd.DataFrame(
                data["co_po_matrix"],
                columns=[f"PO{po['po_number']}" for po in data["program_outcomes"]],
                index=[f"CO{co['co_number']}" for co in data["course_outcomes"]],
            ).to_excel(writer, sheet_name="CO-PO Matrix")

        # Sheet 6 – Grade Distribution
        grade_rows = [
            {"Grade": g, "Count": c}
            for g, c in data["overall_statistics"]["grade_distribution"].items()
        ]
        if grade_rows:
            pd.DataFrame(grade_rows).to_excel(
                writer, sheet_name="Grade Distribution", index=False
            )

    output.seek(0)
    filename = (
        f"{data['course_code']}_EndSem_Report_"
        f"{datetime.now().strftime('%Y%m%d')}.xlsx"
    )
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )