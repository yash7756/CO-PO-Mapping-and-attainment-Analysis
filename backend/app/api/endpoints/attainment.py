"""
Attainment Analysis API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile
from sqlalchemy.orm import Session
from typing import Optional
import pandas as pd
import io
import numpy as np
from decimal import Decimal

from app.models.database import get_db
from app.models.co_po_models import (
    Course, Student, Assessment, StudentAssessment,
    AttainmentCalculation, User, COPOMapping, CourseOutcome
)
from app.models.schemas import (
    AttainmentCalculationRequest,
    FileUploadResponse
)
from app.core.security import get_current_user
from app.services.attainment_service import AttainmentService

router = APIRouter()


@router.post("/upload-data", response_model=FileUploadResponse)
async def upload_student_data(
    file: UploadFile = File(...),
    course_id: int = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Upload student performance data - handles multiple formats"""
    try:
        # Verify course
        course = db.query(Course).filter(Course.id == course_id).first()
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        # Read file
        contents = await file.read()
        
        # Try reading with header first
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents))
        elif file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(io.BytesIO(contents), sheet_name=0)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format")
        
        print(f"📊 Initial DataFrame shape: {df.shape}")
        print(f"📋 Initial columns: {df.columns.tolist()}")
        
        # Check if file has proper headers (check for "Unnamed" columns)
        unnamed_count = sum(1 for col in df.columns if str(col).startswith('Unnamed'))
        
        if unnamed_count > len(df.columns) * 0.5:  # More than 50% unnamed columns
            print("⚠️  Detected headerless file, re-reading with header detection...")
            
            # Re-read without assuming first row is header
            if file.filename.endswith('.csv'):
                df = pd.read_csv(io.BytesIO(contents), header=None)
            else:
                df = pd.read_excel(io.BytesIO(contents), sheet_name=0, header=None)
            
            print(f"📊 Re-read DataFrame shape: {df.shape}")
            print(f"📋 First row values: {df.iloc[0].tolist()}")
            
            # Check if first row looks like headers (contains "CO", "Student", etc.)
            first_row = df.iloc[0].astype(str).str.upper()
            has_co_in_first_row = any('CO' in str(val) for val in first_row)
            has_student_in_first_row = any('STUDENT' in str(val) or 'ROLL' in str(val) or 'ID' in str(val) for val in first_row)
            
            if has_co_in_first_row or has_student_in_first_row:
                print("✅ First row looks like headers, using it")
                df.columns = df.iloc[0]
                df = df.iloc[1:].reset_index(drop=True)
            else:
                print("⚠️  First row doesn't look like headers, creating default column names")
                # Create column names: Student_ID, Student_Name, CO1, CO2, etc.
                col_names = ['Student_ID', 'Student_Name'] + [f'CO{i}' for i in range(1, len(df.columns) - 1)]
                df.columns = col_names
        
        print(f"📊 Final DataFrame shape: {df.shape}")
        print(f"📋 Final columns: {df.columns.tolist()}")
        print(f"👀 First 3 rows:\n{df.head(3)}")
        
        # Strip whitespace from column names
        df.columns = df.columns.astype(str).str.strip()
        
        # Check for standard format
        standard_cols = ['student_id', 'assessment_name', 'co_mapped', 'score', 'max_score']
        df_lower_cols = {str(col).lower(): col for col in df.columns}
        has_standard = all(col.lower() in df_lower_cols for col in standard_cols)
        
        if has_standard:
            print("✅ Detected standard format")
            df = df.rename(columns={
                df_lower_cols['student_id']: 'student_id',
                df_lower_cols['assessment_name']: 'assessment_name',
                df_lower_cols['co_mapped']: 'co_mapped',
                df_lower_cols['score']: 'score',
                df_lower_cols['max_score']: 'max_score'
            })
        else:
            print("✅ Converting from CO-column format...")
            
            # Find student ID column
            student_id_col = None
            for col in df.columns:
                col_lower = str(col).lower()
                if any(x in col_lower for x in ['student', 'roll', 'id', 'regno', 'reg', 'enroll']):
                    if 'name' not in col_lower:
                        student_id_col = col
                        break
            
            if not student_id_col:
                # Use first column
                student_id_col = df.columns[0]
                print(f"⚠️  Using first column as Student ID: {student_id_col}")
            else:
                print(f"✅ Found Student ID column: {student_id_col}")
            
            # Find CO columns
            co_columns = []
            for col in df.columns:
                col_str = str(col).upper()
                if 'CO' in col_str and col != student_id_col:
                    # Check if it's not a name column
                    if 'NAME' not in col_str:
                        co_columns.append(col)
            
            if not co_columns:
                raise HTTPException(
                    status_code=400,
                    detail=f"Could not find CO columns. Columns found: {df.columns.tolist()[:10]}... Please ensure your CSV has CO1, CO2, etc. as column headers."
                )
            
            print(f"✅ Found {len(co_columns)} CO columns: {co_columns}")
            
            # Convert to standard format
            # First, determine max scores for each CO column
            col_max_scores = {}
            import re
            
            for co_col in co_columns:
                col_str = str(co_col).upper()
                max_score = 10  # Default
                
                # Check if column header contains max score info like "Q.1(10M)" or "Q.2(5M)"
                max_score_match = re.search(r'\((\d+)M\)', col_str)
                if max_score_match:
                    max_score = int(max_score_match.group(1))
                    print(f"  Detected max_score={max_score} from column header: {co_col}")
                else:
                    # Heuristic: if all scores in this column are ≤ 5, assume max is 5
                    # if all scores are ≤ 10, assume max is 10, etc.
                    try:
                        col_scores = df[co_col].dropna()
                        col_scores_numeric = pd.to_numeric(col_scores, errors='coerce').dropna()
                        
                        if len(col_scores_numeric) > 0:
                            max_value_in_col = col_scores_numeric.max()
                            
                            # Determine likely max score based on data
                            if max_value_in_col <= 5:
                                max_score = 5
                            elif max_value_in_col <= 10:
                                max_score = 10
                            elif max_value_in_col <= 20:
                                max_score = 20
                            elif max_value_in_col <= 50:
                                max_score = 50
                            else:
                                max_score = 100
                            
                            print(f"  Inferred max_score={max_score} for {co_col} (max value: {max_value_in_col})")
                    except Exception as e:
                        print(f"⚠️ Error calculating max score for {co_col}: {e}")
                
                col_max_scores[co_col] = max_score

            records = []
            for idx, row in df.iterrows():
                student_id = str(row[student_id_col]).strip()
                
                # Skip empty rows
                if pd.isna(student_id) or student_id == '' or student_id.lower() == 'nan':
                    continue
                
                for co_col in co_columns:
                    # Extract CO number
                    col_str = str(co_col).upper()
                    match = re.search(r'CO[- ]?(\d+)', col_str)
                    
                    if not match:
                        # Try just finding digits after "CO"
                        match = re.search(r'(\d+)', col_str)
                    
                    if not match:
                        continue
                    
                    co_number = int(match.group(1))
                    score = row[co_col]
                    
                    # Skip empty scores
                    if pd.isna(score) or score == '':
                        continue
                    
                    try:
                        score = float(score)
                    except (ValueError, TypeError):
                        continue
                    
                    records.append({
                        'student_id': student_id,
                        'assessment_name': f'CO{co_number} Attainment',
                        'co_mapped': co_number,
                        'score': score,
                        'max_score': col_max_scores.get(co_col, 10)
                    })
            
            if not records:
                raise HTTPException(
                    status_code=400,
                    detail="No valid data found in the file. Please check the format."
                )
            
            print(f"✅ Converted {len(records)} records from {len(df)} students")
            df = pd.DataFrame(records)
        
        # Process records
        records_processed = 0
        errors = []
        
        from app.models.co_po_models import AssessmentType
        assessment_type = db.query(AssessmentType).first()
        
        if not assessment_type:
            assessment_type = AssessmentType(
                name="General Assessment",
                category="direct",
                weightage=Decimal("1.0")
            )
            db.add(assessment_type)
            db.flush()
        
        for idx, row in df.iterrows():
            try:
                student_id_str = str(row['student_id']).strip()
                
                student = db.query(Student).filter(
                    Student.student_id == student_id_str
                ).first()
                
                if not student:
                    student = Student(
                        student_id=student_id_str,
                        name=f"Student {student_id_str}",
                        program_id=course.program_id,
                        batch_year=2024
                    )
                    db.add(student)
                    db.flush()
                
                                # ADD THIS CODE RIGHT AFTER CREATING/FINDING THE STUDENT ⬇️⬇️⬇️

                # Enroll student in course if not already enrolled
                from app.models.co_po_models import CourseEnrollment
                existing_enrollment = db.query(CourseEnrollment).filter(
                    CourseEnrollment.student_id == student.id,
                    CourseEnrollment.course_id == course_id
                ).first()

                if not existing_enrollment:
                    enrollment = CourseEnrollment(
                        student_id=student.id,
                        course_id=course_id,
                        status="enrolled"
                    )
                    db.add(enrollment)
                    db.flush()

                # ⬆️⬆️⬆️ END OF NEW CODE

                

                assessment_name = str(row['assessment_name'])
                co_mapped = int(row['co_mapped'])

                # Make assessment name unique per CO
                unique_assessment_name = f"{assessment_name} - CO{co_mapped}"

                assessment = db.query(Assessment).filter(
                    Assessment.course_id == course_id,
                    Assessment.name == unique_assessment_name  # ✅ Now unique per CO
                ).first()

                if not assessment:
                    assessment = Assessment(
                        course_id=course_id,
                        assessment_type_id=assessment_type.id,
                        name=unique_assessment_name,  # ✅ Use unique name
                        max_marks=Decimal(str(row['max_score'])),
                        co_mappings={f"CO-{co_mapped}": 1.0}
                    )
                    db.add(assessment)
                    db.flush()
                                
                if not assessment:
                    print(f"Creating new assessment: {assessment_name} for CO-{co_mapped}")
                    assessment = Assessment(
                        course_id=course_id,
                        assessment_type_id=assessment_type.id,
                        name=assessment_name,
                        max_marks=Decimal(str(row['max_score'])),
                        co_mappings={f"CO-{co_mapped}": 1.0}
                    )
                    db.add(assessment)
                    db.flush()
                
                existing = db.query(StudentAssessment).filter(
                    StudentAssessment.assessment_id == assessment.id,
                    StudentAssessment.student_id == student.id
                ).first()
                
                if existing:
                    existing.marks_obtained = Decimal(str(row['score']))
                else:
                    student_assessment = StudentAssessment(
                        assessment_id=assessment.id,
                        student_id=student.id,
                        marks_obtained=Decimal(str(row['score']))
                    )
                    db.add(student_assessment)
                
                records_processed += 1
                
            except Exception as e:
                errors.append(f"Row {idx + 1}: {str(e)}")
        
        if records_processed > 0:
            db.commit()
        
        return FileUploadResponse(
            filename=file.filename,
            file_size=len(contents),
            upload_time=pd.Timestamp.now(),
            status="success" if records_processed > 0 else "failed",
            records_processed=records_processed,
            errors=errors if errors else None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


@router.post("/upload-lo-data", response_model=FileUploadResponse)
async def upload_lab_student_data(
    file: UploadFile = File(...),
    course_id: int = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Upload student lab performance data — same flexible format as CO upload but for LOs"""
    import re
    try:
        course = db.query(Course).filter(Course.id == course_id).first()
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")

        contents = await file.read()
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents))
        elif file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(io.BytesIO(contents), sheet_name=0)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format")

        df.columns = df.columns.astype(str).str.strip()

        # ── Detect format ───────────────────────────────────────────────────
        standard_cols = ['student_id', 'assessment_name', 'lo_mapped', 'score', 'max_score']
        df_lower = {c.lower(): c for c in df.columns}
        has_standard = all(c in df_lower for c in standard_cols)

        if has_standard:
            df = df.rename(columns={
                df_lower['student_id']: 'student_id',
                df_lower['assessment_name']: 'assessment_name',
                df_lower['lo_mapped']: 'lo_mapped',
                df_lower['score']: 'score',
                df_lower['max_score']: 'max_score',
            })
        else:
            # Wide format: columns like LO1, LO2, LO3 …
            student_id_col = None
            for col in df.columns:
                cl = col.lower()
                if any(x in cl for x in ['student', 'roll', 'id', 'regno', 'enroll']) and 'name' not in cl:
                    student_id_col = col
                    break
            if not student_id_col:
                student_id_col = df.columns[0]

            lo_columns = [c for c in df.columns if re.search(r'LO', c.upper()) and 'NAME' not in c.upper() and c != student_id_col]
            if not lo_columns:
                raise HTTPException(status_code=400, detail=f"No LO columns found. Columns: {df.columns.tolist()[:10]}")

            col_max_scores = {}
            for lo_col in lo_columns:
                try:
                    nums = pd.to_numeric(df[lo_col], errors='coerce').dropna()
                    mv = nums.max() if len(nums) > 0 else 10
                    col_max_scores[lo_col] = 5 if mv <= 5 else 10 if mv <= 10 else 20 if mv <= 20 else 50 if mv <= 50 else 100
                except Exception:
                    col_max_scores[lo_col] = 10

            records = []
            for _, row in df.iterrows():
                sid = str(row[student_id_col]).strip()
                if pd.isna(sid) or sid in ('', 'nan'):
                    continue
                for lo_col in lo_columns:
                    m = re.search(r'LO[- ]?(\d+)', lo_col.upper())
                    if not m:
                        m = re.search(r'(\d+)', lo_col)
                    if not m:
                        continue
                    lo_num = int(m.group(1))
                    score = row[lo_col]
                    if pd.isna(score) or score == '':
                        continue
                    try:
                        score = float(score)
                    except (ValueError, TypeError):
                        continue
                    records.append({
                        'student_id': sid,
                        'assessment_name': f'LO{lo_num} Attainment',
                        'lo_mapped': lo_num,
                        'score': score,
                        'max_score': col_max_scores.get(lo_col, 10),
                    })

            if not records:
                raise HTTPException(status_code=400, detail="No valid LO data found in file.")
            df = pd.DataFrame(records)

        # ── Persist to database ─────────────────────────────────────────────
        records_processed = 0
        errors = []

        from app.models.co_po_models import AssessmentType
        assessment_type = db.query(AssessmentType).first()
        if not assessment_type:
            assessment_type = AssessmentType(name="Lab Assessment", category="direct", weightage=Decimal("1.0"))
            db.add(assessment_type)
            db.flush()

        for idx, row in df.iterrows():
            try:
                sid_str = str(row['student_id']).strip()
                student = db.query(Student).filter(Student.student_id == sid_str).first()
                if not student:
                    student = Student(student_id=sid_str, name=f"Student {sid_str}", program_id=course.program_id, batch_year=2024)
                    db.add(student)
                    db.flush()

                from app.models.co_po_models import CourseEnrollment
                if not db.query(CourseEnrollment).filter(CourseEnrollment.student_id == student.id, CourseEnrollment.course_id == course_id).first():
                    db.add(CourseEnrollment(student_id=student.id, course_id=course_id, status="enrolled"))
                    db.flush()

                lo_num = int(row['lo_mapped'])
                asmnt_name = f"{row['assessment_name']} - LO{lo_num}"

                assessment = db.query(Assessment).filter(
                    Assessment.course_id == course_id,
                    Assessment.name == asmnt_name
                ).first()

                if not assessment:
                    assessment = Assessment(
                        course_id=course_id,
                        assessment_type_id=assessment_type.id,
                        name=asmnt_name,
                        max_marks=Decimal(str(row['max_score'])),
                        co_mappings={f"LO-{lo_num}": 1.0}
                    )
                    db.add(assessment)
                    db.flush()

                existing = db.query(StudentAssessment).filter(
                    StudentAssessment.assessment_id == assessment.id,
                    StudentAssessment.student_id == student.id
                ).first()

                if existing:
                    existing.marks_obtained = Decimal(str(row['score']))
                else:
                    db.add(StudentAssessment(assessment_id=assessment.id, student_id=student.id, marks_obtained=Decimal(str(row['score']))))

                records_processed += 1
            except Exception as e:
                errors.append(f"Row {idx + 1}: {str(e)}")

        if records_processed > 0:
            db.commit()

        return FileUploadResponse(
            filename=file.filename,
            file_size=len(contents),
            upload_time=pd.Timestamp.now(),
            status="success" if records_processed > 0 else "failed",
            records_processed=records_processed,
            errors=errors if errors else None
        )

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


@router.post("/calculate")
async def calculate_attainment(
    request: AttainmentCalculationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Calculate CO and PO attainment"""
    try:
        # Verify course
        course = db.query(Course).filter(Course.id == request.course_id).first()
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        # ADD THIS DEBUG SECTION:
        print(f"\n{'='*80}")
        print(f"🔍 CALCULATE ATTAINMENT DEBUG - Course ID: {request.course_id}")
        print(f"{'='*80}")
        
        # Get assessments
        assessments = db.query(Assessment).filter(
            Assessment.course_id == request.course_id
        ).all()
        
        print(f"\n📊 Found {len(assessments)} assessments:")
        for idx, a in enumerate(assessments, 1):
            student_count = len(a.student_assessments)
            print(f"\n{idx}. Assessment: {a.name}")
            print(f"   ID: {a.id}")
            print(f"   CO Mappings: {a.co_mappings}")
            print(f"   Max Marks: {a.max_marks}")
            print(f"   Student Records: {student_count}")
            
            # Show sample student scores
            if student_count > 0:
                sample = a.student_assessments[:3]
                print(f"   Sample scores: {[float(s.marks_obtained) for s in sample]}")
        
        print(f"{'='*80}\n")
        
        if not assessments:
            raise HTTPException(status_code=404, detail="No assessment data found")
        
        
        # Get course outcomes and CO-PO mappings
        course_outcomes = db.query(CourseOutcome).filter(
            CourseOutcome.course_id == request.course_id,
            CourseOutcome.is_active == True
        ).order_by(CourseOutcome.co_number).all()
        

        # ADD THIS: If no COs exist, check what COs are in the assessment data
        if not course_outcomes:
            # Find unique CO numbers from assessments
            assessments = db.query(Assessment).filter(
                Assessment.course_id == request.course_id
            ).all()
            
            co_numbers = set()
            for assessment in assessments:
                if assessment.co_mappings:
                    for key in assessment.co_mappings.keys():
                        match = re.search(r'CO-?(\d+)', key, re.IGNORECASE)
                        if match:
                            co_numbers.add(int(match.group(1)))
            
            # Create missing course outcomes
            for co_num in sorted(co_numbers):
                new_co = CourseOutcome(
                    course_id=request.course_id,
                    co_number=co_num,
                    title=f"Course Outcome {co_num}",
                    description=f"Auto-generated CO{co_num}",
                    is_active=True
                )
                db.add(new_co)
            
            db.flush()
            
            # Reload course outcomes
            course_outcomes = db.query(CourseOutcome).filter(
                CourseOutcome.course_id == request.course_id,
                CourseOutcome.is_active == True
            ).order_by(CourseOutcome.co_number).all()

        if not course_outcomes:
            raise HTTPException(status_code=404, detail="No course outcomes found and couldn't auto-create them")
        
        # Build CO-PO mapping matrix
        from app.models.co_po_models import ProgramOutcome
        program_outcomes = db.query(ProgramOutcome).filter(
            ProgramOutcome.program_id == course.program_id,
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
        
        # Prepare student data
        student_data = []
        for assessment in assessments:
            for sa in assessment.student_assessments:
                # Extract CO from assessment co_mappings
                co_mapped = None  # default
                        # Try multiple formats
                if assessment.co_mappings:
                    for key in assessment.co_mappings.keys():
                        # Try "CO-1" format
                        if key.startswith('CO-'):
                            try:
                                co_mapped = int(key.split('-')[1])
                                break
                            except (ValueError, IndexError):
                                pass
                        
                        # Try "CO1" format
                        if key.startswith('CO') and key[2:].isdigit():
                            try:
                                co_mapped = int(key[2:])
                                break
                            except ValueError:
                                pass
                
                # Extract from assessment name as fallback
                if co_mapped is None:
                    import re
                    match = re.search(r'CO[- ]?(\d+)', assessment.name, re.IGNORECASE)
                    if match:
                        co_mapped = int(match.group(1))
                
                # Skip if we still can't find CO mapping
                if co_mapped is None:
                    print(f"⚠️ Warning: Could not determine CO mapping for assessment {assessment.name} (mappings: {assessment.co_mappings})")
                    continue
                
                student_data.append({
                    'student_id': sa.student_id,
                    'assessment_name': assessment.name,
                    'co_mapped': co_mapped,
                    'score': float(sa.marks_obtained),
                    'max_score': float(assessment.max_marks)
                })
        print(f"📊 Prepared {len(student_data)} student data records")
        if student_data:
            print(f"📋 Sample records: {student_data[:3]}")

        if not student_data:
            raise HTTPException(status_code=404, detail="No student assessment data found")
        
        print(f"📊 Prepared {len(student_data)} student data records")

        df = pd.DataFrame(student_data)
        
        # Initialize service and calculate
        attainment_service = AttainmentService(
            threshold=float(request.threshold_percentage) / 100
        )
        
        results = attainment_service.calculate_attainment(
            df,
            np.array(co_po_matrix),
            request.method
        )
        
        # Save to database
        attainment_calc = AttainmentCalculation(
            course_id=request.course_id,
            semester=request.semester,
            academic_year=request.academic_year,
            threshold_percentage=Decimal(str(request.threshold_percentage)),
            method=request.method,
            co_attainments=results['co_attainment'],
            po_attainments=results['po_attainment'],
            overall_statistics=results['overall_stats'],
            calculated_by=current_user.id
        )
        
        db.add(attainment_calc)
        db.commit()
        db.refresh(attainment_calc)
        
        return {
            "id": attainment_calc.id,
            "course_id": attainment_calc.course_id,
            "semester": attainment_calc.semester,
            "academic_year": attainment_calc.academic_year,
            "threshold_percentage": float(attainment_calc.threshold_percentage),
            "method": attainment_calc.method,
            "co_attainments": attainment_calc.co_attainments,
            "po_attainments": attainment_calc.po_attainments,
            "overall_statistics": attainment_calc.overall_statistics,
            "calculation_date": attainment_calc.calculation_date
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/courses/{course_id}/results")
async def get_attainment_results(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get attainment results for a course"""
    results = db.query(AttainmentCalculation).filter(
        AttainmentCalculation.course_id == course_id
    ).order_by(AttainmentCalculation.calculation_date.desc()).all()
    
    if not results:
        raise HTTPException(status_code=404, detail="No results found")
    
    return results


@router.get("/at-risk")
async def get_at_risk_outcomes(
    course_id: int,
    risk_threshold: float = 0.7,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get at-risk outcomes"""
    # Get latest calculation
    result = db.query(AttainmentCalculation).filter(
        AttainmentCalculation.course_id == course_id
    ).order_by(AttainmentCalculation.calculation_date.desc()).first()
    
    if not result:
        raise HTTPException(status_code=404, detail="No attainment data found")
    
    attainment_service = AttainmentService()
    
    at_risk_analysis = attainment_service.identify_at_risk_outcomes(
        result.co_attainments,
        result.po_attainments,
        risk_threshold
    )
    
    return at_risk_analysis

@router.get("/courses/{course_id}/check-data")
async def check_assessment_data(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Check what assessment data exists for a course"""
    
    # Check students
    from app.models.co_po_models import CourseEnrollment
    enrollments = db.query(CourseEnrollment).filter(
        CourseEnrollment.course_id == course_id
    ).all()
    
    students = db.query(Student).filter(
        Student.id.in_([e.student_id for e in enrollments])
    ).all() if enrollments else []
    
    # Check assessments
    assessments = db.query(Assessment).filter(
        Assessment.course_id == course_id
    ).all()
    
    # Check student assessments
    total_records = 0
    if assessments:
        assessment_ids = [a.id for a in assessments]
        total_records = db.query(StudentAssessment).filter(
            StudentAssessment.assessment_id.in_(assessment_ids)
        ).count()
    
    return {
        "course_id": course_id,
        "total_students": len(students),
        "total_assessments": len(assessments),
        "total_student_assessment_records": total_records,
        "assessments": [
            {
                "id": a.id,
                "name": a.name,
                "co_mappings": a.co_mappings,
                "max_marks": float(a.max_marks)
            }
            for a in assessments
        ]
    }

@router.get("/debug/course/{course_id}/all-data")
async def debug_all_course_data(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Debug endpoint to see ALL data in database"""
    
    # Get all assessments for this course
    assessments = db.query(Assessment).filter(
        Assessment.course_id == course_id
    ).all()
    
    print(f"\n{'='*60}")
    print(f"🔍 DEBUG: Course {course_id} Data")
    print(f"{'='*60}")
    print(f"Total assessments found: {len(assessments)}")
    
    all_records = []
    co_summary = {}
    
    for assessment in assessments:
        print(f"\n📋 Assessment: {assessment.name}")
        print(f"   ID: {assessment.id}")
        print(f"   CO Mappings: {assessment.co_mappings}")
        print(f"   Max Marks: {assessment.max_marks}")
        
        # Get student assessments
        student_assessments = db.query(StudentAssessment).filter(
            StudentAssessment.assessment_id == assessment.id
        ).all()
        
        print(f"   Student records: {len(student_assessments)}")
        
        # Extract CO number from co_mappings
        co_mapped = None
        if assessment.co_mappings:
            for key in assessment.co_mappings.keys():
                if key.startswith('CO-'):
                    co_mapped = int(key.split('-')[1])
                    break
        
        if co_mapped:
            co_summary[co_mapped] = co_summary.get(co_mapped, 0) + len(student_assessments)
        
        for sa in student_assessments:
            student = db.query(Student).filter(Student.id == sa.student_id).first()
            all_records.append({
                'assessment_id': assessment.id,
                'assessment_name': assessment.name,
                'co_mappings': assessment.co_mappings,
                'co_mapped': co_mapped,
                'student_id': student.student_id if student else 'Unknown',
                'marks_obtained': float(sa.marks_obtained),
                'max_marks': float(assessment.max_marks),
                'percentage': float(sa.marks_obtained / assessment.max_marks * 100) if assessment.max_marks > 0 else 0
            })
    
    print(f"\n📊 CO Summary:")
    for co, count in sorted(co_summary.items()):
        print(f"   CO-{co}: {count} records")
    
    print(f"{'='*60}\n")
    
    return {
        'course_id': course_id,
        'total_assessments': len(assessments),
        'total_student_records': len(all_records),
        'co_summary': co_summary,
        'assessments': [
            {
                'id': a.id,
                'name': a.name,
                'co_mappings': a.co_mappings,
                'max_marks': float(a.max_marks),
                'student_count': len(a.student_assessments)
            }
            for a in assessments
        ],
        'sample_records': all_records[:20],
        'all_records': all_records
    }

@router.get("/debug/course/{course_id}/all-data")
async def debug_all_course_data(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Debug endpoint to see ALL data in database"""
    
    # Get all assessments for this course
    assessments = db.query(Assessment).filter(
        Assessment.course_id == course_id
    ).all()
    
    print(f"\n{'='*60}")
    print(f"🔍 DEBUG: Course {course_id} Data")
    print(f"{'='*60}")
    print(f"Total assessments found: {len(assessments)}")
    
    all_records = []
    co_summary = {}
    
    for assessment in assessments:
        print(f"\n📋 Assessment: {assessment.name}")
        print(f"   ID: {assessment.id}")
        print(f"   CO Mappings: {assessment.co_mappings}")
        print(f"   Max Marks: {assessment.max_marks}")
        
        # Get student assessments
        student_assessments = db.query(StudentAssessment).filter(
            StudentAssessment.assessment_id == assessment.id
        ).all()
        
        print(f"   Student records: {len(student_assessments)}")
        
        # Extract CO number from co_mappings
        co_mapped = None
        if assessment.co_mappings:
            for key in assessment.co_mappings.keys():
                if key.startswith('CO-'):
                    co_mapped = int(key.split('-')[1])
                    break
        
        if co_mapped:
            co_summary[co_mapped] = co_summary.get(co_mapped, 0) + len(student_assessments)
        
        for sa in student_assessments:
            student = db.query(Student).filter(Student.id == sa.student_id).first()
            all_records.append({
                'assessment_id': assessment.id,
                'assessment_name': assessment.name,
                'co_mappings': assessment.co_mappings,
                'co_mapped': co_mapped,
                'student_id': student.student_id if student else 'Unknown',
                'marks_obtained': float(sa.marks_obtained),
                'max_marks': float(assessment.max_marks),
                'percentage': float(sa.marks_obtained / assessment.max_marks * 100) if assessment.max_marks > 0 else 0
            })
    
    print(f"\n📊 CO Summary:")
    for co, count in sorted(co_summary.items()):
        print(f"   CO-{co}: {count} records")
    
    print(f"{'='*60}\n")
    
    return {
        'course_id': course_id,
        'total_assessments': len(assessments),
        'total_student_records': len(all_records),
        'co_summary': co_summary,
        'assessments': [
            {
                'id': a.id,
                'name': a.name,
                'co_mappings': a.co_mappings,
                'max_marks': float(a.max_marks),
                'student_count': len(a.student_assessments)
            }
            for a in assessments
        ],
        'sample_records': all_records[:20],
        'all_records': all_records
    }

@router.delete("/courses/{course_id}/assessment-data")
async def clear_course_data(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Clear all assessment and student data for a course"""
    try:
        # Verify course exists
        course = db.query(Course).filter(Course.id == course_id).first()
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        print(f"\n🗑️ Clearing data for course {course_id} ({course.code})")
        
        # Get all assessments for this course
        assessments = db.query(Assessment).filter(
            Assessment.course_id == course_id
        ).all()
        
        assessment_ids = [a.id for a in assessments]
        
        # Delete StudentAssessments first (foreign key dependency)
        if assessment_ids:
            deleted_sa = db.query(StudentAssessment).filter(
                StudentAssessment.assessment_id.in_(assessment_ids)
            ).delete(synchronize_session=False)
            print(f"   ✅ Deleted {deleted_sa} student assessment records")
        else:
            deleted_sa = 0
        
        # Delete Assessments
        deleted_assessments = db.query(Assessment).filter(
            Assessment.course_id == course_id
        ).delete(synchronize_session=False)
        print(f"   ✅ Deleted {deleted_assessments} assessments")
        
        # Delete AttainmentCalculations
        deleted_calcs = db.query(AttainmentCalculation).filter(
            AttainmentCalculation.course_id == course_id
        ).delete(synchronize_session=False)
        print(f"   ✅ Deleted {deleted_calcs} attainment calculations")
        
        # Commit the changes
        db.commit()
        
        print(f"   ✅ Course data cleared successfully\n")
        
        return {
            "message": "Course data cleared successfully",
            "deleted": {
                "student_assessments": deleted_sa,
                "assessments": deleted_assessments,
                "attainment_calculations": deleted_calcs
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print(f"   ❌ Error clearing data: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error clearing data: {str(e)}")