"""
Database Models
"""

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, JSON, DECIMAL
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.database import Base


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100))
    role = Column(String(20), default="faculty")
    department_id = Column(Integer, ForeignKey("departments.id"))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    department = relationship("Department", back_populates="users", foreign_keys=[department_id])
    courses = relationship("Course", back_populates="instructor")


class Department(Base):
    __tablename__ = "departments"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    code = Column(String(10), unique=True, nullable=False)
    head_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    users = relationship("User", back_populates="department", foreign_keys=[User.department_id])
    programs = relationship("Program", back_populates="department")


class Program(Base):
    __tablename__ = "programs"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"))
    accreditation_body = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    department = relationship("Department", back_populates="programs")
    program_outcomes = relationship("ProgramOutcome", back_populates="program")
    courses = relationship("Course", back_populates="program")
    students = relationship("Student", back_populates="program")


class ProgramOutcome(Base):
    __tablename__ = "program_outcomes"
    
    id = Column(Integer, primary_key=True, index=True)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False)
    po_number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    bloom_level = Column(String(20))
    domain = Column(String(20))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    program = relationship("Program", back_populates="program_outcomes")
    co_po_mappings = relationship("COPOMapping", back_populates="program_outcome")
    lo_po_mappings = relationship("LOPOMapping", back_populates="program_outcome")


class Course(Base):
    __tablename__ = "courses"
    
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    credits = Column(Integer, nullable=False)
    program_id = Column(Integer, ForeignKey("programs.id"))
    semester = Column(Integer, nullable=False)
    year = Column(Integer, nullable=False)
    instructor_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    program = relationship("Program", back_populates="courses")
    instructor = relationship("User", back_populates="courses")
    course_outcomes = relationship("CourseOutcome", back_populates="course")
    lab_outcomes = relationship("LabOutcome", back_populates="course")
    assessments = relationship("Assessment", back_populates="course")
    enrollments = relationship("CourseEnrollment", back_populates="course")
    end_semester_exams = relationship("EndSemesterExam", back_populates="course")

class CourseOutcome(Base):
    __tablename__ = "course_outcomes"
    
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    co_number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    bloom_level = Column(String(20))
    domain = Column(String(20))
    weightage = Column(DECIMAL(3, 2), default=1.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    course = relationship("Course", back_populates="course_outcomes")
    co_po_mappings = relationship("COPOMapping", back_populates="course_outcome")


class LabOutcome(Base):
    __tablename__ = "lab_outcomes"
    
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    lo_number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    bloom_level = Column(String(20))
    domain = Column(String(20))
    weightage = Column(DECIMAL(3, 2), default=1.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    course = relationship("Course", back_populates="lab_outcomes")
    lo_po_mappings = relationship("LOPOMapping", back_populates="lab_outcome")


class COPOMapping(Base):
    __tablename__ = "co_po_mappings"
    
    id = Column(Integer, primary_key=True, index=True)
    course_outcome_id = Column(Integer, ForeignKey("course_outcomes.id"), nullable=False)
    program_outcome_id = Column(Integer, ForeignKey("program_outcomes.id"), nullable=False)
    mapping_strength = Column(Integer, nullable=False)
    ai_confidence = Column(DECIMAL(4, 3))
    is_manual_override = Column(Boolean, default=False)
    mapped_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    course_outcome = relationship("CourseOutcome", back_populates="co_po_mappings")
    program_outcome = relationship("ProgramOutcome", back_populates="co_po_mappings")


class LOPOMapping(Base):
    __tablename__ = "lo_po_mappings"
    
    id = Column(Integer, primary_key=True, index=True)
    lab_outcome_id = Column(Integer, ForeignKey("lab_outcomes.id"), nullable=False)
    program_outcome_id = Column(Integer, ForeignKey("program_outcomes.id"), nullable=False)
    mapping_strength = Column(Integer, nullable=False)
    ai_confidence = Column(DECIMAL(4, 3))
    is_manual_override = Column(Boolean, default=False)
    mapped_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    lab_outcome = relationship("LabOutcome", back_populates="lo_po_mappings")
    program_outcome = relationship("ProgramOutcome", back_populates="lo_po_mappings")


class Student(Base):
    __tablename__ = "students"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String(20), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True)
    program_id = Column(Integer, ForeignKey("programs.id"))
    batch_year = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    program = relationship("Program", back_populates="students")
    enrollments = relationship("CourseEnrollment", back_populates="student")
    student_assessments = relationship("StudentAssessment", back_populates="student")
    end_semester_results = relationship("EndSemesterResult", back_populates="student")

class CourseEnrollment(Base):
    __tablename__ = "course_enrollments"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    enrollment_date = Column(DateTime, default=datetime.utcnow)
    status = Column(String(20), default="enrolled")
    
    # Relationships
    student = relationship("Student", back_populates="enrollments")
    course = relationship("Course", back_populates="enrollments")


class AssessmentType(Base):
    __tablename__ = "assessment_types"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False)
    category = Column(String(20), nullable=False)
    weightage = Column(DECIMAL(3, 2), default=1.0)
    
    # Relationships
    assessments = relationship("Assessment", back_populates="assessment_type")


