"""
End Semester Exam API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import pandas as pd
import io
import numpy as np
from decimal import Decimal

from app.models.database import get_db
from app.models.co_po_models import (
    Course, Student, EndSemesterExam, EndSemesterResult,
    EndSemesterAttainment, CourseOutcome, COPOMapping, 
    AttainmentCalculation, User
)
from app.models.schemas import (
    EndSemesterExamCreate, EndSemesterExamResponse,
    EndSemesterResultResponse, EndSemesterAttainmentRequest,
    EndSemesterAttainmentResponse, EndSemesterComparisonResponse,
    FileUploadResponse
)
from app.core.security import get_current_user
from app.services.attainment_service import AttainmentService

router = APIRouter()

@router.get("/courses")
async def get_all_courses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all active courses"""
    courses = db.query(Course).all()

    return [
        {
            "id": course.id,
            "code": course.code,
            "name": course.name
        }
        for course in courses
    ]


@router.post("/exams", response_model=EndSemesterExamResponse)
async def create_end_semester_exam(
    exam: EndSemesterExamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create end semester exam"""
    course = db.query(Course).filter(Course.id == exam.course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    db_exam = EndSemesterExam(**exam.dict())
    db.add(db_exam)
    db.commit()
    db.refresh(db_exam)
    
    return db_exam


@router.get("/exams/{exam_id}", response_model=EndSemesterExamResponse)
async def get_end_semester_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get end semester exam details"""
    exam = db.query(EndSemesterExam).filter(EndSemesterExam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


@router.post("/upload-results", response_model=FileUploadResponse)
async def upload_end_semester_results(
    file: UploadFile = File(...),
    exam_id: int = Query(..., description="ID of the end semester exam"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Upload end semester exam results

    Expected CSV/Excel format:
    student_id, total_marks, co1_marks, co2_marks, co3_marks, ...
    """

    # 1️⃣ Verify exam exists
    exam = db.query(EndSemesterExam).filter(
        EndSemesterExam.id == exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail=f"Exam with ID {exam_id} not found. Please create the exam first."
        )

    # 2️⃣ Read file
    contents = await file.read()
    filename = file.filename or ""

    if filename.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(contents))
    elif filename.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(contents))
    else:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Please upload .csv or .xlsx"
        )

    if df.empty:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty"
        )

    # 3️⃣ Validate required columns
    required_cols = ["student_id", "total_marks"]
    missing_cols = [col for col in required_cols if col not in df.columns]

    if missing_cols:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required columns: {missing_cols}. Found: {list(df.columns)}"
        )

    records_processed = 0
    errors = []

    try:
        for idx, row in df.iterrows():
            try:
                # Clean student ID
                student_id = str(row["student_id"]).strip()

                # Find student
                student = db.query(Student).filter(
                    Student.student_id == student_id
                ).first()

                if not student:
                    student = Student(
                        student_id=student_id,
                        name=student_id,
                        email=None,
                        program_id=exam.course.program_id,
                        batch_year=exam.course.year,
                        is_active=True
                    )
                    db.add(student)
                    db.flush()  # create ID immediately

                # Convert total marks safely
                try:
                    total_marks = float(row["total_marks"])
                except:
                    errors.append(
                        f"Row {idx + 1}: Invalid total_marks value"
                    )
                    continue

                exam_total = float(exam.total_marks)
                exam_passing = float(exam.passing_marks)

                # 4️⃣ Extract CO-wise marks
                co_wise_marks = {}

                for col in df.columns:
                    col_lower = col.lower()

                    if col_lower.startswith("co") and "_marks" in col_lower:
                        co_num = ''.join(filter(str.isdigit, col_lower))

                        value = row[col]

                        if pd.notna(value):
                            try:
                                co_wise_marks[f"CO-{co_num}"] = float(value)
                            except:
                                co_wise_marks[f"CO-{co_num}"] = 0.0
                        else:
                            co_wise_marks[f"CO-{co_num}"] = 0.0

                # 5️⃣ Calculate percentage & grade
                percentage = (
                    (total_marks / exam_total) * 100
                    if exam_total > 0 else 0.0
                )

                passed = total_marks >= exam_passing
                grade = calculate_grade(percentage)

                # 6️⃣ Upsert result
                existing = db.query(EndSemesterResult).filter(
                    EndSemesterResult.exam_id == exam_id,
                    EndSemesterResult.student_id == student.id
                ).first()

                if existing:
                    existing.total_marks_obtained = Decimal(str(total_marks))
                    existing.co_wise_marks = co_wise_marks
                    existing.grade = grade
                    existing.percentage = Decimal(str(percentage))
                    existing.passed = passed
                else:
                    result = EndSemesterResult(
                        exam_id=exam_id,
                        student_id=student.id,
                        total_marks_obtained=Decimal(str(total_marks)),
                        co_wise_marks=co_wise_marks,
                        grade=grade,
                        percentage=Decimal(str(percentage)),
                        passed=passed
                    )
                    db.add(result)

                records_processed += 1

            except Exception as row_error:
                errors.append(
                    f"Row {idx + 1}: {str(row_error)}"
                )

        # 7️⃣ Commit / Rollback
        if records_processed > 0:
            db.commit()
            status = "success"
        else:
            db.rollback()
            status = "failed"

        return FileUploadResponse(
            filename=filename,
            file_size=len(contents),
            upload_time=datetime.now(),
            status=status,
            records_processed=records_processed,
            errors=errors if errors else None
        )

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error during upload: {str(e)}"
        )



@router.post("/calculate-attainment", response_model=EndSemesterAttainmentResponse)
async def calculate_end_semester_attainment(
    request: EndSemesterAttainmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Calculate end semester exam attainment"""
    # Guard checks OUTSIDE try/except so 404s propagate correctly
    exam = db.query(EndSemesterExam).filter(
        EndSemesterExam.id == request.exam_id
    ).first()
    if not exam:
        raise HTTPException(status_code=404, detail=f"Exam with ID {request.exam_id} not found")

    results = db.query(EndSemesterResult).filter(
        EndSemesterResult.exam_id == request.exam_id
    ).all()
    if not results:
        raise HTTPException(
            status_code=404,
            detail=f"No results found for exam ID {request.exam_id}. Please upload results first."
        )

    try:
        course_outcomes = db.query(CourseOutcome).filter(
            CourseOutcome.course_id == exam.course_id,
            CourseOutcome.is_active == True
        ).order_by(CourseOutcome.co_number).all()
        
        # Get CO-PO mappings
        from app.models.co_po_models import ProgramOutcome
        program_outcomes = db.query(ProgramOutcome).filter(
            ProgramOutcome.program_id == db.query(Course).filter(
                Course.id == exam.course_id
            ).first().program_id,
            ProgramOutcome.is_active == True
        ).order_by(ProgramOutcome.po_number).all()
        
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
        
        # Calculate CO attainment
        # Calculate CO attainment
        threshold = request.threshold_percentage / 100
        co_attainment = {}
        co_details = {}

        for co in course_outcomes:
            co_key = f"CO-{co.co_number}"
            co_scores = []

            for result in results:
                if result.co_wise_marks and co_key in result.co_wise_marks:
                    co_marks = float(result.co_wise_marks[co_key])
                    normalized_score = co_marks / 20.0  # since each CO max = 20
                    co_scores.append(normalized_score)

            if co_scores:
                students_above = sum(1 for score in co_scores if score >= threshold)
                attainment = students_above / len(co_scores)

                co_attainment[co_key] = attainment

                co_details[co_key] = {
                    'total_students': len(co_scores),
                    'students_above_threshold': students_above,
                    'mean_score': float(np.mean(co_scores)),
                    'attainment_percentage': attainment
                }

        
        # Calculate PO attainment
        po_attainment = {}
        for po_idx, po in enumerate(program_outcomes):
            weighted_attainment = 0
            total_weight = 0
            
            for co_idx, co in enumerate(course_outcomes):
                co_key = f"CO-{co.co_number}"
                mapping_strength = co_po_matrix[co_idx][po_idx]
                
                if mapping_strength > 0 and co_key in co_attainment:
                    weighted_attainment += co_attainment[co_key] * mapping_strength
                    total_weight += mapping_strength
            
            po_attainment[f"PO-{po.po_number}"] = weighted_attainment / total_weight if total_weight > 0 else 0
        
        # Overall statistics
        total_students = len(results)
        passed_students = sum(1 for r in results if r.passed)
        pass_percentage = (passed_students / total_students) * 100 if total_students > 0 else 0
        average_marks = sum(float(r.total_marks_obtained) for r in results) / total_students if total_students > 0 else 0
        
        overall_stats = {
            'total_students': total_students,
            'passed_students': passed_students,
            'failed_students': total_students - passed_students,
            'pass_percentage': pass_percentage,
            'average_marks': average_marks,
            'average_percentage': sum(float(r.percentage) for r in results) / total_students if total_students > 0 else 0,
            'co_details': co_details
        }
        
        # Save attainment
        attainment = EndSemesterAttainment(
            exam_id=request.exam_id,
            course_id=exam.course_id,
            threshold_percentage=Decimal(str(request.threshold_percentage)),
            co_attainments=co_attainment,
            po_attainments=po_attainment,
            overall_statistics=overall_stats,
            pass_percentage=Decimal(str(pass_percentage)),
            average_marks=Decimal(str(average_marks)),
            calculated_by=current_user.id
        )
        
        db.add(attainment)
        db.commit()
        db.refresh(attainment)
        
        return attainment
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/exams/{exam_id}/results")
async def get_end_semester_results(
    exam_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get end semester exam results"""
    results = db.query(EndSemesterResult).filter(
        EndSemesterResult.exam_id == exam_id
    ).all()
    
    if not results:
        raise HTTPException(status_code=404, detail="No results found")
    
    return results


@router.get("/exams/{exam_id}/attainment")
async def get_end_semester_attainment(
    exam_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get end semester attainment"""
    attainment = db.query(EndSemesterAttainment).filter(
        EndSemesterAttainment.exam_id == exam_id
    ).order_by(EndSemesterAttainment.calculation_date.desc()).first()
    
    if not attainment:
        raise HTTPException(status_code=404, detail="No attainment data found")
    
    return attainment


@router.get("/courses/{course_id}/comparison", response_model=EndSemesterComparisonResponse)
async def compare_overall_vs_end_semester(
    course_id: int,
    semester: str,
    academic_year: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compare overall attainment vs end semester attainment"""
    # Get overall attainment
    overall = db.query(AttainmentCalculation).filter(
        AttainmentCalculation.course_id == course_id,
        AttainmentCalculation.semester == semester,
        AttainmentCalculation.academic_year == academic_year
    ).order_by(AttainmentCalculation.calculation_date.desc()).first()
    
    # Get end semester attainment
    exam = db.query(EndSemesterExam).filter(
        EndSemesterExam.course_id == course_id,
        EndSemesterExam.semester == semester,
        EndSemesterExam.academic_year == academic_year
    ).first()
    
    if not exam:
        raise HTTPException(status_code=404, detail="End semester exam not found")
    
    end_semester = db.query(EndSemesterAttainment).filter(
        EndSemesterAttainment.exam_id == exam.id
    ).order_by(EndSemesterAttainment.calculation_date.desc()).first()
    
    if not overall or not end_semester:
        raise HTTPException(status_code=404, detail="Attainment data not found")
    
    # Calculate improvement
    improvement = {}
    for co in overall.co_attainments.keys():
        overall_val = overall.co_attainments.get(co, 0)
        end_val = end_semester.co_attainments.get(co, 0)
        improvement[co] = end_val - overall_val
    
    # Generate recommendations
    recommendations = []
    for co, imp in improvement.items():
        if imp < -0.1:
            recommendations.append(f"{co} declined in end semester - Review teaching approach")
        elif imp > 0.15:
            recommendations.append(f"{co} improved significantly - Continue current methods")
    
    if not recommendations:
        recommendations.append("Performance is consistent. Maintain current teaching practices.")
    
    return EndSemesterComparisonResponse(
        course_id=course_id,
        semester=semester,
        overall_attainment=overall.co_attainments,
        end_semester_attainment=end_semester.co_attainments,
        improvement=improvement,
        recommendations=recommendations
    )


def calculate_grade(percentage: float) -> str:
    """Calculate grade based on percentage"""
    if percentage >= 90:
        return "A+"
    elif percentage >= 80:
        return "A"
    elif percentage >= 70:
        return "B+"
    elif percentage >= 60:
        return "B"
    elif percentage >= 50:
        return "C"
    elif percentage >= 40:
        return "D"
    else:
        return "F"