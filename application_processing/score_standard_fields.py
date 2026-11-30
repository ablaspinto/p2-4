import re

import config

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
OCR_NOISE_CHARACTER_PATTERN = re.compile(r"[|~§¦#_^`{}\[\]<>\\]")
NAME_WORD_PATTERN = r"[A-Za-z.'-]+"

VALID_FORMAT_CONFIDENCE_SCORE = 0.95
WRONG_FORMAT_CONFIDENCE_SCORE = 0.45
MISSING_CONFIDENCE_SCORE = 0.0
OCR_NOISE_PENALTY = 0.3
MAX_OCR_NOISE_RATIO = 0.05

def has_valid_format(*, standard_field, value):
	if standard_field == "name":
		words = value.split()
		return len(words) >= 2 and all(re.fullmatch(NAME_WORD_PATTERN, word) for word in words)
	if standard_field == "email":
		return bool(EMAIL_PATTERN.match(value))
	if standard_field == "phone":
		digit_count = len(re.sub(r"\D", "", value))
		return digit_count in (10, 11) and not re.search(r"[A-Za-z]", value)
	if standard_field == "address":
		return bool(re.search(r"\d", value)) and bool(re.search(r"[A-Za-z]{3,}", value))
	return len(value) >= 2

def has_ocr_noise(value):
	noise_character_count = len(OCR_NOISE_CHARACTER_PATTERN.findall(value))
	return noise_character_count / len(value) > MAX_OCR_NOISE_RATIO

def score_standard_field(*, standard_field, value):
	"""Return the confidence score and the low confidence reason, or None when there is no reason."""
	if not value:
		confidence_score, low_confidence_reason = MISSING_CONFIDENCE_SCORE, "missing"
	elif not has_valid_format(standard_field=standard_field, value=value):
		confidence_score, low_confidence_reason = WRONG_FORMAT_CONFIDENCE_SCORE, "does not match expected format"
	else:
		confidence_score, low_confidence_reason = VALID_FORMAT_CONFIDENCE_SCORE, None
	if value and has_ocr_noise(value):
		confidence_score, low_confidence_reason = confidence_score - OCR_NOISE_PENALTY, "OCR noise characters"
	return round(max(confidence_score, 0.0), 2), low_confidence_reason

def score_standard_fields(standard_field_to_value):
	"""Return a map of each standard field to its confidence score and a map of each standard field to its low confidence reason."""
	standard_field_to_confidence_score = {}
	standard_field_to_low_confidence_reason = {}
	for standard_field in config.REQUIRED_STANDARD_FIELDS + config.OPTIONAL_STANDARD_FIELDS:
		confidence_score, low_confidence_reason = score_standard_field(
			standard_field=standard_field,
			value=standard_field_to_value.get(standard_field, ""),
		)
		standard_field_to_confidence_score[standard_field] = confidence_score
		if low_confidence_reason:
			standard_field_to_low_confidence_reason[standard_field] = low_confidence_reason
	return standard_field_to_confidence_score, standard_field_to_low_confidence_reason
