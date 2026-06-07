import os
import sys
import subprocess
import urllib.request

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("Pillow (PIL) is not installed. Installing it automatically via pip...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "Pillow"])
        from PIL import Image, ImageDraw, ImageFont
        print("Pillow installed successfully!")
    except Exception as e:
        print(f"Failed to install Pillow automatically: {e}")
        print("Please run 'pip install Pillow' manually, or activate your virtual environment.")
        sys.exit(1)

def generate_sample_id():
    print("Generating sample mock ID card...")
    
    # 1. Download sample test portrait (Lena) for face detection testing
    portrait_url = "https://raw.githubusercontent.com/opencv/opencv/master/samples/data/lena.jpg"
    temp_portrait = "temp_portrait.jpg"
    
    try:
        print(f"Downloading test portrait from {portrait_url}...")
        urllib.request.urlretrieve(portrait_url, temp_portrait)
        face_img = Image.open(temp_portrait)
        # Crop and resize to passport photo size (e.g., 200x240)
        face_img = face_img.crop((150, 150, 400, 450)) # crop head area
        face_img = face_img.resize((180, 220))
    except Exception as e:
        print(f"Could not download portrait ({e}). Creating a fallback placeholder face...")
        # Fallback: Draw a simple placeholder face structure
        face_img = Image.new("RGB", (180, 220), color=(220, 220, 220))
        fd = ImageDraw.Draw(face_img)
        # Draw face oval
        fd.ellipse([30, 40, 150, 180], fill=(244, 200, 170), outline=(180, 140, 110), width=3)
        # Draw eyes
        fd.ellipse([60, 80, 75, 95], fill=(50, 50, 50))
        fd.ellipse([105, 80, 120, 95], fill=(50, 50, 50))
        # Draw nose
        fd.polygon([(90, 95), (85, 125), (95, 125)], fill=(224, 180, 150))
        # Draw mouth
        fd.chord([70, 130, 110, 160], start=0, end=180, fill=(200, 80, 80))
    
    # 2. Create the ID Card background (800 x 500)
    card = Image.new("RGB", (800, 500), color=(255, 255, 255))
    draw = ImageDraw.Draw(card)
    
    # Draw a subtle border
    draw.rectangle([10, 10, 790, 490], outline=(200, 200, 200), width=3)
    
    # Draw top header bar (Aadhaar-style Saffron and Green bands)
    draw.rectangle([10, 10, 790, 30], fill=(255, 153, 51)) # Saffron
    draw.rectangle([10, 30, 790, 50], fill=(255, 255, 255)) # White
    draw.rectangle([10, 50, 790, 70], fill=(18, 140, 18)) # Green
    
    # Try loading Windows Arial font, fallback to default if not found
    try:
        # Standard paths on Windows
        font_path = "C:\\Windows\\Fonts\\arial.ttf"
        font_title = ImageFont.truetype(font_path, 28)
        font_sub = ImageFont.truetype(font_path, 20)
        font_body = ImageFont.truetype(font_path, 22)
        font_id = ImageFont.truetype(font_path, 34)
    except Exception:
        print("Arial font not found, falling back to default system font.")
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_id = ImageFont.load_default()
    
    # Header text
    draw.text((250, 80), "UNIQUE IDENTIFICATION AUTHORITY OF INDIA", fill=(100, 100, 100), font=font_sub)
    draw.text((320, 115), "GOVERNMENT OF INDIA", fill=(0, 0, 102), font=font_title)
    
    # Paste face photo on the left side
    card.paste(face_img, (50, 160))
    # Border for the photo
    draw.rectangle([48, 158, 232, 382], outline=(150, 150, 150), width=2)
    
    # Draw ID Details (Name, DOB, Gender, ID Number)
    # Positioning details on the right side
    start_x = 270
    draw.text((start_x, 180), "Name: Lena Soderberg", fill=(50, 50, 50), font=font_body)
    draw.text((start_x, 225), "DOB: 12/05/1994", fill=(50, 50, 50), font=font_body)
    draw.text((start_x, 270), "Gender: FEMALE", fill=(50, 50, 50), font=font_body)
    
    # Draw the Aadhaar ID Number at the bottom center
    id_text = "5432 9876 1204"
    draw.text((330, 410), id_text, fill=(204, 0, 0), font=font_id)
    
    # Clean up temp file
    if os.path.exists(temp_portrait):
        try:
            os.remove(temp_portrait)
        except Exception:
            pass
            
    # Save the generated image
    output_path = "sample_id.jpg"
    card.save(output_path, "JPEG", quality=95)
    print(f"Success! Mock ID card saved to: {os.path.abspath(output_path)}")

if __name__ == "__main__":
    generate_sample_id()
