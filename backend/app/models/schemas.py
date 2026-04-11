"""
Pydantic Schemas for Request/Response Validation
"""

from pydantic import BaseModel, EmailStr
from typing import List, Optional, Dict, Any
from datetime import datetime
from decimal import Decimal


# Authentication Schemas
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginRequest(BaseModel):
    username: str
    password: str


class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: Optional[str] = None
    role: str = "faculty"


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: Optional[str]
    role: str
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Course Schemas
class CourseCreate(BaseModel):
    code: str
    name: str
    credits: int
    program_id: Optional[int] = None
    semester: int
    year: int
    instructor_id: Optional[int] = None


class CourseUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    credits: Optional[int] = None
    program_id: Optional[int] = None
    semester: Optional[int] = None
    year: Optional[int] = None
    instructor_id: Optional[int] = None


class CourseResponse(BaseModel):
    id: int
    code: str
    name: str
    credits: int
    program_id: Optional[int]
    semester: int
    year: int
    instructor_id: Optional[int]
    created_at: datetime
    
    class Config:
        from_attributes = True


# Course Outcome Schemas
class CourseOutcomeCreate(BaseModel):
    course_id: int
    co_number: int
    title: str
    description: str
    bloom_level: Optional[str] = None
    domain: Optional[str] = None


class CourseOutcomeResponse(BaseModel):
    id: int
    course_id: int
    co_number: int
    title: str
    description: str
    bloom_level: Optional[str]
    domain: Optional[str]
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Lab Outcome Schemas
class LabOutcomeCreate(BaseModel):
    course_id: int
    lo_number: int
    title: str
    description: str
    bloom_level: Optional[str] = None
    domain: Optional[str] = None


class LabOutcomeResponse(BaseModel):
    id: int
    course_id: int
    lo_number: int
    title: str
    description: str
    bloom_level: Optional[str]
    domain: Optional[str]
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Program Outcome Schemas
class ProgramOutcomeCreate(BaseModel):
    program_id: int
    po_number: int
    title: str
    description: str
    bloom_level: Optional[str] = None
    domain: Optional[str] = None


class ProgramOutcomeResponse(BaseModel):
    id: int
    program_id: int
    po_number: int
    title: str
    description: str
    bloom_level: Optional[str]
    domain: Optional[str]
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Mapping Schemas
class MappingMatrixRequest(BaseModel):
    course_outcomes: List[str]
    program_outcomes: List[str]
    method: str = "hybrid"


class LabMappingMatrixRequest(BaseModel):
    lab_outcomes: List[str]
    program_outcomes: List[str]
    method: str = "hybrid"


class MappingMatrixResponse(BaseModel):
    mapping_matrix: List[List[int]]
    similarity_matrix: List[List[float]]
    co_count: int
    po_count: int
    statistics: Dict[str, Any]


class MappingStrengthUpdate(BaseModel):
    program_outcome_id: int
    strength: int
    ai_confidence: Optional[float] = None


class CourseOutcomeMappingUpdate(BaseModel):
    course_outcome_id: int
    mappings: List[MappingStrengthUpdate]


class LabOutcomeMappingUpdate(BaseModel):
    lab_outcome_id: int
    mappings: List[MappingStrengthUpdate]


class SaveCOPOMappingsRequest(BaseModel):
    mappings: List[CourseOutcomeMappingUpdate]


class SaveLOPOMappingsRequest(BaseModel):
    mappings: List[LabOutcomeMappingUpdate]


class SaveMappingResponse(BaseModel):
    updated: int
    removed: int
    message: str


# Attainment Schemas
class AttainmentCalculationRequest(BaseModel):
    course_id: int
    semester: str
    academic_year: str
    threshold_percentage: float = 60.0
    method: str = "direct"


class FileUploadResponse(BaseModel):
    filename: str
    file_size: int
    upload_time: datetime
    status: str
    records_processed: Optional[int] = None
    errors: Optional[List[str]] = None

# End Semester Exam Schemas
class EndSemesterExamCreate(BaseModel):
    course_id: int
    exam_name: str
    exam_date: Optional[datetime] = None
    total_marks: Decimal
    passing_marks: Decimal
    semester: str
    academic_year: str
    co_distribution: Optional[Dict[str, float]] = None


class EndSemesterExamResponse(BaseModel):
    id: int
    course_id: int
    exam_name: str
    exam_date: Optional[datetime]
    total_marks: Decimal
    passing_marks: Decimal
    semester: str
    academic_year: str
    co_distribution: Optional[Dict[str, float]]
    created_at: datetime
    
    class Config:
        from_attributes = True


# End Semester Result Schemas
class EndSemesterResultCreate(BaseModel):
    exam_id: int
    student_id: int
    total_marks_obtained: Decimal
    co_wise_marks: Optional[Dict[str, float]] = None
    grade: Optional[str] = None
    remarks: Optional[str] = None


class EndSemesterResultResponse(BaseModel):
    id: int
    exam_id: int
    student_id: int
    total_marks_obtained: Decimal
    co_wise_marks: Optional[Dict[str, float]]
    grade: Optional[str]
    percentage: Optional[Decimal]
    passed: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# End Semester Attainment Schemas
class EndSemesterAttainmentRequest(BaseModel):
    exam_id: int
    threshold_percentage: float = 60.0


class EndSemesterAttainmentResponse(BaseModel):
    id: int
    exam_id: int
    course_id: int
    calculation_date: datetime
    threshold_percentage: Decimal
    co_attainments: Dict[str, float]
    po_attainments: Dict[str, float]
    overall_statistics: Dict[str, Any]
    pass_percentage: Optional[Decimal]
    average_marks: Optional[Decimal]
    
    class Config:
        from_attributes = True


class EndSemesterComparisonResponse(BaseModel):
    course_id: int
    semester: str
    overall_attainment: Dict[str, float]
    end_semester_attainment: Dict[str, float]
    improvement: Dict[str, float]
    recommendations: List[str]