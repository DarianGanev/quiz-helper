import base64
import os
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Optional, Tuple

import mss
from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image
from pynput import keyboard
import tkinter as tk


PROMPT = """You are answering a Bulgarian true/false quiz.
Read the screenshot carefully.
There is a statement on the screen.
Answer with exactly one word only:
ВЯРНО or НЕВЯРНО.
No explanation.
No punctuation.
If uncertain, choose the more likely answer."""

FAST_GEMINI_PROMPT = """Read the screenshot statement.
Return exactly one character:
T if the statement is true.
F if the statement is false.
No punctuation.
If uncertain, choose T or F."""

ANSWER_TRUE = "ВЯРНО"
ANSWER_FALSE = "НЕВЯРНО"
ANSWER_ERROR = "ГРЕШКА"
DEFAULT_MODEL = "gpt-4.1"
DEFAULT_PROVIDER = "openai"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_MAX_OUTPUT_TOKENS = 8
FAST_PNG_COMPRESS_LEVEL = 1


def normalize_answer(text: str) -> str:
    """Force model output to one of the two visible quiz answers."""
    cleaned = (text or "").strip().upper().replace(".", "").replace("!", "")
    compact = cleaned.replace(" ", "")
    if ANSWER_FALSE in cleaned or "НЕВЯРНО" in compact:
        return ANSWER_FALSE
    if ANSWER_TRUE in cleaned:
        return ANSWER_TRUE
    if compact == "F" or compact.startswith("FALSE"):
        return ANSWER_FALSE
    if compact == "T" or compact.startswith("TRUE"):
        return ANSWER_TRUE
    if compact.startswith("НЕВЯ"):
        return ANSWER_FALSE
    if compact.startswith("ВЯР"):
        return ANSWER_TRUE
    return ANSWER_FALSE


def resize_for_api(image: Image.Image, max_side: int = 1600) -> Image.Image:
    """Downscale oversized crops while preserving readable text."""
    width, height = image.size
    largest = max(width, height)
    if largest <= max_side:
        return image

    scale = max_side / largest
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    return image.resize(new_size, Image.Resampling.LANCZOS)


def image_to_png_data_url(image: Image.Image) -> str:
    encoded = base64.b64encode(image_to_png_bytes(image)).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def image_to_png_bytes(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=FAST_PNG_COMPRESS_LEVEL)
    return buffer.getvalue()


def build_response_kwargs(image: Image.Image, model: str) -> dict:
    data_url = image_to_png_data_url(resize_for_api(image))
    return {
        "model": model,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": PROMPT},
                    {"type": "input_image", "image_url": data_url, "detail": "high"},
                ],
            }
        ],
        "max_output_tokens": 16,
        "temperature": 0,
    }


def parse_api_keys(raw: str) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for chunk in raw.replace("\n", ",").split(","):
        key = chunk.strip()
        if key and key not in seen:
            keys.append(key)
            seen.add(key)
    return keys


def get_gemini_api_keys() -> list[str]:
    keys = parse_api_keys(os.getenv("GEMINI_API_KEYS", ""))
    if keys:
        return keys
    return parse_api_keys(os.getenv("GEMINI_API_KEY", ""))


def should_try_next_gemini_key(exc: Exception) -> bool:
    message = str(exc).lower()
    quota_terms = ("quota", "rate limit", "resource_exhausted", "429")
    return not any(term in message for term in quota_terms)


def capture_region(region: Tuple[int, int, int, int]) -> Image.Image:
    left, top, width, height = region
    with mss.mss() as sct:
        shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
        return Image.frombytes("RGB", shot.size, shot.rgb)


def debug_save_screenshot(image: Image.Image) -> None:
    if os.getenv("DEBUG_SAVE_SCREENSHOTS", "false").lower() != "true":
        return

    debug_dir = Path("debug_screenshots")
    debug_dir.mkdir(exist_ok=True)
    image.save(debug_dir / f"crop_{int(time.time())}.png")


def log_error(exc: Exception) -> None:
    message = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {type(exc).__name__}: {exc}\n"
    Path("quiz_helper_error.log").write_text(message, encoding="utf-8")


def ask_openai_for_answer(image: Image.Image, model: str, timeout: float = 15.0) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY. Add it to .env.")

    client = OpenAI(api_key=api_key, timeout=timeout)
    response = client.responses.create(**build_response_kwargs(image, model))
    return normalize_answer(response.output_text)


