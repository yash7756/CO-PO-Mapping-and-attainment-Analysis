"""
CO-PO Mapping API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile
from sqlalchemy.orm import Session
from typing import List
import pandas as pd
import io
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)

from app.models.database import get_db
from app.models.co_po_models import (
    Course, CourseOutcome, LabOutcome, ProgramOutcome, COPOMapping, LOPOMapping, User, Program,
    Assessment, StudentAssessment, CourseEnrollment, AttainmentCalculation
)
from app.models.schemas import (
    CourseCreate, CourseUpdate, CourseResponse,
    CourseOutcomeCreate, CourseOutcomeResponse,
    LabOutcomeCreate, LabOutcomeResponse,
    ProgramOutcomeCreate, ProgramOutcomeResponse,
    MappingMatrixRequest, MappingMatrixResponse, LabMappingMatrixRequest,
    SaveCOPOMappingsRequest, SaveLOPOMappingsRequest, SaveMappingResponse
)
from app.core.security import get_current_user
from app.services.mapping_service import MappingService

router = APIRouter()


@router.get("/programs")
async def get_programs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all programs"""
    try:
        programs = db.query(Program).all()
        return [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "department_id": p.department_id
            }
            for p in programs
        ] if programs else []
    except Exception as e:
        logger.error(f"Error fetching programs: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching programs: {str(e)}"
        )


@router.get("/health")
async def mapping_health():
    """Health check for mapping endpoints"""
    return {"status": "ok", "message": "Mapping endpoints are available"}


@router.get("/test-courses")
async def test_courses_no_auth(db: Session = Depends(get_db)):
    """Test endpoint to verify courses route works without auth"""
    try:
        courses = db.query(Course).all()
        return {
            "status": "ok",
            "count": len(courses),
            "courses": [{"id": c.id, "code": c.code, "name": c.name} for c in courses]
        }
    except Exception as e:
        logger.error(f"Error in test endpoint: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error: {str(e)}"
        )


@router.post("/courses", response_model=CourseResponse)
async def create_course(
    course: CourseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new course"""
    try:
        logger.info(f"Creating course: {course.code} by user {current_user.username}")
        
        # Check for duplicate code
        existing = db.query(Course).filter(Course.code == course.code).first()
        if existing:
            logger.warning(f"Duplicate course code: {course.code}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail=f"Course with code {course.code} already exists"
            )
        
        # Validate program_id if provided
        if course.program_id is not None:
            program = db.query(Program).filter(Program.id == course.program_id).first()
            if not program:
                logger.warning(f"Program not found: {course.program_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, 
                    detail=f"Program with id {course.program_id} not found"
                )
        
        # Validate instructor_id if provided, otherwise use current user
        instructor_id = course.instructor_id
        if instructor_id is not None:
            instructor = db.query(User).filter(User.id == instructor_id).first()
            if not instructor:
                logger.warning(f"Instructor not found: {instructor_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Instructor with id {instructor_id} not found"
                )
        else:
            # Use current user as default instructor
            instructor_id = current_user.id
            logger.info(f"Using current user as instructor: {instructor_id}")
        
        # Create course
        course_data = course.dict()
        course_data['instructor_id'] = instructor_id
        db_course = Course(**course_data)
        db.add(db_course)
        db.commit()
        db.refresh(db_course)
        
        logger.info(f"Course created successfully: {db_course.id} - {db_course.code}")
        return db_course
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating course: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating course: {str(e)}"
        )


@router.get("/courses", response_model=List[CourseResponse])
async def get_courses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all courses"""
    try:
        logger.info(f"✅ GET /courses endpoint called by user: {current_user.username}")
        courses = db.query(Course).all()
        logger.info(f"✅ Found {len(courses)} courses")
        return courses if courses else []
    except HTTPException as e:
        logger.error(f"❌ HTTPException in get_courses: {e.status_code} - {e.detail}")
        raise
    except Exception as e:
        logger.error(f"❌ Error fetching courses: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching courses: {str(e)}"
        )


@router.get("/courses/{course_id}", response_model=CourseResponse)
async def get_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a specific course by ID"""
    try:
        course = db.query(Course).filter(Course.id == course_id).first()
        if not course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Course with id {course_id} not found"
            )
        return course
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching course: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching course: {str(e)}"
        )


@router.put("/courses/{course_id}", response_model=CourseResponse)
async def update_course(
    course_id: int,
    course_update: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update an existing course"""
    try:
        logger.info(f"Updating course {course_id} by user {current_user.username}")
        
        # Get the course
        db_course = db.query(Course).filter(Course.id == course_id).first()
        if not db_course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Course with id {course_id} not found"
            )
        
        # Check for duplicate code if code is being updated
        if course_update.code and course_update.code != db_course.code:
            existing = db.query(Course).filter(
                Course.code == course_update.code,
                Course.id != course_id
            ).first()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Course with code {course_update.code} already exists"
                )
        
        # Validate program_id if provided
        if course_update.program_id is not None:
            program = db.query(Program).filter(Program.id == course_update.program_id).first()
            if not program:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Program with id {course_update.program_id} not found"
                )
        
        # Validate instructor_id if provided
        if course_update.instructor_id is not None:
            instructor = db.query(User).filter(User.id == course_update.instructor_id).first()
            if not instructor:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Instructor with id {course_update.instructor_id} not found"
                )
        
        # Update course fields
        update_data = course_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_course, field, value)
        
        db.commit()
        db.refresh(db_course)
        
        logger.info(f"Course updated successfully: {db_course.id} - {db_course.code}")
        return db_course
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating course: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating course: {str(e)}"
        )


