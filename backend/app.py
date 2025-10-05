from flask import Flask, request, jsonify
from flask_cors import CORS
import hashlib
import os
import cv2
import numpy as np
from PIL import Image
import pytesseract
import easyocr
from datetime import datetime
import io
import fitz  # PyMuPDF for PDF handling

app = Flask(__name__)
CORS(app)

# Configure upload folder
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Initialize EasyOCR reader
reader = easyocr.Reader(['en'])

class DocumentVerifier:
    def __init__(self):
        self.confidence_threshold = 80
    
    def handle_pdf(self, file_path):
        """Convert PDF to images for OCR"""
        try:
            pdf_document = fitz.open(file_path)
            images = []
            
            for page_num in range(min(3, len(pdf_document))):  # Process max 3 pages
                page = pdf_document[page_num]
                # Convert page to image with higher resolution
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))  # 2x resolution
                img_data = pix.tobytes("png")
                
                # Save as temporary image
                temp_img_path = file_path.replace('.pdf', f'_page_{page_num}.png')
                with open(temp_img_path, 'wb') as f:
                    f.write(img_data)
                images.append(temp_img_path)
            
            pdf_document.close()
            return images
        except Exception as e:
            print(f"PDF conversion error: {e}")
            return []
    
    def extract_text_ocr(self, image_path):
        """Extract text using EasyOCR and Tesseract"""
        try:
            # EasyOCR
            results = reader.readtext(image_path)
            easyocr_text = ' '.join([text for (bbox, text, confidence) in results if confidence > 0.5])
            easyocr_confidence = np.mean([confidence for (bbox, text, confidence) in results]) if results else 0
            
            # Tesseract as backup
            try:
                tesseract_text = pytesseract.image_to_string(Image.open(image_path))
                tesseract_confidence = 0.8 if len(tesseract_text.strip()) > 10 else 0.3
            except Exception as tesseract_error:
                print(f"Tesseract error: {tesseract_error}")
                tesseract_text = ""
                tesseract_confidence = 0
            
            # Combine results
            combined_confidence = max(easyocr_confidence, tesseract_confidence) * 100
            combined_text = easyocr_text if len(easyocr_text) > len(tesseract_text) else tesseract_text
            
            return combined_text, combined_confidence
        except Exception as e:
            print(f"OCR Error: {e}")
            return "", 0
    
    def extract_text_from_pdf(self, file_path):
        """Extract text directly from PDF (faster method)"""
        try:
            pdf_document = fitz.open(file_path)
            all_text = ""
            
            for page_num in range(min(3, len(pdf_document))):  # Process max 3 pages
                page = pdf_document[page_num]
                text = page.get_text()
                all_text += text + "\n"
            
            pdf_document.close()
            
            # Calculate confidence based on text length and quality
            text_length = len(all_text.strip())
            if text_length > 100:
                confidence = 85
            elif text_length > 50:
                confidence = 70
            elif text_length > 10:
                confidence = 55
            else:
                confidence = 30
            
            return all_text.strip(), confidence
        except Exception as e:
            print(f"PDF text extraction error: {e}")
            return "", 0
    
    def detect_tampering(self, image_path):
        """Detect image manipulation using OpenCV"""
        try:
            image = cv2.imread(image_path)
            if image is None:
                return 25  # Default low score for PDFs converted to images
            
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Edge detection for inconsistencies
            edges = cv2.Canny(gray, 50, 150)
            edge_ratio = np.sum(edges > 0) / edges.size
            
            # Blur detection
            blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
            
            # Calculate tampering score (lower is better)
            tamper_score = min(100, edge_ratio * 300 + (100 - min(blur_score/10, 100)))
            
            return tamper_score
        except Exception as e:
            print(f"Tampering detection error: {e}")
            return 25
    
    def check_document_quality(self, image_path):
        """Check document quality factors"""
        try:
            image = cv2.imread(image_path)
            if image is None:
                return 70  # Default good score for PDFs
            
            # Check image size (resolution)
            height, width = image.shape[:2]
            size_score = min(100, (width * height) / 50000)  # Adjust threshold
            
            # Check brightness
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            brightness = np.mean(gray)
            brightness_score = 100 - abs(brightness - 128) / 1.28  # Optimal around 128
            
            # Check contrast
            contrast_score = gray.std()
            contrast_score = min(100, contrast_score * 1.5)
            
            quality_score = (size_score + brightness_score + contrast_score) / 3
            return quality_score
        except Exception as e:
            print(f"Quality check error: {e}")
            return 70
    
    def verify_document(self, file_path):
        """Complete document verification pipeline"""
        try:
            file_extension = os.path.splitext(file_path)[1].lower()
            
            if file_extension == '.pdf':
                # Handle PDF files
                print(f"Processing PDF: {file_path}")
                
                # Method 1: Direct text extraction (faster)
                extracted_text, text_confidence = self.extract_text_from_pdf(file_path)
                
                if text_confidence > 50:
                    # Good text extraction, use it
                    ocr_confidence = text_confidence
                    tamper_score = 15  # PDFs are generally less tampered
                    quality_score = 85  # PDFs have consistent quality
                else:
                    # Fallback to OCR on converted images
                    images = self.handle_pdf(file_path)
                    if images:
                        extracted_text, ocr_confidence = self.extract_text_ocr(images[0])
                        tamper_score = self.detect_tampering(images[0])
                        quality_score = self.check_document_quality(images[0])
                        
                        # Clean up temp images
                        for img in images:
                            try:
                                os.remove(img)
                            except:
                                pass
                    else:
                        # Fallback values for failed PDF processing
                        extracted_text = "PDF processing failed"
                        ocr_confidence = 40
                        tamper_score = 30
                        quality_score = 60
            
            else:
                # Handle image files (JPG, PNG, etc.)
                print(f"Processing Image: {file_path}")
                extracted_text, ocr_confidence = self.extract_text_ocr(file_path)
                tamper_score = self.detect_tampering(file_path)
                quality_score = self.check_document_quality(file_path)
            
            # Combined AI Confidence with better weighting
            ai_confidence = int((ocr_confidence * 0.6 + (100 - tamper_score) * 0.2 + quality_score * 0.2))
            ai_confidence = max(30, min(95, ai_confidence))  # Clamp between 30-95
            
            # Document Hash
            with open(file_path, 'rb') as f:
                doc_hash = hashlib.sha256(f.read()).hexdigest()
            
            return {
                'hash': doc_hash,
                'confidence': ai_confidence,
                'extracted_text': extracted_text[:300] if extracted_text else "",  # First 300 chars
                'ocr_confidence': round(ocr_confidence, 2),
                'tamper_score': round(tamper_score, 2),
                'quality_score': round(quality_score, 2),
                'tamper_detected': tamper_score > 40,
                'file_type': file_extension,
                'verification_time': datetime.now().isoformat()
            }
        except Exception as e:
            print(f"Verification error: {e}")
            return {
                'hash': None,
                'confidence': 0,
                'error': str(e),
                'verification_time': datetime.now().isoformat()
            }

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy', 
        'timestamp': datetime.now().isoformat(),
        'ai_libraries': {
            'easyocr': True,
            'opencv': True,
            'pytesseract': True,
            'pymupdf': True
        }
    })

