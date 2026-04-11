"""
Create sample data for testing
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.database import SessionLocal, engine, Base
from app.models.co_po_models import *
from app.core.security import get_password_hash
from decimal import Decimal
import random

def create_sample_data():
    """Create comprehensive sample data"""
    
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    
    try:
        print("Creating sample data...")
        
        # Create Department
        dept = Department(
            name="Computer Science and Engineering",
            code="CSE"
        )
        db.add(dept)
        db.flush()
        
        # Create Admin User
        admin_user = User(
            username="admin",
            email="admin@university.edu",
            password_hash=get_password_hash("admin123"),
            full_name="System Administrator",
            role="admin",
            department_id=dept.id
        )
        db.add(admin_user)
        db.flush()
        
        # Create Faculty User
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
        program = Program(
            name="Bachelor of Technology in Computer Science",
            code="BTECHCS",
            department_id=dept.id,
            accreditation_body="ABET"
        )
        db.add(program)
        db.flush()
        
        # Create Program Outcomes
        po_descriptions = [
            "Analyze complex computing problems and apply principles",
            "Design, implement, and evaluate computing solutions",
            "Communicate effectively in professional contexts",
            "Recognize professional responsibilities",
            "Function effectively as a team member",
            "Apply computer science theory"
        ]
        
        pos = []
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
            pos.append(po)
        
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
        
        # Create Course Outcomes
        co_descriptions = [
            "Analyze time and space complexity of algorithms",
            "Implement various data structures",
            "Design efficient algorithms",
            "Evaluate algorithm performance",
            "Apply appropriate data structures"
        ]
        
        cos = []
        for i, desc in enumerate(co_descriptions, 1):
            co = CourseOutcome(
                course_id=course.id,
                co_number=i,
                title=f"Course Outcome {i}",
                description=desc,
                bloom_level="Apply",
                domain="Cognitive",
                weightage=Decimal("1.0")
            )
            db.add(co)
            cos.append(co)
        
        db.flush()
        
        # Create CO-PO Mappings
        mapping_matrix = [
            [3, 2, 1, 0, 1, 2],
            [2, 3, 2, 1, 0, 1],
            [1, 2, 3, 2, 1, 0],
            [0, 1, 2, 3, 2, 1],
            [1, 0, 1, 2, 3, 2]
        ]
        
        for i, co in enumerate(cos):
            for j, po in enumerate(pos):
                if mapping_matrix[i][j] > 0:
                    mapping = COPOMapping(
                        course_outcome_id=co.id,
                        program_outcome_id=po.id,
                        mapping_strength=mapping_matrix[i][j],
                        ai_confidence=Decimal(str(0.8 + random.random() * 0.15)),
                        is_manual_override=False,
                        mapped_by=faculty_user.id
                    )
                    db.add(mapping)
        
        # Create Students
        students = []
        for i in range(1, 21):  # 20 students
            student = Student(
                student_id=f"2021CS{i:03d}",
                name=f"Student {i}",
                email=f"student{i}@university.edu",
                program_id=program.id,
                batch_year=2021
            )
            db.add(student)
            students.append(student)
        
        db.flush()
        
        # Create Assessment Type
        assessment_type = AssessmentType(
            name="Midterm Exam",
            category="direct",
            weightage=Decimal("1.0")
        )
        db.add(assessment_type)
        db.flush()
        
        # Create Assessments and Student Scores
        for co in cos:
            assessment = Assessment(
                course_id=course.id,
                assessment_type_id=assessment_type.id,
                name=f"Midterm - CO{co.co_number}",
                max_marks=Decimal("100"),
                co_mappings={f"CO-{co.co_number}": 1.0}
            )
            db.add(assessment)
            db.flush()
            
            # Add student scores
            for student in students:
                score = random.uniform(50, 95)
                student_assessment = StudentAssessment(
                    assessment_id=assessment.id,
                    student_id=student.id,
                    marks_obtained=Decimal(str(score))
                )
                db.add(student_assessment)
        
        db.commit()
        print("✅ Sample data created successfully!")
        print("\n📝 Login credentials:")
        print("Admin - username: admin, password: admin123")
        print("Faculty - username: faculty, password: faculty123")
        
    except Exception as e:
        db.rollback()
        print(f"❌ Error creating sample data: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    create_sample_data()