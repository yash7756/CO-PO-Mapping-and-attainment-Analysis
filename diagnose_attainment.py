"""
Diagnostic Script for Zero Attainment Issue
Save as: diagnose_attainment.py
Run with: python diagnose_attainment.py
"""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import pandas as pd

# Update with your database URL
DATABASE_URL = "postgresql://co_po_user:password123@localhost:5432/co_po_analysis"
# OR from your config


engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)
db = Session()

def print_section(title):
    print("\n" + "="*80)
    print(f"  {title}")
    print("="*80)

# STEP 1: Check if course exists
print_section("STEP 1: Checking Course")
course_id = 8  # Update this to your course ID

course_query = text("""
    SELECT id, code, name, program_id, semester, year
    FROM courses 
    WHERE id = :course_id
""")
result = db.execute(course_query, {"course_id": course_id})
course = result.fetchone()

if course:
    print(f"✅ Course found: {course.code} - {course.name}")
    print(f"   Program ID: {course.program_id}")
    print(f"   Semester: {course.semester}, Year: {course.year}")
else:
    print(f"❌ Course {course_id} not found!")
    exit(1)

# STEP 2: Check course outcomes
print_section("STEP 2: Checking Course Outcomes")
co_query = text("""
    SELECT id, co_number, title, is_active
    FROM course_outcomes
    WHERE course_id = :course_id
    ORDER BY co_number
""")
cos = db.execute(co_query, {"course_id": course_id}).fetchall()

if cos:
    print(f"✅ Found {len(cos)} course outcomes:")
    for co in cos:
        print(f"   CO{co.co_number}: {co.title} (Active: {co.is_active})")
else:
    print("❌ No course outcomes found!")
    exit(1)

# STEP 3: Check assessments
print_section("STEP 3: Checking Assessments")
assessment_query = text("""
    SELECT id, name, max_marks, co_mappings
    FROM assessments
    WHERE course_id = :course_id
""")
assessments = db.execute(assessment_query, {"course_id": course_id}).fetchall()

if assessments:
    print(f"✅ Found {len(assessments)} assessments:")
    for a in assessments:
        print(f"   ID {a.id}: {a.name}")
        print(f"      Max marks: {a.max_marks}")
        print(f"      CO mappings: {a.co_mappings}")
else:
    print("❌ No assessments found!")
    print("\n🔍 This is the problem! No assessments were created from your CSV upload.")
    exit(1)

# STEP 4: Check student assessments
print_section("STEP 4: Checking Student Assessments")
sa_query = text("""
    SELECT sa.id, sa.assessment_id, sa.student_id, sa.marks_obtained,
           s.student_id as roll_no, s.name as student_name,
           a.name as assessment_name, a.max_marks
    FROM student_assessments sa
    JOIN students s ON sa.student_id = s.id
    JOIN assessments a ON sa.assessment_id = a.id
    WHERE a.course_id = :course_id
    LIMIT 10
""")
student_assessments = db.execute(sa_query, {"course_id": course_id}).fetchall()

if student_assessments:
    print(f"✅ Found student assessment records:")
    print(f"\n{'Student':<15} {'Assessment':<20} {'Score':<10} {'Percentage':<10}")
    print("-" * 60)
    for sa in student_assessments[:10]:
        percentage = (float(sa.marks_obtained) / float(sa.max_marks)) * 100
        print(f"{sa.roll_no:<15} {sa.assessment_name:<20} {sa.marks_obtained}/{sa.max_marks:<10} {percentage:.1f}%")
    
    # Count total
    total_query = text("""
        SELECT COUNT(*) as total
        FROM student_assessments sa
        JOIN assessments a ON sa.assessment_id = a.id
        WHERE a.course_id = :course_id
    """)
    total = db.execute(total_query, {"course_id": course_id}).scalar()
    print(f"\nTotal student assessment records: {total}")
else:
    print("❌ No student assessment records found!")
    print("\n🔍 This is the problem! Student data wasn't saved to the database.")
    exit(1)

# STEP 5: Check CO mappings in assessments
print_section("STEP 5: Analyzing CO Mappings")
for co in cos:
    co_key_variations = [
        f"CO-{co.co_number}",
        f"CO{co.co_number}",
        f"co-{co.co_number}",
        f"co{co.co_number}"
    ]
    
    found_mappings = []
    for a in assessments:
        if a.co_mappings:
            for key in co_key_variations:
                if key in a.co_mappings:
                    found_mappings.append(a.name)
                    break
    
    if found_mappings:
        print(f"✅ CO{co.co_number} mapped in: {', '.join(found_mappings)}")
    else:
        print(f"⚠️  CO{co.co_number} not found in any assessment mappings!")

