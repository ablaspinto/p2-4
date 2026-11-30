def is_png_or_jpeg(file_data):
	return file_data.startswith(b"\x89PNG") or file_data.startswith(b"\xff\xd8")
