"""Analiza obrazu: zmiany, jasność, regiony tekstu, dopasowanie szablonu."""

from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image


class VisionAnalyzer:
    @staticmethod
    def describe(image: Image.Image) -> dict[str, Any]:
        rgb = image.convert("RGB")
        arr = np.asarray(rgb, dtype=np.uint8)
        gray = np.asarray(rgb.convert("L"), dtype=np.uint8)
        return {
            "width": rgb.width,
            "height": rgb.height,
            "mean_brightness": round(float(gray.mean()), 2),
            "contrast_std": round(float(gray.std()), 2),
            "dark_pixel_ratio": round(float((gray < 32).mean()), 4),
            "bright_pixel_ratio": round(float((gray > 224).mean()), 4),
            "mean_rgb": [round(float(arr[:, :, i].mean()), 1) for i in range(3)],
            "unique_colors_sample": int(len(np.unique(arr[:: max(1, arr.shape[0] // 100)][:: max(1, arr.shape[1] // 100)], axis=0))),
        }

    @staticmethod
    def diff(before: Image.Image, after: Image.Image, threshold: int = 18) -> dict[str, Any]:
        """Zwraca obszar zmian między dwoma zrzutami (np. skutek kliknięcia)."""
        if before.size != after.size:
            after = after.resize(before.size, Image.Resampling.LANCZOS)
        a = np.asarray(before.convert("L"), dtype=np.int16)
        b = np.asarray(after.convert("L"), dtype=np.int16)
        mask = np.abs(b - a) > threshold
        if not mask.any():
            return {"changed": False, "ratio": 0.0, "bbox": None, "mean_delta": 0.0}
        ys, xs = np.where(mask)
        return {
            "changed": True,
            "ratio": round(float(mask.mean()), 5),
            "bbox": {
                "left": int(xs.min()), "top": int(ys.min()),
                "width": int(xs.max() - xs.min() + 1),
                "height": int(ys.max() - ys.min() + 1),
            },
            "mean_delta": round(float(np.abs(b - a)[mask].mean()), 2),
        }

    @staticmethod
    def text_regions(image: Image.Image) -> list[dict[str, int]]:
        """Wykrywa kandydujące obszary tekstu (morfologia + kontury OpenCV)."""
        import cv2

        gray = np.asarray(image.convert("L"), dtype=np.uint8)
        binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3))
        dilated = cv2.dilate(binary, kernel, iterations=2)
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if w >= 12 and h >= 8 and w < image.width * 0.98 and h < image.height * 0.5:
                regions.append({"left": x, "top": y, "width": w, "height": h})
        return sorted(regions, key=lambda r: (r["top"], r["left"]))[:100]

    @staticmethod
    def locate(template: Image.Image, image: Image.Image, threshold: float = 0.85) -> dict[str, Any]:
        """Znajduje szablon na ekranie (cv2.matchTemplate)."""
        import cv2

        screen = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
        needle = cv2.cvtColor(np.asarray(template.convert("RGB")), cv2.COLOR_RGB2BGR)
        if needle.shape[0] > screen.shape[0] or needle.shape[1] > screen.shape[1]:
            raise ValueError("Szablon jest większy niż obraz")
        result = cv2.matchTemplate(screen, needle, cv2.TM_CCOEFF_NORMED)
        _, max_value, _, max_location = cv2.minMaxLoc(result)
        matched = float(max_value) >= threshold
        return {
            "matched": matched,
            "confidence": round(float(max_value), 4),
            "center": {
                "x": int(max_location[0] + needle.shape[1] / 2),
                "y": int(max_location[1] + needle.shape[0] / 2),
            },
            "bbox": {
                "left": int(max_location[0]), "top": int(max_location[1]),
                "width": needle.shape[1], "height": needle.shape[0],
            },
        }
