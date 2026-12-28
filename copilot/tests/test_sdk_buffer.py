from app.backend import ClaudeSdkBackend
from app.connectors import MAX_IMAGE_BYTES, MAX_IMAGES


def test_buffer_fits_largest_connector_images(tmp_path):
    options = ClaudeSdkBackend("token", "claude-sonnet-5-6", tmp_path)._options("low")
    largest = MAX_IMAGES * MAX_IMAGE_BYTES * 4 // 3  # Base64
    assert options.max_buffer_size > 2 * largest


def test_file_readers_return_a_whole_game():
    from app import artifacts, fileedit
    from app.ha_tools import FILE_RESULT_CHARS

    code = "\n".join(f"const sprite{i} = draw({i});" for i in range(8000))  # rund 240.000 Zeichen
    assert 200_000 < len(code) < artifacts.CONTENT_MAX
    text = fileedit.read_file("text", code.encode())
    assert "const sprite7999" in text and "gekürzt" not in text
    assert len(text) <= FILE_RESULT_CHARS < 500_000  # darüber kürzt das Claude-Programm selbst
