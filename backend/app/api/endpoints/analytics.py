"""
Analytics API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
import numpy as np

from app.models.database import get_db
from app.models.co_po_models import Course, AttainmentCalculation, Student
from app.core.security import get_current_user

router = APIRouter()


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    program_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Get dashboard summary statistics"""
    
    # Build query
    query = db.query(Course)
    if program_id:
        query = query.filter(Course.program_id == program_id)
    
    total_courses = query.count()
    total_students = db.query(Student).count()
    
    # Get recent calculations
    recent_calcs = db.query(AttainmentCalculation).order_by(
        AttainmentCalculation.calculation_date.desc()
    ).limit(10).all()
    
    # Calculate averages
    avg_co_attainment = 0
    avg_po_attainment = 0
    courses_above_threshold = 0
    courses_below_threshold = 0
    
    if recent_calcs:
        co_attainments = []
        po_attainments = []
        
        for calc in recent_calcs:
            if calc.co_attainments:
                avg_co = np.mean(list(calc.co_attainments.values()))
                co_attainments.append(avg_co)
                
                if avg_co >= float(calc.threshold_percentage) / 100:
                    courses_above_threshold += 1
                else:
                    courses_below_threshold += 1
            
            if calc.po_attainments:
                avg_po = np.mean(list(calc.po_attainments.values()))
                po_attainments.append(avg_po)
        
        if co_attainments:
            avg_co_attainment = float(np.mean(co_attainments))
        if po_attainments:
            avg_po_attainment = float(np.mean(po_attainments))
    
    return {
        "total_courses": total_courses,
        "total_students": total_students,
        "average_co_attainment": avg_co_attainment,
        "average_po_attainment": avg_po_attainment,
        "courses_above_threshold": courses_above_threshold,
        "courses_below_threshold": courses_below_threshold
    }


@router.get("/courses/{course_id}/performance")
async def get_course_performance(
    course_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Get detailed performance for a course"""
    
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    calcs = db.query(AttainmentCalculation).filter(
        AttainmentCalculation.course_id == course_id
    ).order_by(AttainmentCalculation.calculation_date.desc()).all()
    
    return {
        "course_id": course_id,
        "course_name": course.name,
        "calculations": [{
            "semester": c.semester,
            "date": c.calculation_date.isoformat(),
            "co_attainments": c.co_attainments,
            "po_attainments": c.po_attainments,
            "threshold": float(c.threshold_percentage)
        } for c in calcs]
    }