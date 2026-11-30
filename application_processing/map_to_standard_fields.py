import config

def normalize_parsed_field_name(parsed_field_name):
	return parsed_field_name.strip().lower().rstrip(":")

def map_parsed_fields_to_standard_fields(parsed_field_name_to_value):
	normalized_parsed_field_name_to_value = {
		normalize_parsed_field_name(parsed_field_name): value.strip()
		for parsed_field_name, value in parsed_field_name_to_value.items()
	}
	standard_field_to_value = {}
	for standard_field, parsed_field_names in config.STANDARD_FIELD_TO_PARSED_FIELD_NAMES.items():
		for parsed_field_name in parsed_field_names:
			if normalized_parsed_field_name_to_value.get(parsed_field_name):
				standard_field_to_value[standard_field] = normalized_parsed_field_name_to_value[parsed_field_name]
				break
	return standard_field_to_value