@router.delete("/courses/{course_id}", status_code=status.HTTP_200_OK)
async def delete_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a course and all related records"""
    try:
        logger.info(f"Deleting course {course_id} by user {current_user.username}")
        
        # Get the course
        db_course = db.query(Course).filter(Course.id == course_id).first()
        if not db_course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Course with id {course_id} not found"
            )
        
        course_code = db_course.code
        course_name = db_course.name
        
        # Delete related records in the correct order to avoid foreign key violations
        
        # 1. Delete StudentAssessments (depends on Assessments)
        assessments = db.query(Assessment).filter(Assessment.course_id == course_id).all()
        assessment_ids = [a.id for a in assessments]
        if assessment_ids:
            db.query(StudentAssessment).filter(
                StudentAssessment.assessment_id.in_(assessment_ids)
            ).delete(synchronize_session=False)
            logger.info(f"Deleted student assessment records for {len(assessment_ids)} assessments")
        
        # 2. Delete Assessments (depends on Course)
        if assessments:
            db.query(Assessment).filter(Assessment.course_id == course_id).delete(synchronize_session=False)
            logger.info(f"Deleted {len(assessments)} assessment records")
        
        # 3. Get CourseOutcome IDs
        course_outcomes = db.query(CourseOutcome).filter(CourseOutcome.course_id == course_id).all()
        course_outcome_ids = [co.id for co in course_outcomes]
        
        # 4. Delete from learning_outcomes table if it exists (this is the missing step!)
        if course_outcome_ids:
            try:
                # Try to delete from learning_outcomes table
                # This table might be called differently in your database
                from sqlalchemy import text
                
                # Method 1: Try direct SQL delete
                try:
                    db.execute(
                        text("DELETE FROM learning_outcomes WHERE course_outcome_id IN :ids"),
                        {"ids": tuple(course_outcome_ids)}
                    )
                    logger.info(f"Deleted learning_outcomes for {len(course_outcome_ids)} course outcomes")
                except Exception as e:
                    logger.warning(f"Could not delete from learning_outcomes: {e}")
                
            except Exception as e:
                logger.warning(f"Error deleting learning_outcomes: {e}")
        
        # 5. Delete COPOMappings (depends on CourseOutcomes)
        if course_outcome_ids:
            db.query(COPOMapping).filter(
                COPOMapping.course_outcome_id.in_(course_outcome_ids)
            ).delete(synchronize_session=False)
            logger.info(f"Deleted CO-PO mappings for {len(course_outcome_ids)} course outcomes")
        
        # 6. Delete LOPOMappings (depends on LabOutcomes)
        lab_outcomes = db.query(LabOutcome).filter(LabOutcome.course_id == course_id).all()
        lab_outcome_ids = [lo.id for lo in lab_outcomes]
        if lab_outcome_ids:
            db.query(LOPOMapping).filter(
                LOPOMapping.lab_outcome_id.in_(lab_outcome_ids)
            ).delete(synchronize_session=False)
            logger.info(f"Deleted LO-PO mappings for {len(lab_outcome_ids)} lab outcomes")
        
        # 7. Delete CourseOutcomes (depends on Course)
        if course_outcomes:
            db.query(CourseOutcome).filter(CourseOutcome.course_id == course_id).delete(synchronize_session=False)
            logger.info(f"Deleted {len(course_outcomes)} course outcome records")
        
        # 8. Delete LabOutcomes (depends on Course)
        if lab_outcomes:
            db.query(LabOutcome).filter(LabOutcome.course_id == course_id).delete(synchronize_session=False)
            logger.info(f"Deleted {len(lab_outcomes)} lab outcome records")
        
        # 9. Delete CourseEnrollments (depends on Course)
        enrollments = db.query(CourseEnrollment).filter(CourseEnrollment.course_id == course_id).all()
        if enrollments:
            db.query(CourseEnrollment).filter(CourseEnrollment.course_id == course_id).delete(synchronize_session=False)
            logger.info(f"Deleted {len(enrollments)} course enrollment records")
        
        # 10. Delete AttainmentCalculations (depends on Course)
        attainment_calcs = db.query(AttainmentCalculation).filter(AttainmentCalculation.course_id == course_id).all()
        if attainment_calcs:
            db.query(AttainmentCalculation).filter(AttainmentCalculation.course_id == course_id).delete(synchronize_session=False)
            logger.info(f"Deleted {len(attainment_calcs)} attainment calculation records")
        
        # 11. Finally, delete the Course
        db.delete(db_course)
        db.commit()
        
        logger.info(f"Course deleted successfully: {course_id} - {course_code}")
        return {
            "message": f"Course {course_code} ({course_name}) deleted successfully",
            "course_id": course_id
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting course: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting course: {str(e)}"
        )


@router.post("/initialize-sample-data")
async def initialize_sample_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Initialize sample data including course, program, outcomes, etc."""
    try:
        from app.models.co_po_models import Department, Program, ProgramOutcome, Student, AssessmentType
        from app.core.security import get_password_hash
        from decimal import Decimal
        
        # Check if data already exists
        existing_course = db.query(Course).first()
        if existing_course:
            return {
                "message": "Sample data already exists",
                "course_id": existing_course.id,
                "course_code": existing_course.code,
                "course_name": existing_course.name
            }
        
        # Create Department
        dept = db.query(Department).filter(Department.code == "CSE").first()
        if not dept:
            dept = Department(name="Computer Science and Engineering", code="CSE")
            db.add(dept)
            db.flush()
        
        # Get or create faculty user
        faculty_user = db.query(User).filter(User.username == "faculty").first()
        if not faculty_user:
            faculty_user = User(
                username="faculty",
                email="faculty@university.edu",
                password_hash=get_password_hash("faculty123"),
                full_name="Dr. John Smith",
                role="faculty",
                department_id=dept.id
            )
            db.add(faculty_user)
            db.flush()
        
        # Create Program
        program = db.query(Program).filter(Program.code == "BTECHCS").first()
        if not program:
            program = Program(
                name="Bachelor of Technology in Computer Science",
                code="BTECHCS",
                department_id=dept.id,
                accreditation_body="ABET"
            )
            db.add(program)
            db.flush()
        
        # Create Program Outcomes
        if db.query(ProgramOutcome).filter(ProgramOutcome.program_id == program.id).count() == 0:
            po_descriptions = [
                "Analyze complex computing problems and apply principles",
                "Design, implement, and evaluate computing solutions",
                "Communicate effectively in professional contexts",
                "Recognize professional responsibilities",
                "Function effectively as a team member",
                "Apply computer science theory"
            ]
            
            for i, desc in enumerate(po_descriptions, 1):
                po = ProgramOutcome(
                    program_id=program.id,
                    po_number=i,
                    title=f"Program Outcome {i}",
                    description=desc,
                    bloom_level="Apply",
                    domain="Cognitive"
                )
                db.add(po)
            db.flush()
        
        # Create Course
        course = Course(
            code="CS301",
            name="Data Structures and Algorithms",
            credits=4,
            program_id=program.id,
            semester=5,
            year=2024,
            instructor_id=faculty_user.id
        )
        db.add(course)
        db.flush()
        
        db.commit()
        
        return {
            "message": "Sample data initialized successfully",
            "course_id": course.id,
            "course_code": course.code,
            "course_name": course.name,
            "program_id": program.id
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error initializing sample data: {str(e)}")


@router.get("/courses/{course_id}/outcomes", response_model=List[CourseOutcomeResponse])
async def get_course_outcomes(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all course outcomes for a course"""
    # Verify course exists
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail=f"Course with id {course_id} not found")
    
    outcomes = db.query(CourseOutcome).filter(
        CourseOutcome.course_id == course_id,
        CourseOutcome.is_active == True
    ).order_by(CourseOutcome.co_number).all()
    
    return outcomes if outcomes else []


@router.get("/courses/{course_id}/program-outcomes")
async def get_course_program_outcomes(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all program outcomes for a course's program"""
    # Verify course exists
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail=f"Course with id {course_id} not found")
    
    if not course.program_id:
        return []
    
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()
    
    # Return as list of dicts with relevant fields
    return [
        {
            "id": po.id,
            "po_number": po.po_number,
            "title": po.title,
            "description": po.description
        }
        for po in program_outcomes
    ] if program_outcomes else []


@router.post("/programs/{program_id}/outcomes", response_model=ProgramOutcomeResponse)
async def create_program_outcome(
    program_id: int,
    outcome: ProgramOutcomeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new program outcome"""
    # Verify program exists
    program = db.query(Program).filter(Program.id == program_id).first()
    if not program:
        raise HTTPException(status_code=404, detail="Program not found")
    
    # Ensure program_id matches
    if outcome.program_id != program_id:
        raise HTTPException(status_code=400, detail="Program ID mismatch")
    
    # Check for duplicate
    existing = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == program_id,
        ProgramOutcome.po_number == outcome.po_number
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail=f"PO-{outcome.po_number} already exists")
    
    db_outcome = ProgramOutcome(**outcome.dict())
    db.add(db_outcome)
    db.commit()
    db.refresh(db_outcome)
    
    return db_outcome


@router.post("/courses/{course_id}/outcomes", response_model=CourseOutcomeResponse)
async def create_course_outcome(
    course_id: int,
    outcome: CourseOutcomeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new course outcome"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Check for duplicate
    existing = db.query(CourseOutcome).filter(
        CourseOutcome.course_id == course_id,
        CourseOutcome.co_number == outcome.co_number
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail=f"CO-{outcome.co_number} already exists")
    
    db_outcome = CourseOutcome(**outcome.dict())
    db.add(db_outcome)
    db.commit()
    db.refresh(db_outcome)
    
    return db_outcome


@router.post("/generate-mapping", response_model=MappingMatrixResponse)
async def generate_co_po_mapping(
    request: MappingMatrixRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Generate AI-powered CO-PO mapping"""
    try:
        mapping_service = MappingService()
        results = mapping_service.generate_mapping(
            cos=request.course_outcomes,
            pos=request.program_outcomes,
            method=request.method
        )
        return MappingMatrixResponse(**results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


@router.get("/courses/{course_id}/matrix")
async def get_mapping_matrix(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get CO-PO mapping matrix for a course"""
    course_outcomes = db.query(CourseOutcome).filter(
        CourseOutcome.course_id == course_id,
        CourseOutcome.is_active == True
    ).order_by(CourseOutcome.co_number).all()
    
    if not course_outcomes:
        raise HTTPException(status_code=404, detail="No course outcomes found")
    
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()
    
    matrix = []
    for co in course_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(COPOMapping).filter(
                COPOMapping.course_outcome_id == co.id,
                COPOMapping.program_outcome_id == po.id
            ).first()
            
            if mapping:
                row.append({
                    "strength": mapping.mapping_strength,
                    "confidence": float(mapping.ai_confidence) if mapping.ai_confidence else None
                })
            else:
                row.append({"strength": 0, "confidence": None})
        matrix.append(row)
    
    return {
        "course_id": course_id,
        "course_outcomes": [{"id": co.id, "number": co.co_number, "title": co.title} for co in course_outcomes],
        "program_outcomes": [{"id": po.id, "number": po.po_number, "title": po.title} for po in program_outcomes],
        "matrix": matrix
    }


@router.post("/upload-outcomes")
async def upload_outcomes_file(
    file: UploadFile = File(...),
    course_id: int = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Upload course outcomes from CSV file"""
    try:
        contents = await file.read()
        
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents))
        elif file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format")
        
        required_cols = ['co_number', 'title', 'description']
        if not all(col in df.columns for col in required_cols):
            raise HTTPException(status_code=400, detail=f"Missing required columns: {required_cols}")
        
        created_count = 0
        errors = []
        
        for idx, row in df.iterrows():
            try:
                outcome = CourseOutcome(
                    course_id=course_id,
                    co_number=int(row['co_number']),
                    title=row['title'],
                    description=row['description'],
                    bloom_level=row.get('bloom_level'),
                    domain=row.get('domain')
                )
                db.add(outcome)
                created_count += 1
            except Exception as e:
                errors.append(f"Row {idx + 1}: {str(e)}")
        
        if created_count > 0:
            db.commit()
        
        return {
            "message": f"Successfully uploaded {created_count} outcomes",
            "created": created_count,
            "errors": errors if errors else None
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# Lab Outcome Endpoints
@router.get("/courses/{course_id}/lab-outcomes", response_model=List[LabOutcomeResponse])
async def get_lab_outcomes(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all lab outcomes for a course"""
    # Verify course exists
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail=f"Course with id {course_id} not found")
    
    outcomes = db.query(LabOutcome).filter(
        LabOutcome.course_id == course_id,
        LabOutcome.is_active == True
    ).order_by(LabOutcome.lo_number).all()
    
    return outcomes if outcomes else []


@router.post("/courses/{course_id}/lab-outcomes", response_model=LabOutcomeResponse)
async def create_lab_outcome(
    course_id: int,
    outcome: LabOutcomeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new lab outcome"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Check for duplicate
    existing = db.query(LabOutcome).filter(
        LabOutcome.course_id == course_id,
        LabOutcome.lo_number == outcome.lo_number
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail=f"LO-{outcome.lo_number} already exists")
    
    outcome_dict = outcome.dict()
    outcome_dict['course_id'] = course_id
    db_outcome = LabOutcome(**outcome_dict)
    db.add(db_outcome)
    db.commit()
    db.refresh(db_outcome)
    
    return db_outcome


@router.post("/generate-lab-mapping", response_model=MappingMatrixResponse)
async def generate_lo_po_mapping(
    request: LabMappingMatrixRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Generate AI-powered LO-PO mapping"""
    try:
        mapping_service = MappingService()
        results = mapping_service.generate_mapping(
            cos=request.lab_outcomes,  # Reuse the same method, just different input
            pos=request.program_outcomes,
            method=request.method
        )
        return MappingMatrixResponse(**results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


@router.get("/courses/{course_id}/lab-matrix")
async def get_lab_mapping_matrix(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get LO-PO mapping matrix for a course"""
    lab_outcomes = db.query(LabOutcome).filter(
        LabOutcome.course_id == course_id,
        LabOutcome.is_active == True
    ).order_by(LabOutcome.lo_number).all()
    
    if not lab_outcomes:
        raise HTTPException(status_code=404, detail="No lab outcomes found")
    
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()
    
    matrix = []
    for lo in lab_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(LOPOMapping).filter(
                LOPOMapping.lab_outcome_id == lo.id,
                LOPOMapping.program_outcome_id == po.id
            ).first()
            
            if mapping:
                row.append({
                    "strength": mapping.mapping_strength,
                    "confidence": float(mapping.ai_confidence) if mapping.ai_confidence else None
                })
            else:
                row.append({"strength": 0, "confidence": None})
        matrix.append(row)
    
    return {
        "course_id": course_id,
        "lab_outcomes": [{"id": lo.id, "number": lo.lo_number, "title": lo.title} for lo in lab_outcomes],
        "program_outcomes": [{"id": po.id, "number": po.po_number, "title": po.title} for po in program_outcomes],
        "matrix": matrix
    }


@router.get("/courses/{course_id}/combined-matrix")
async def get_combined_mapping_matrix(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get combined CO-PO-LO mapping matrix for a course"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Get all outcomes
    course_outcomes = db.query(CourseOutcome).filter(
        CourseOutcome.course_id == course_id,
        CourseOutcome.is_active == True
    ).order_by(CourseOutcome.co_number).all()
    
    lab_outcomes = db.query(LabOutcome).filter(
        LabOutcome.course_id == course_id,
        LabOutcome.is_active == True
    ).order_by(LabOutcome.lo_number).all()
    
    # Get program outcomes
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()
    
    if not program_outcomes:
        raise HTTPException(status_code=404, detail="No program outcomes found")
    
    # Build combined matrix
    matrix = []
    outcomes_list = []
    
    # Add CO rows
    for co in course_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(COPOMapping).filter(
                COPOMapping.course_outcome_id == co.id,
                COPOMapping.program_outcome_id == po.id
            ).first()
            
            if mapping:
                row.append({
                    "strength": mapping.mapping_strength,
                    "confidence": float(mapping.ai_confidence) if mapping.ai_confidence else None,
                    "type": "co"
                })
            else:
                row.append({"strength": 0, "confidence": None, "type": "co"})
        matrix.append(row)
        outcomes_list.append({
            "id": co.id,
            "type": "co",
            "number": co.co_number,
            "title": co.title
        })
    
    # Add LO rows
    for lo in lab_outcomes:
        row = []
        for po in program_outcomes:
            mapping = db.query(LOPOMapping).filter(
                LOPOMapping.lab_outcome_id == lo.id,
                LOPOMapping.program_outcome_id == po.id
            ).first()
            
            if mapping:
                row.append({
                    "strength": mapping.mapping_strength,
                    "confidence": float(mapping.ai_confidence) if mapping.ai_confidence else None,
                    "type": "lo"
                })
            else:
                row.append({"strength": 0, "confidence": None, "type": "lo"})
        matrix.append(row)
        outcomes_list.append({
            "id": lo.id,
            "type": "lo",
            "number": lo.lo_number,
            "title": lo.title
        })
    
    return {
        "course_id": course_id,
        "outcomes": outcomes_list,
        "program_outcomes": [{"id": po.id, "number": po.po_number, "title": po.title} for po in program_outcomes],
        "matrix": matrix
    }


@router.post(
    "/courses/{course_id}/co-po-mappings",
    response_model=SaveMappingResponse,
    status_code=status.HTTP_200_OK
)
async def save_co_po_mappings(
    course_id: int,
    payload: SaveCOPOMappingsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Persist CO-PO mapping strengths for a course"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).all()
    
    if not program_outcomes:
        raise HTTPException(status_code=404, detail="No program outcomes found for this course")
    
    valid_po_ids = {po.id for po in program_outcomes}
    updated_count = 0
    removed_count = 0
    
    for mapping_row in payload.mappings:
        course_outcome = db.query(CourseOutcome).filter(
            CourseOutcome.id == mapping_row.course_outcome_id,
            CourseOutcome.course_id == course_id
        ).first()
        
        if not course_outcome:
            raise HTTPException(
                status_code=400,
                detail=f"Course outcome {mapping_row.course_outcome_id} does not belong to course {course_id}"
            )
        
        for mapping in mapping_row.mappings:
            if mapping.program_outcome_id not in valid_po_ids:
                raise HTTPException(
                    status_code=400,
                    detail=f"Program outcome {mapping.program_outcome_id} is not part of course program {course.program_id}"
                )
            
            existing = db.query(COPOMapping).filter(
                COPOMapping.course_outcome_id == course_outcome.id,
                COPOMapping.program_outcome_id == mapping.program_outcome_id
            ).first()
            
            if mapping.strength <= 0:
                if existing:
                    db.delete(existing)
                    removed_count += 1
                continue
            
            ai_confidence = Decimal(str(mapping.ai_confidence)) if mapping.ai_confidence is not None else None
            
            if existing:
                existing.mapping_strength = mapping.strength
                existing.ai_confidence = ai_confidence
                existing.is_manual_override = True
                existing.mapped_by = current_user.id
                updated_count += 1
            else:
                new_mapping = COPOMapping(
                    course_outcome_id=course_outcome.id,
                    program_outcome_id=mapping.program_outcome_id,
                    mapping_strength=mapping.strength,
                    ai_confidence=ai_confidence,
                    is_manual_override=True,
                    mapped_by=current_user.id
                )
                db.add(new_mapping)
                updated_count += 1
    
    db.commit()
    
    return SaveMappingResponse(
        updated=updated_count,
        removed=removed_count,
        message=f"Saved {updated_count} mappings and removed {removed_count} entries"
    )


@router.post(
    "/courses/{course_id}/lo-po-mappings",
    response_model=SaveMappingResponse,
    status_code=status.HTTP_200_OK
)
async def save_lo_po_mappings(
    course_id: int,
    payload: SaveLOPOMappingsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Persist LO-PO mapping strengths for a course"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == course.program_id,
        ProgramOutcome.is_active == True
    ).all()
    
    if not program_outcomes:
        raise HTTPException(status_code=404, detail="No program outcomes found for this course")
    
    valid_po_ids = {po.id for po in program_outcomes}
    updated_count = 0
    removed_count = 0
    
    for mapping_row in payload.mappings:
        lab_outcome = db.query(LabOutcome).filter(
            LabOutcome.id == mapping_row.lab_outcome_id,
            LabOutcome.course_id == course_id
        ).first()
        
        if not lab_outcome:
            raise HTTPException(
                status_code=400,
                detail=f"Lab outcome {mapping_row.lab_outcome_id} does not belong to course {course_id}"
            )
        
        for mapping in mapping_row.mappings:
            if mapping.program_outcome_id not in valid_po_ids:
                raise HTTPException(
                    status_code=400,
                    detail=f"Program outcome {mapping.program_outcome_id} is not part of course program {course.program_id}"
                )
            
            existing = db.query(LOPOMapping).filter(
                LOPOMapping.lab_outcome_id == lab_outcome.id,
                LOPOMapping.program_outcome_id == mapping.program_outcome_id
            ).first()
            
            if mapping.strength <= 0:
                if existing:
                    db.delete(existing)
                    removed_count += 1
                continue
            
            ai_confidence = Decimal(str(mapping.ai_confidence)) if mapping.ai_confidence is not None else None
            
            if existing:
                existing.mapping_strength = mapping.strength
                existing.ai_confidence = ai_confidence
                existing.is_manual_override = True
                existing.mapped_by = current_user.id
                updated_count += 1
            else:
                new_mapping = LOPOMapping(
                    lab_outcome_id=lab_outcome.id,
                    program_outcome_id=mapping.program_outcome_id,
                    mapping_strength=mapping.strength,
                    ai_confidence=ai_confidence,
                    is_manual_override=True,
                    mapped_by=current_user.id
                )
                db.add(new_mapping)
                updated_count += 1
    
    db.commit()
    
    return SaveMappingResponse(
        updated=updated_count,
        removed=removed_count,
        message=f"Saved {updated_count} mappings and removed {removed_count} entries"
    )


@router.post("/upload-lab-outcomes")
async def upload_lab_outcomes_file(
    file: UploadFile = File(...),
    course_id: int = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Upload lab outcomes from CSV file"""
    try:
        contents = await file.read()
        
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents))
        elif file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format")
        
        required_cols = ['lo_number', 'title', 'description']
        if not all(col in df.columns for col in required_cols):
            raise HTTPException(status_code=400, detail=f"Missing required columns: {required_cols}")
        
        created_count = 0
        errors = []
        
        for idx, row in df.iterrows():
            try:
                outcome = LabOutcome(
                    course_id=course_id,
                    lo_number=int(row['lo_number']),
                    title=row['title'],
                    description=row['description'],
                    bloom_level=row.get('bloom_level'),
                    domain=row.get('domain')
                )
                db.add(outcome)
                created_count += 1
            except Exception as e:
                errors.append(f"Row {idx + 1}: {str(e)}")
        
        if created_count > 0:
            db.commit()
        
        return {
            "message": f"Successfully uploaded {created_count} lab outcomes",
            "created": created_count,
            "errors": errors if errors else None
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/programs/{program_id}/outcomes", response_model=List[ProgramOutcomeResponse])
async def get_program_outcomes(
    program_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all program outcomes for a specific program"""
    # Check if program exists
    program = db.query(Program).filter(Program.id == program_id).first()
    if not program:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Program with ID {program_id} not found"
        )
    
    # Get program outcomes
    program_outcomes = db.query(ProgramOutcome).filter(
        ProgramOutcome.program_id == program_id,
        ProgramOutcome.is_active == True
    ).order_by(ProgramOutcome.po_number).all()
    
    return program_outcomes

@router.delete("/courses/{course_id}/outcomes/{outcome_id}", status_code=status.HTTP_200_OK)
async def delete_course_outcome(
    course_id: int,
    outcome_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a course outcome"""
    outcome = db.query(CourseOutcome).filter(
        CourseOutcome.id == outcome_id,
        CourseOutcome.course_id == course_id
    ).first()
    
    if not outcome:
        raise HTTPException(status_code=404, detail="Course outcome not found")
    
    # Delete associated mappings first
    db.query(COPOMapping).filter(
        COPOMapping.course_outcome_id == outcome_id
    ).delete(synchronize_session=False)
    
    db.delete(outcome)
    db.commit()
    
    return {"message": f"Course outcome {outcome_id} deleted successfully"}


@router.delete("/courses/{course_id}/lab-outcomes/{outcome_id}", status_code=status.HTTP_200_OK)
async def delete_lab_outcome(
    course_id: int,
    outcome_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a lab outcome"""
    outcome = db.query(LabOutcome).filter(
        LabOutcome.id == outcome_id,
        LabOutcome.course_id == course_id
    ).first()
    
    if not outcome:
        raise HTTPException(status_code=404, detail="Lab outcome not found")
    
    # Delete associated mappings first
    db.query(LOPOMapping).filter(
        LOPOMapping.lab_outcome_id == outcome_id
    ).delete(synchronize_session=False)
    
    db.delete(outcome)
    db.commit()
    
    return {"message": f"Lab outcome {outcome_id} deleted successfully"}