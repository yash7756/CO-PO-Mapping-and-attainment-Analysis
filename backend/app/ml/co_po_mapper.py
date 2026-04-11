"""
CO-PO Mapping AI Engine
"""

import numpy as np
import re
from typing import List, Dict, Any
from sentence_transformers import SentenceTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import MinMaxScaler
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from nltk.stem import WordNetLemmatizer


class COPOMapper:
    """AI-powered CO-PO Mapping System"""
    
    def __init__(self, model_name='all-MiniLM-L6-v2'):
        """Initialize the mapper"""
        print(f"Loading AI model: {model_name}...")
        self.sentence_model = SentenceTransformer(model_name)
        self.tfidf_vectorizer = TfidfVectorizer(max_features=5000, stop_words='english')
        self.lemmatizer = WordNetLemmatizer()
        self.stop_words = set(stopwords.words('english'))
        print("✅ AI model loaded successfully!")
    
    def preprocess_text(self, text: str) -> str:
        """Preprocess text for NLP"""
        text = text.lower()
        text = re.sub(r'[^a-zA-Z\s]', '', text)
        tokens = word_tokenize(text)
        
        processed_tokens = []
        for token in tokens:
            if token not in self.stop_words and len(token) > 2:
                processed_tokens.append(self.lemmatizer.lemmatize(token))
        
        return ' '.join(processed_tokens)
    
    def calculate_semantic_similarity(self, cos: List[str], pos: List[str]) -> np.ndarray:
        """Calculate semantic similarity using BERT"""
        print("Calculating semantic similarity...")
        co_embeddings = self.sentence_model.encode(cos)
        po_embeddings = self.sentence_model.encode(pos)
        similarity_matrix = cosine_similarity(co_embeddings, po_embeddings)
        return similarity_matrix
    
    def calculate_tfidf_similarity(self, cos: List[str], pos: List[str]) -> np.ndarray:
        """Calculate TF-IDF similarity"""
        print("Calculating TF-IDF similarity...")
        processed_cos = [self.preprocess_text(co) for co in cos]
        processed_pos = [self.preprocess_text(po) for po in pos]
        
        all_texts = processed_cos + processed_pos
        tfidf_matrix = self.tfidf_vectorizer.fit_transform(all_texts)
        
        co_matrix = tfidf_matrix[:len(cos)]
        po_matrix = tfidf_matrix[len(cos):]
        
        similarity_matrix = cosine_similarity(co_matrix, po_matrix)
        return similarity_matrix
    
    def convert_to_mapping_scale(self, similarity_matrix: np.ndarray) -> np.ndarray:
        """Convert similarity scores to 0-3 mapping scale"""
        scaler = MinMaxScaler()
        normalized = scaler.fit_transform(similarity_matrix)
        
        mapping_matrix = np.zeros_like(normalized, dtype=int)
        mapping_matrix[normalized >= 0.75] = 3
        mapping_matrix[(normalized >= 0.5) & (normalized < 0.75)] = 2
        mapping_matrix[(normalized >= 0.25) & (normalized < 0.5)] = 1
        mapping_matrix[normalized < 0.25] = 0
        
        return mapping_matrix
    
    def map_co_to_po(self, cos: List[str], pos: List[str], method: str = 'hybrid') -> Dict[str, Any]:
        """Generate CO-PO mapping"""
        print(f"Generating {method} mapping for {len(cos)} COs and {len(pos)} POs...")
        
        if method == 'semantic':
            similarity_matrix = self.calculate_semantic_similarity(cos, pos)
        elif method == 'tfidf':
            similarity_matrix = self.calculate_tfidf_similarity(cos, pos)
        else:  # hybrid
            semantic_sim = self.calculate_semantic_similarity(cos, pos)
            tfidf_sim = self.calculate_tfidf_similarity(cos, pos)
            similarity_matrix = 0.6 * semantic_sim + 0.4 * tfidf_sim
        
        mapping_matrix = self.convert_to_mapping_scale(similarity_matrix)
        
        # Calculate statistics
        total_mappings = int(np.count_nonzero(mapping_matrix))
        strength_counts = {
            'strong': int(np.sum(mapping_matrix == 3)),
            'medium': int(np.sum(mapping_matrix == 2)),
            'weak': int(np.sum(mapping_matrix == 1)),
            'none': int(np.sum(mapping_matrix == 0))
        }
        
        coverage_rate = (total_mappings / mapping_matrix.size) * 100
        
        results = {
            'mapping_matrix': mapping_matrix.tolist(),
            'similarity_matrix': similarity_matrix.tolist(),
            'co_count': len(cos),
            'po_count': len(pos),
            'statistics': {
                'total_mappings': total_mappings,
                'coverage_rate': coverage_rate,
                'strength_distribution': strength_counts
            }
        }
        
        print("✅ Mapping generation complete!")
        return results