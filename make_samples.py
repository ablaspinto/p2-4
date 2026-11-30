import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

if len(sys.argv) > 1:
	OUTPUT_DIRECTORY = sys.argv[1]
else:
	OUTPUT_DIRECTORY = "samples"
if len(sys.argv) > 2:
	SAMPLE_COUNT = int(sys.argv[2])
else:
	SAMPLE_COUNT = 20
random.seed(440)

FIRST_NAMES = ["Maria", "James", "Aisha", "Wei", "Carlos", "Priya", "Daniel", "Fatima", "Liam", "Sofia", "Omar", "Grace"]
LAST_NAMES = ["Lopez", "Johnson", "Khan", "Chen", "Rivera", "Patel", "Smith", "Ali", "Brown", "Nguyen", "Davis", "Kim"]
POSITIONS = ["Warehouse Associate (J-1042)", "Delivery Driver (J-2210)", "Cashier (J-0318)", "Line Cook (J-0775)"]
STREETS = ["Main St", "Lake Ave", "Jefferson Rd", "East Ave", "Monroe Ave"]
CITIES = ["Rochester, NY 14623", "Henrietta, NY 14467", "Pittsford, NY 14534"]
LOCATIONS = ["Rochester", "Henrietta", "Pittsford"]
AVAILABILITIES = ["Full time, start 12/15", "Part time, start 01/05"]
PROBLEMS = ["missing email", "misread phone", "noisy name"]
LETTER_PAGE_SIZE_AT_150_DPI = (1275, 1650)

def create_application(index):
	"""Return a map of each field name to its value, and the problem planted in the sample or None."""
	first_name = random.choice(FIRST_NAMES)
	last_name = random.choice(LAST_NAMES)
	field_name_to_value = {
		"Name": f"{first_name} {last_name}",
		"Email": f"{first_name.lower()}.{last_name.lower()}{index}@example.com",
		"Phone": f"585-{random.randint(200, 999)}-{random.randint(1000, 9999)}",
		"Mailing Address": f"{random.randint(10, 999)} {random.choice(STREETS)}, {random.choice(CITIES)}",
		"Position Applied For": random.choice(POSITIONS),
		"Preferred Location": random.choice(LOCATIONS),
		"Availability": random.choice(AVAILABILITIES),
		"Work Authorization": "Yes",
	}
	is_problem_application = index % 4 == 3
	if not is_problem_application:
		return field_name_to_value, None
	problem = random.choice(PROBLEMS)
	if problem == "missing email":
		field_name_to_value["Email"] = ""
	elif problem == "misread phone":
		field_name_to_value["Phone"] = "58S-2l9-OO41"
	else:
		field_name_to_value["Name"] = f"{first_name} |{last_name}~"
	return field_name_to_value, problem

def render_scan(field_name_to_value, output_path):
	image = Image.new("RGB", LETTER_PAGE_SIZE_AT_150_DPI, "white")
	drawing = ImageDraw.Draw(image)
	title_font = ImageFont.load_default(size=40)
	body_font = ImageFont.load_default(size=28)
	drawing.text((80, 70), "EMPLOYMENT APPLICATION", fill="black", font=title_font)
	line_top = 180
	for field_name, value in field_name_to_value.items():
		# One "Label: value" line per field is the layout the Parsing Service's ReadForm expects.
		drawing.text((80, line_top), f"{field_name}: {value}", fill="black", font=body_font)
		drawing.line((80, line_top + 38, 1195, line_top + 38), fill="lightgray")
		line_top += 75
	hidden_ocr_text = "\n".join(f"{field_name}: {value}" for field_name, value in field_name_to_value.items())
	png_metadata = PngImagePlugin.PngInfo()
	png_metadata.add_text("ocr_text", hidden_ocr_text)
	image.save(output_path, pnginfo=png_metadata)

if __name__ == "__main__":
	os.makedirs(OUTPUT_DIRECTORY, exist_ok=True)
	for index in range(SAMPLE_COUNT):
		field_name_to_value, problem = create_application(index)
		sample_number = index + 1
		render_scan(field_name_to_value, os.path.join(OUTPUT_DIRECTORY, f"application_{sample_number:03d}.png"))
	print(f"wrote {SAMPLE_COUNT} sample applications to {OUTPUT_DIRECTORY}/")
