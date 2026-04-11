"""
CO-PO Mapping Service
"""

import numpy as np
from typing import List, Dict, Any
import logging

from app.ml.co_po_mapper import COPOMapper
from app.core.config import settings

logger = logging.getLogger(__name__)


class MappingService:
    """Service for CO-PO mapping operations"""
    
    def __init__(self):
        """Initialize mapping service"""
        self.mapper = COPOMapper(model_name=settings.SENTENCE_TRANSFORMER_MODEL)
        logger.info("Mapping service initialized")
    
    def generate_mapping(
        self,
        cos: List[str],
        pos: List[str],
        method: str = "hybrid"
    ) -> Dict[str, Any]:
        """Generate CO-PO mapping using AI"""
        try:
            logger.info(f"Generating mapping for {len(cos)} COs and {len(pos)} POs")
            results = self.mapper.map_co_to_po(cos, pos, method)
            logger.info("Mapping generation completed successfully")
            return results
        except Exception as e:
            logger.error(f"Error generating mapping: {str(e)}")
            raise