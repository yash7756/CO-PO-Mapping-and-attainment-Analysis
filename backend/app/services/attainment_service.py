"""
Attainment Analysis Service
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Any
import logging

from app.ml.attainment_analyzer import AttainmentAnalyzer
from app.core.config import settings

logger = logging.getLogger(__name__)


class AttainmentService:
    """Service for attainment calculation"""
    
    def __init__(self, threshold: float = None):
        """Initialize service"""
        self.threshold = threshold or settings.DEFAULT_ATTAINMENT_THRESHOLD
        self.analyzer = AttainmentAnalyzer(attainment_threshold=self.threshold)
        logger.info(f"Attainment service initialized with threshold: {self.threshold}")
    
    def calculate_attainment(
    self,
    student_data: pd.DataFrame,
    co_po_mapping: np.ndarray,
    method: str = "direct"
    ) -> Dict[str, Any]:
        """Calculate course and program outcome attainment"""
        try:
            logger.info(f"Calculating attainment using {method} method")
            logger.info(f"📊 Student data shape: {student_data.shape}")
            logger.info(f"📋 Student data columns: {student_data.columns.tolist()}")
            logger.info(f"📋 First few rows:\n{student_data.head()}")
            
            # Calculate CO attainment
            co_attainment = {}
            unique_cos = sorted(student_data['co_mapped'].unique())
            
            logger.info(f"📊 Found {len(unique_cos)} unique COs: {unique_cos}")
            
            for co in unique_cos:
                co_key = f'CO-{co}'
                co_data = student_data[student_data['co_mapped'] == co]
                
                logger.info(f"📊 Processing {co_key}: {len(co_data)} records")
                
                if method == 'direct':
                    # Calculate percentage for each student's assessment
                    if 'score' in co_data.columns and 'max_score' in co_data.columns:
                        # Calculate attainment as percentage of students above threshold
                        percentages = (co_data['score'] / co_data['max_score']) * 100
                        
                        # Method 1: Average percentage (most common)
                        avg_percentage = percentages.mean()
                        
                        # Convert to attainment (0-1 scale)
                        co_attainment[co_key] = float(avg_percentage / 100)
                        
                        logger.info(f"✅ {co_key} attainment: {co_attainment[co_key]:.2%} (avg: {avg_percentage:.2f}%)")
                    else:
                        logger.warning(f"⚠️ Missing score columns for {co_key}")
                        co_attainment[co_key] = 0.0
            
            logger.info(f"📊 CO Attainment calculated: {co_attainment}")
            
            # Calculate PO attainment from CO attainment using CO-PO mapping
            po_attainment = {}
            
            num_pos = co_po_mapping.shape[1] if co_po_mapping.ndim > 1 else 1
            logger.info(f"📊 Calculating PO attainment for {num_pos} POs")
            logger.info(f"📊 CO-PO Matrix shape: {co_po_mapping.shape}")
            
            for po_idx in range(num_pos):
                po_key = f'PO-{po_idx + 1}'
                weighted_sum = 0.0
                total_weight = 0.0
                
                for co_idx, co in enumerate(unique_cos):
                    co_key = f'CO-{co}'
                    
                    if co_idx < co_po_mapping.shape[0] and co_key in co_attainment:
                        # Get mapping strength
                        if co_po_mapping.ndim > 1:
                            weight = co_po_mapping[co_idx][po_idx]
                        else:
                            weight = co_po_mapping[co_idx] if co_idx < len(co_po_mapping) else 0
                        
                        if weight > 0:
                            weighted_sum += co_attainment[co_key] * weight
                            total_weight += weight
                            logger.info(f"  {co_key} -> {po_key}: attainment={co_attainment[co_key]:.2%}, weight={weight}")
                
                if total_weight > 0:
                    po_attainment[po_key] = weighted_sum / total_weight
                    logger.info(f"✅ {po_key} attainment: {po_attainment[po_key]:.2%}")
                else:
                    po_attainment[po_key] = 0.0
                    logger.warning(f"⚠️ {po_key} has no mapped COs (total_weight=0)")
            
            logger.info(f"📊 PO Attainment calculated: {po_attainment}")
            
            # Calculate overall statistics
            overall_stats = {
                'total_students': int(student_data['student_id'].nunique()),
                'total_assessments': len(student_data),
                'average_co_attainment': float(np.mean(list(co_attainment.values()))) if co_attainment else 0.0,
                'average_po_attainment': float(np.mean(list(po_attainment.values()))) if po_attainment else 0.0,
                'cos_above_threshold': sum(1 for v in co_attainment.values() if v >= self.threshold),
                'pos_above_threshold': sum(1 for v in po_attainment.values() if v >= self.threshold)
            }
            
            results = {
                'co_attainment': co_attainment,
                'po_attainment': po_attainment,
                'overall_stats': overall_stats
            }
            
            logger.info(f"✅ Attainment calculation complete: {overall_stats}")
            
            return results
            
        except Exception as e:
            logger.error(f"❌ Error calculating attainment: {str(e)}", exc_info=True)
            raise
    
    def identify_at_risk_outcomes(
        self,
        co_attainments: Dict[str, float],
        po_attainments: Dict[str, float],
        risk_threshold: float = 0.7
    ) -> Dict[str, Any]:
        """Identify at-risk outcomes"""
        return self.analyzer.identify_at_risk_outcomes(
            co_attainments,
            po_attainments,
            risk_threshold
        )