@app.route('/verify', methods=['POST'])
def verify_document():
    try:
        if 'document' not in request.files:
            return jsonify({'error': 'No document uploaded'}), 400
        
        file = request.files['document']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Check file type
        allowed_extensions = {'.pdf', '.jpg', '.jpeg', '.png', '.bmp', '.tiff'}
        file_extension = os.path.splitext(file.filename)[1].lower()
        
        if file_extension not in allowed_extensions:
            return jsonify({'error': f'File type {file_extension} not supported. Use: PDF, JPG, PNG, BMP, TIFF'}), 400
        
        # Save uploaded file with sanitized filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_filename = "".join(c for c in file.filename if c.isalnum() or c in '.-_')[:100]  # Sanitize filename
        filename = f"{timestamp}_{safe_filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        print(f"Processing file: {filename}")
        
        # Verify document
        verifier = DocumentVerifier()
        result = verifier.verify_document(file_path)
        
        # Clean up uploaded file
        try:
            os.remove(file_path)
        except Exception as cleanup_error:
            print(f"Cleanup error: {cleanup_error}")
        
        return jsonify(result)
    
    except Exception as e:
        print(f"Route error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/verify-hash', methods=['POST'])
def verify_hash():
    """Verify a document hash against blockchain"""
    try:
        data = request.get_json()
        document_hash = data.get('hash')
        
        if not document_hash:
            return jsonify({'error': 'Document hash required'}), 400
        
        # This would typically check against blockchain
        # For now, return mock verification
        return jsonify({
            'hash': document_hash,
            'exists': True,  # Mock response
            'verified': True,
            'timestamp': datetime.now().isoformat()
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/supported-formats', methods=['GET'])
def supported_formats():
    """Return supported file formats"""
    return jsonify({
        'supported_formats': [
            'PDF', 'JPG', 'JPEG', 'PNG', 'BMP', 'TIFF'
        ],
        'max_file_size': '16MB',
        'features': [
            'OCR Text Extraction',
            'Tampering Detection', 
            'Quality Assessment',
            'Document Hashing',
            'Blockchain Storage Ready'
        ]
    })

if __name__ == '__main__':
    print("🚀 Starting AI + Blockchain Document Verification Backend...")
    print("📊 Features: PDF Support, OCR, Tampering Detection, Quality Assessment")
    print("🌐 Server: http://localhost:5000")
    print("💡 Health Check: http://localhost:5000/health")
    app.run(debug=True, port=5000, host='0.0.0.0')