def ask_gemini_for_answer_with_key(
    image: Image.Image,
    model: str,
    api_key: str,
    timeout: float = 15.0,
) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=int(timeout * 1000)),
    )
    png_part = types.Part.from_bytes(
        data=image_to_png_bytes(resize_for_api(image)),
        mime_type="image/png",
    )
    response = client.models.generate_content(
        model=model,
        contents=[png_part, FAST_GEMINI_PROMPT],
        config=types.GenerateContentConfig(
            temperature=0,
            max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    return normalize_answer(response.text or "")


def ask_gemini_for_answer(image: Image.Image, model: str, timeout: float = 15.0) -> str:
    api_keys = get_gemini_api_keys()
    if not api_keys:
        raise RuntimeError("Missing GEMINI_API_KEY or GEMINI_API_KEYS. Add it to .env.")

    last_error: Optional[Exception] = None
    for index, api_key in enumerate(api_keys):
        try:
            return ask_gemini_for_answer_with_key(image, model, api_key, timeout=timeout)
        except Exception as exc:
            last_error = exc
            if index == len(api_keys) - 1 or not should_try_next_gemini_key(exc):
                raise
    raise RuntimeError("All Gemini API keys failed.") from last_error


def ask_ai_for_answer(
    image: Image.Image,
    provider: str,
    openai_model: str,
    gemini_model: str,
    timeout: float = 15.0,
) -> str:
    normalized_provider = provider.strip().lower()
    if normalized_provider == "gemini":
        return ask_gemini_for_answer(image, gemini_model, timeout=timeout)
    if normalized_provider == "openai":
        return ask_openai_for_answer(image, openai_model, timeout=timeout)
    raise RuntimeError("AI_PROVIDER must be either 'openai' or 'gemini'.")


class RegionSelector:
    def __init__(self, root: tk.Tk, on_selected):
        self.root = root
        self.on_selected = on_selected
        self.start_x = 0
        self.start_y = 0
        self.rect_id: Optional[int] = None
        self.window: Optional[tk.Toplevel] = None

        with mss.mss() as sct:
            monitor = sct.monitors[0]
        self.left = monitor["left"]
        self.top = monitor["top"]
        self.width = monitor["width"]
        self.height = monitor["height"]

    def show(self) -> None:
        self.window = tk.Toplevel(self.root)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.attributes("-alpha", 0.35)
        self.window.configure(bg="black")
        self.window.geometry(f"{self.width}x{self.height}+{self.left}+{self.top}")
        self.window.bind("<Escape>", lambda _event: self.close())

        canvas = tk.Canvas(self.window, cursor="crosshair", bg="black", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        canvas.bind("<ButtonPress-1>", self.on_press)
        canvas.bind("<B1-Motion>", self.on_drag)
        canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas = canvas
        self.window.focus_force()

    def on_press(self, event) -> None:
        self.start_x = event.x
        self.start_y = event.y
        self.rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline="white", width=2
        )

    def on_drag(self, event) -> None:
        if self.rect_id is not None:
            self.canvas.coords(self.rect_id, self.start_x, self.start_y, event.x, event.y)

    def on_release(self, event) -> None:
        x1, y1 = self.start_x, self.start_y
        x2, y2 = event.x, event.y
        width = abs(x2 - x1)
        height = abs(y2 - y1)
        self.close()

        if width < 8 or height < 8:
            self.on_selected(None)
            return

        region = (
            self.left + min(x1, x2),
            self.top + min(y1, y2),
            width,
            height,
        )
        self.on_selected(region)

    def close(self) -> None:
        if self.window is not None and self.window.winfo_exists():
            self.window.destroy()
        self.window = None


class QuizHelperApp:
    def __init__(self) -> None:
        load_dotenv()
        self.provider = os.getenv("AI_PROVIDER", DEFAULT_PROVIDER)
        self.openai_model = os.getenv("OPENAI_MODEL", DEFAULT_MODEL)
        self.gemini_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.root = tk.Tk()
        self.root.title("Quiz Helper")
        self.root.geometry("330x56+24+24")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)
        self.root.protocol("WM_DELETE_WINDOW", self.hide_status)

        label = tk.Label(
            self.root,
            text="Quiz Helper running. Press Ctrl+Shift+Q to capture.",
            font=("Segoe UI", 9),
            padx=12,
            pady=12,
        )
        label.pack(fill="both", expand=True)

        self.popup: Optional[tk.Toplevel] = None
        self.selector: Optional[RegionSelector] = None
        self.busy = False
        self.listener = keyboard.GlobalHotKeys(
            {
                "<ctrl>+<shift>+q": lambda: self.root.after(0, self.start_capture),
                "<esc>": lambda: self.root.after(0, self.close_popup),
            }
        )

    def hide_status(self) -> None:
        self.root.withdraw()

    def start(self) -> None:
        self.listener.start()
        self.root.mainloop()
        self.listener.stop()

    def start_capture(self) -> None:
        if self.busy:
            return
        self.selector = RegionSelector(self.root, self.handle_region)
        self.selector.show()

    def handle_region(self, region: Optional[Tuple[int, int, int, int]]) -> None:
        if region is None:
            self.show_popup(ANSWER_ERROR)
            return

        self.busy = True
        self.show_popup("Thinking...", auto_close=False)
        thread = threading.Thread(target=self.process_region, args=(region,), daemon=True)
        thread.start()

    def process_region(self, region: Tuple[int, int, int, int]) -> None:
        try:
            image = capture_region(region)
            debug_save_screenshot(image)
            answer = ask_ai_for_answer(
                image,
                self.provider,
                self.openai_model,
                self.gemini_model,
            )
        except Exception as exc:
            log_error(exc)
            answer = ANSWER_ERROR
        self.root.after(0, lambda: self.finish_answer(answer))

    def finish_answer(self, answer: str) -> None:
        self.busy = False
        self.show_popup(answer, auto_close=True)

    def show_popup(self, text: str, auto_close: bool = True) -> None:
        self.close_popup()
        popup = tk.Toplevel(self.root)
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        popup.configure(bg="#111111")
        popup.bind("<Escape>", lambda _event: self.close_popup())

        label = tk.Label(
            popup,
            text=text,
            fg="white",
            bg="#111111",
            font=("Segoe UI", 22, "bold"),
            padx=22,
            pady=12,
        )
        label.pack()
        popup.update_idletasks()

        screen_width = popup.winfo_screenwidth()
        width = popup.winfo_width()
        x = int((screen_width - width) / 2)
        y = 80
        popup.geometry(f"+{x}+{y}")
        self.popup = popup
        popup.focus_force()

        if auto_close:
            popup.after(3000, self.close_popup)

    def close_popup(self) -> None:
        if self.popup is not None and self.popup.winfo_exists():
            self.popup.destroy()
        self.popup = None


if __name__ == "__main__":
    QuizHelperApp().start()