# STEP 6: Check actual data structure
print_section("STEP 6: Raw Assessment Data Sample")
sample_query = text("""
    SELECT a.name, a.co_mappings, 
           COUNT(sa.id) as student_count,
           AVG(sa.marks_obtained) as avg_score,
           a.max_marks
    FROM assessments a
    LEFT JOIN student_assessments sa ON a.id = sa.assessment_id
    WHERE a.course_id = :course_id
    GROUP BY a.id, a.name, a.co_mappings, a.max_marks
""")
assessment_stats = db.execute(sample_query, {"course_id": course_id}).fetchall()

print(f"\n{'Assessment':<30} {'CO Mapping':<20} {'Students':<10} {'Avg Score':<15}")
print("-" * 80)
for stat in assessment_stats:
    co_map_str = str(stat.co_mappings) if stat.co_mappings else "None"
    avg_score = f"{stat.avg_score:.2f}/{stat.max_marks}" if stat.avg_score else "No data"
    print(f"{stat.name:<30} {co_map_str:<20} {stat.student_count:<10} {avg_score:<15}")

# STEP 7: Manual calculation test
print_section("STEP 7: Manual CO Attainment Calculation")
for co in cos:
    # Try to find assessments with this CO
    relevant_assessments = []
    for a in assessments:
        if a.co_mappings:
            # Check various formats
            if any(key in a.co_mappings for key in [
                f"CO-{co.co_number}", f"CO{co.co_number}",
                f"co-{co.co_number}", f"co{co.co_number}"
            ]):
                relevant_assessments.append(a.id)
    
    if relevant_assessments:
        calc_query = text("""
            SELECT 
                COUNT(*) as total_records,
                AVG(sa.marks_obtained / a.max_marks) as avg_normalized
            FROM student_assessments sa
            JOIN assessments a ON sa.assessment_id = a.id
            WHERE a.id IN :assessment_ids
        """)
        result = db.execute(calc_query, {"assessment_ids": tuple(relevant_assessments)}).fetchone()
        
        if result.total_records > 0:
            attainment = result.avg_normalized * 100
            print(f"✅ CO{co.co_number}: {attainment:.2f}% ({result.total_records} records)")
        else:
            print(f"❌ CO{co.co_number}: No data (0 records)")
    else:
        print(f"⚠️  CO{co.co_number}: No assessments found with this CO mapping")

# STEP 8: Check report generation query
print_section("STEP 8: Testing Report Query Logic")
report_query = text("""
    SELECT 
        s.id as student_id,
        s.student_id as roll_no,
        s.name,
        a.id as assessment_id,
        a.name as assessment_name,
        a.co_mappings,
        sa.marks_obtained,
        a.max_marks
    FROM students s
    CROSS JOIN assessments a
    LEFT JOIN student_assessments sa ON sa.student_id = s.id AND sa.assessment_id = a.id
    WHERE a.course_id = :course_id
    LIMIT 20
""")
report_data = db.execute(report_query, {"course_id": course_id}).fetchall()

print("\nSample report data (first 5 rows):")
print(f"{'Student':<10} {'Assessment':<20} {'Score':<10} {'CO Mapping':<20}")
print("-" * 70)
for row in report_data[:5]:
    score = f"{row.marks_obtained}/{row.max_marks}" if row.marks_obtained else "NULL"
    co_map = str(row.co_mappings) if row.co_mappings else "None"
    print(f"{row.roll_no:<10} {row.assessment_name:<20} {score:<10} {co_map:<20}")

# FINAL DIAGNOSIS
print_section("FINAL DIAGNOSIS")

issues_found = []

if not assessments:
    issues_found.append("❌ No assessments created - CSV upload failed")
if not student_assessments:
    issues_found.append("❌ No student assessment data - records not saved to DB")

# Check if any CO has mappings
has_mappings = False
for a in assessments:
    if a.co_mappings:
        has_mappings = True
        break

if not has_mappings:
    issues_found.append("⚠️  Assessments exist but have no CO mappings")

if issues_found:
    print("\n🔴 Issues Found:")
    for issue in issues_found:
        print(f"   {issue}")
    print("\n💡 Recommended Actions:")
    print("   1. Re-upload your CSV file")
    print("   2. Check the upload endpoint logs for errors")
    print("   3. Verify the CSV format matches expected columns")
else:
    print("✅ Data looks good! The issue might be in the report generation logic.")
    print("\n💡 Next Steps:")
    print("   1. Check the reports.py endpoint for bugs")
    print("   2. Verify the attainment calculation service")
    print("   3. Check if course enrollment records exist")

db.close()