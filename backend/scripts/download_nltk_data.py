"""
Download required NLTK data
"""

import nltk

print("Downloading NLTK data...")

# Download required packages
packages = ['punkt', 'stopwords', 'wordnet', 'averaged_perceptron_tagger']

for package in packages:
    print(f"Downloading {package}...")
    nltk.download(package)
    
print("✅ All NLTK data downloaded successfully!")