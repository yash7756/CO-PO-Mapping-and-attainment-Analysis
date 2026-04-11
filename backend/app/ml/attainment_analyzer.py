"""
Attainment Analysis Engine
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Any
from decimal import Decimal


class AttainmentAnalyzer:
    """System for calculating CO-PO attainment"""
    
    def __init__(self, attainment_threshold: float = 0.6):
        """Initialize analyzer"""
        self.attainment_threshold = attainment_threshold
        self.current_semester_data = None
        print(f"✅ Attainment Analyzer initialized (threshold: {attainment_threshold*100}%)")
    
    def load_student_data(self, data_source: str, data: pd.DataFrame):
        """Load student performance data"""
        required_columns = ['student_id', 'co_mapped', 'score', 'max_score']
        
        if not all(col in data.columns for col in required_columns):
            raise ValueError(f"Data must contain columns: {required_columns}")
        
        # Normalize scores
        data['normalized_score'] = data['score'] / data['max_score']
        self.current_semester_data = data
        print(f"✅ Loaded {len(data)} records")
    
    def calculate_direct_attainment(self, co_po_mapping: np.ndarray) -> Dict[str, Any]:
        """Calculate direct attainment from student performance"""
        if self.current_semester_data is None:
            raise ValueError("No student data loaded")
        
        data = self.current_semester_data
        
        print(f"\n{'='*60}")
        print(f"📊 ATTAINMENT CALCULATION DEBUG")
        print(f"{'='*60}")
        print(f"Total records in data: {len(data)}")
        print(f"Columns: {data.columns.tolist()}")
        print(f"\n📋 First 5 rows of raw data:")
        print(data.head().to_string())
        print(f"\n📋 Score statistics:")
        print(f"  Raw scores - min: {data['score'].min()}, max: {data['score'].max()}, mean: {data['score'].mean():.2f}")
        print(f"  Max scores - min: {data['max_score'].min()}, max: {data['max_score'].max()}, mean: {data['max_score'].mean():.2f}")
        print(f"  Normalized - min: {data['normalized_score'].min():.4f}, max: {data['normalized_score'].max():.4f}, mean: {data['normalized_score'].mean():.4f}")
        print(f"{'='*60}\n")
        
        # Calculate CO attainment
        co_attainment = {}
        co_details = {}
        
        for co_idx in sorted(data['co_mapped'].unique()):
            co_data = data[data['co_mapped'] == co_idx]
            co_key = f'CO-{int(co_idx)}'
            
            print(f"\n📊 Processing {co_key}:")
            print(f"  - Total records: {len(co_data)}")
            print(f"  - Unique students: {co_data['student_id'].nunique()}")
            print(f"  - Score range: {co_data['score'].min():.2f} to {co_data['score'].max():.2f}")
            print(f"  - Max score range: {co_data['max_score'].min():.2f} to {co_data['max_score'].max():.2f}")
            # Method 1: Average Score Method (more accurate for your use case)
            # Calculate average normalized score across all assessments for this CO
            avg_normalized_score = float(co_data['normalized_score'].mean())
            print(f"  - Normalized score range: {co_data['normalized_score'].min():.4f} to {co_data['normalized_score'].max():.4f}")
            print(f"  - Average normalized score: {avg_normalized_score:.4f} ({avg_normalized_score*100:.2f}%)")
            # Method 2: Threshold Method (percentage of students above threshold)
            students_above = len(co_data[co_data['normalized_score'] >= self.attainment_threshold])
            total_records = len(co_data)
            threshold_attainment = students_above / total_records if total_records > 0 else 0
            
            # Use average score method as primary (converts to 0-1 scale directly)
            attainment_percentage = avg_normalized_score
            
            print(f"  - Average score: {avg_normalized_score:.2%}")
            print(f"  - Threshold attainment: {threshold_attainment:.2%}")
            print(f"  - Using average score method: {attainment_percentage:.2%}")
            
            co_attainment[co_key] = attainment_percentage
            
            co_details[co_key] = {
                'total_students': int(co_data['student_id'].nunique()),
                'total_records': int(total_records),
                'students_above_threshold': int(students_above),
                'mean_score': float(co_data['normalized_score'].mean()),
                'std_score': float(co_data['normalized_score'].std()) if len(co_data) > 1 else 0.0,
                'min_score': float(co_data['normalized_score'].min()),
                'max_score': float(co_data['normalized_score'].max()),
                'attainment_percentage': attainment_percentage,
                'threshold_attainment': threshold_attainment
            }
        
        print(f"\n✅ CO Attainment Summary:")
        for co_key, att in co_attainment.items():
            print(f"  {co_key}: {att:.2%}")
        
        # Calculate PO attainment using CO-PO mapping
        print(f"\n📊 Calculating PO attainment...")
        print(f"  CO-PO Matrix shape: {co_po_mapping.shape}")
        po_attainment = self.calculate_po_attainment(co_attainment, co_po_mapping)
        
        print(f"\n✅ PO Attainment Summary:")
        for po_key, att in po_attainment.items():
            print(f"  {po_key}: {att:.2%}")
        
        # Overall statistics
        all_students = data['student_id'].nunique()
        
        overall_stats = {
            'total_students': int(all_students),
            'total_records': int(len(data)),
            'total_cos': len(co_details),
            'total_pos': len(po_attainment),
            'average_co_attainment': float(np.mean(list(co_attainment.values()))) if co_attainment else 0.0,
            'average_po_attainment': float(np.mean(list(po_attainment.values()))) if po_attainment else 0.0,
            'cos_above_threshold': sum(1 for v in co_attainment.values() if v >= self.attainment_threshold),
            'pos_above_threshold': sum(1 for v in po_attainment.values() if v >= self.attainment_threshold)
        }
        
        print(f"\n📊 Overall Statistics:")
        print(f"  Total Students: {overall_stats['total_students']}")
        print(f"  Average CO Attainment: {overall_stats['average_co_attainment']:.2%}")
        print(f"  Average PO Attainment: {overall_stats['average_po_attainment']:.2%}")
        
        return {
            'co_attainment': co_attainment,
            'po_attainment': po_attainment,
            'co_details': co_details,
            'overall_stats': overall_stats
        }
    
    def calculate_po_attainment(self, co_attainment: Dict, co_po_mapping: np.ndarray) -> Dict:
        """Calculate PO attainment from CO attainment"""
        po_attainment = {}
        
        if co_po_mapping.size == 0:
            print("⚠️ Warning: CO-PO mapping matrix is empty")
            return po_attainment
        
        num_pos = co_po_mapping.shape[1] if len(co_po_mapping.shape) > 1 else 0
        num_cos = co_po_mapping.shape[0]
        
        print(f"  CO-PO Matrix: {num_cos} COs × {num_pos} POs")
        
        for po_idx in range(num_pos):
            po_key = f'PO-{po_idx + 1}'
            weighted_attainment = 0
            total_weight = 0
            
            print(f"\\n  Calculating {po_key}:")
            
            for co_idx in range(num_cos):
                co_key = f'CO-{co_idx + 1}'
                mapping_strength = co_po_mapping[co_idx][po_idx]
                
                if mapping_strength > 0 and co_key in co_attainment:
                    weighted_attainment += co_attainment[co_key] * mapping_strength
                    total_weight += mapping_strength
                    print(f"    {co_key} (weight={mapping_strength}): {co_attainment[co_key]:.2%}")
                elif mapping_strength > 0:
                    print(f"    {co_key} (weight={mapping_strength}): NOT FOUND in CO attainment")
            
            if total_weight > 0:
                po_attainment[po_key] = weighted_attainment / total_weight
                print(f"  ✅ {po_key} = {po_attainment[po_key]:.2%} (total_weight={total_weight})")
            else:
                po_attainment[po_key] = 0
                print(f"  ⚠️ {po_key} = 0% (no mapped COs)")
        
        return po_attainment
    
    def identify_at_risk_outcomes(
        self,
        co_attainments: Dict[str, float],
        po_attainments: Dict[str, float],
        risk_threshold: float = 0.7
    ) -> Dict[str, Any]:
        """Identify at-risk outcomes"""
        at_risk_cos = []
        at_risk_pos = []
        
        # Check COs
        for co, attainment in co_attainments.items():
            if attainment < risk_threshold:
                gap = risk_threshold - attainment
                risk_level = "High" if gap >= 0.3 else "Medium" if gap >= 0.15 else "Low"
                
                at_risk_cos.append({
                    'outcome': co,
                    'current_attainment': attainment,
                    'target_threshold': risk_threshold,
                    'gap': gap,
                    'risk_level': risk_level
                })
        
        # Check POs
        for po, attainment in po_attainments.items():
            if attainment < risk_threshold:
                gap = risk_threshold - attainment
                risk_level = "High" if gap >= 0.3 else "Medium" if gap >= 0.15 else "Low"
                
                at_risk_pos.append({
                    'outcome': po,
                    'current_attainment': attainment,
                    'target_threshold': risk_threshold,
                    'gap': gap,
                    'risk_level': risk_level
                })
        
        # Generate recommendations
        recommendations = self._generate_recommendations(at_risk_cos, at_risk_pos)
        
        return {
            'at_risk_cos': sorted(at_risk_cos, key=lambda x: x['gap'], reverse=True),
            'at_risk_pos': sorted(at_risk_pos, key=lambda x: x['gap'], reverse=True),
            'total_at_risk': len(at_risk_cos) + len(at_risk_pos),
            'recommendations': recommendations
        }
    
    def _generate_recommendations(self, at_risk_cos: List, at_risk_pos: List) -> List[str]:
        """Generate improvement recommendations"""
        recommendations = []
        
        if at_risk_cos:
            recommendations.extend([
                "Review and revise teaching methodologies for at-risk COs",
                "Implement additional practice sessions and tutorials",
                "Increase formative assessment frequency"
            ])
        
        if at_risk_pos:
            recommendations.extend([
                "Strengthen CO-PO mappings for better alignment",
                "Review curriculum to ensure adequate PO coverage"
            ])
        
        if not at_risk_cos and not at_risk_pos:
            recommendations.append("All outcomes on track. Continue current practices.")
        
        return recommendations