class Assessment(Base):
    __tablename__ = "assessments"
    
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    assessment_type_id = Column(Integer, ForeignKey("assessment_types.id"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    max_marks = Column(DECIMAL(6, 2), nullable=False)
    date_conducted = Column(DateTime)
    co_mappings = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    course = relationship("Course", back_populates="assessments")
    assessment_type = relationship("AssessmentType", back_populates="assessments")
    student_assessments = relationship("StudentAssessment", back_populates="assessment")


class StudentAssessment(Base):
    __tablename__ = "student_assessments"
    
    id = Column(Integer, primary_key=True, index=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    marks_obtained = Column(DECIMAL(6, 2), nullable=False)
    submission_date = Column(DateTime)
    remarks = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    assessment = relationship("Assessment", back_populates="student_assessments")
    student = relationship("Student", back_populates="student_assessments")


class AttainmentCalculation(Base):
    __tablename__ = "attainment_calculations"
    
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    semester = Column(String(20), nullable=False)
    academic_year = Column(String(10), nullable=False)
    calculation_date = Column(DateTime, default=datetime.utcnow)
    threshold_percentage = Column(DECIMAL(4, 1), default=60.0)
    method = Column(String(50), nullable=False)
    co_attainments = Column(JSON)
    po_attainments = Column(JSON)
    overall_statistics = Column(JSON)
    calculated_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)


class EndSemesterExam(Base):
    __tablename__ = "end_semester_exams"
    
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    exam_name = Column(String(100), nullable=False)
    exam_date = Column(DateTime)
    total_marks = Column(DECIMAL(6, 2), nullable=False)
    passing_marks = Column(DECIMAL(6, 2), nullable=False)
    semester = Column(String(20), nullable=False)
    academic_year = Column(String(10), nullable=False)
    co_distribution = Column(JSON)  # CO-wise marks distribution
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    course = relationship("Course", back_populates="end_semester_exams")
    student_results = relationship("EndSemesterResult", back_populates="exam")


class EndSemesterResult(Base):
    __tablename__ = "end_semester_results"
    
    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("end_semester_exams.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    total_marks_obtained = Column(DECIMAL(6, 2), nullable=False)
    co_wise_marks = Column(JSON)  # CO-wise marks obtained
    grade = Column(String(5))
    percentage = Column(DECIMAL(5, 2))
    passed = Column(Boolean, default=True)
    remarks = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    exam = relationship("EndSemesterExam", back_populates="student_results")
    student = relationship("Student", back_populates="end_semester_results")


class EndSemesterAttainment(Base):
    __tablename__ = "end_semester_attainments"
    
    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("end_semester_exams.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    calculation_date = Column(DateTime, default=datetime.utcnow)
    threshold_percentage = Column(DECIMAL(4, 1), default=60.0)
    co_attainments = Column(JSON)  # CO-wise attainment
    po_attainments = Column(JSON)  # PO-wise attainment
    overall_statistics = Column(JSON)
    pass_percentage = Column(DECIMAL(5, 2))
    average_marks = Column(DECIMAL(6, 2))
    calculated_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)