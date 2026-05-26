import base64
import unittest
from io import BytesIO

from PIL import Image

from main import (
    ask_ai_for_answer,
    build_response_kwargs,
    FAST_GEMINI_PROMPT,
    GEMINI_MAX_OUTPUT_TOKENS,
    image_to_png_bytes,
    image_to_png_data_url,
    normalize_answer,
    parse_api_keys,
    resize_for_api,
    should_try_next_gemini_key,
)


class QuizHelperTests(unittest.TestCase):
    def test_normalize_answer_allows_only_required_bulgarian_words(self):
        self.assertEqual(normalize_answer(" ВЯРНО.\n"), "ВЯРНО")
        self.assertEqual(normalize_answer("не вярно"), "НЕВЯРНО")
        self.assertEqual(normalize_answer("ВЯР"), "ВЯРНО")
        self.assertEqual(normalize_answer("НЕВЯ"), "НЕВЯРНО")
        self.assertEqual(normalize_answer("T"), "ВЯРНО")
        self.assertEqual(normalize_answer("F"), "НЕВЯРНО")
        self.assertEqual(normalize_answer("not sure"), "НЕВЯРНО")

    def test_resize_for_api_preserves_small_images(self):
        image = Image.new("RGB", (400, 200), "white")
        resized = resize_for_api(image)
        self.assertEqual(resized.size, (400, 200))

    def test_resize_for_api_scales_large_images(self):
        image = Image.new("RGB", (4000, 2000), "white")
        resized = resize_for_api(image, max_side=1600)
        self.assertEqual(resized.size, (1600, 800))

    def test_image_to_png_data_url_returns_valid_png_data_url(self):
        image = Image.new("RGB", (20, 10), "white")
        data_url = image_to_png_data_url(image)
        prefix = "data:image/png;base64,"
        self.assertTrue(data_url.startswith(prefix))
        decoded = base64.b64decode(data_url[len(prefix) :])
        loaded = Image.open(BytesIO(decoded))
        self.assertEqual(loaded.format, "PNG")

    def test_image_to_png_bytes_returns_valid_png(self):
        image = Image.new("RGB", (20, 10), "white")
        loaded = Image.open(BytesIO(image_to_png_bytes(image)))
        self.assertEqual(loaded.format, "PNG")

    def test_response_request_uses_api_token_minimum(self):
        image = Image.new("RGB", (20, 10), "white")
        kwargs = build_response_kwargs(image, "gpt-4.1")
        self.assertGreaterEqual(kwargs["max_output_tokens"], 16)

    def test_unknown_provider_is_rejected(self):
        image = Image.new("RGB", (20, 10), "white")
        with self.assertRaisesRegex(RuntimeError, "AI_PROVIDER"):
            ask_ai_for_answer(image, "bad-provider", "gpt-4.1", "gemini-3.5-flash")

    def test_gemini_output_cap_allows_short_final_answer(self):
        self.assertLessEqual(GEMINI_MAX_OUTPUT_TOKENS, 16)

    def test_fast_gemini_prompt_uses_single_letter_answer(self):
        self.assertIn("T", FAST_GEMINI_PROMPT)
        self.assertIn("F", FAST_GEMINI_PROMPT)

    def test_parse_api_keys_accepts_commas_newlines_and_deduplicates(self):
        raw = " key-one, key-two\nkey-one \n\n key-three "
        self.assertEqual(parse_api_keys(raw), ["key-one", "key-two", "key-three"])

    def test_gemini_key_failover_does_not_mask_quota_errors(self):
        exc = RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
        self.assertFalse(should_try_next_gemini_key(exc))

    def test_gemini_key_failover_allows_non_quota_request_errors(self):
        exc = RuntimeError("temporary server disconnected")
        self.assertTrue(should_try_next_gemini_key(exc))


if __name__ == "__main__":
    unittest.main()
