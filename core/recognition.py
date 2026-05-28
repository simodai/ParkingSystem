"""车牌识别核心模块：EasyOCR 定位 + OpenCV 分割 + CNN 识别"""

from __future__ import annotations

import os
import sys
from typing import Iterable, List, Optional, Tuple

import cv2
import numpy as np
import torch

# 添加项目路径，确保可以导入 models 包
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

EASYOCR_MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "easyocr_models")

from models.model import load_cnn_model, predict_chars

try:
    import easyocr
    EASYOCR_AVAILABLE = True
except ImportError:
    print("[Warning] EasyOCR 未安装，请运行: pip install easyocr")
    EASYOCR_AVAILABLE = False

EASYOCR_LANGS: Tuple[str, ...] = ("en",)


def locate_plate_simple(frame: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
    """降级方案：基于轮廓的车牌定位 (当EasyOCR失败时使用)"""
    if frame is None or frame.size == 0:
        return None

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, binary = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (17, 5))
    morphed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(morphed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best_box = None
    max_area = 0
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        aspect = cw / max(ch, 1)
        # 宽长比限制 (车牌通常是扁长的)
        if 2.0 < aspect < 6.0 and cw > 50 and ch > 15:
            area = cw * ch
            if area > max_area:
                max_area = area
                best_box = (x, y, x + cw, y + ch)

    if best_box:
        print("[Locate] ⚠️ EasyOCR 未找到目标，使用了备用轮廓检测 (可能误检阴影)")
    return best_box


def _normalize_box(box: Iterable) -> Optional[Tuple[int, int, int, int]]:
    """
    标准化坐标框。
    EasyOCR readtext 返回的是 [[x1,y1], [x2,y2], [x3,y3], [x4,y4]] 格式的多边形
    """
    try:
        arr = np.array(box, dtype=float)
        # 兼容性处理
        if arr.ndim == 1 and arr.size == 4:
             x_min, x_max, y_min, y_max = arr
             return int(x_min), int(y_min), int(x_max), int(y_max)
        
        # 常见情况：多边形四个点
        arr = arr.reshape(-1, 2)
        xs = arr[:, 0]
        ys = arr[:, 1]
        x1, x2 = int(xs.min()), int(xs.max())
        y1, y2 = int(ys.min()), int(ys.max())
        return x1, y1, x2, y2
    except Exception:
        return None


def locate_plate_easyocr(
    frame: np.ndarray,
    reader: "easyocr.Reader" | None = None,
    use_gpu: Optional[bool] = None,
    pad: int = 5,
) -> Tuple[Optional[Tuple[int, int, int, int]], Optional[np.ndarray], np.ndarray]:
    """Step 1：使用 EasyOCR (readtext模式) 定位并裁剪车牌"""

    if frame is None or frame.size == 0:
        return None, None, frame if frame is not None else np.zeros((1, 1, 3), dtype=np.uint8)

    # 1. 初始化 Reader
    if reader is None:
        if not EASYOCR_AVAILABLE:
            box = locate_plate_simple(frame)
            annotated = _annotate_frame(frame, box)
            return box, _crop_plate(frame, box), annotated

        if use_gpu is None:
            use_gpu = torch.cuda.is_available()

        try:
            # 只加载英文模型，速度快
            os.makedirs(EASYOCR_MODEL_DIR, exist_ok=True)
            reader = easyocr.Reader(EASYOCR_LANGS, gpu=use_gpu, model_storage_directory=EASYOCR_MODEL_DIR)
        except Exception as exc:
            print(f"[Locate] EasyOCR 初始化失败: {exc}")
            box = locate_plate_simple(frame)
            return box, _crop_plate(frame, box), _annotate_frame(frame, box)

    # 2. 执行检测 (使用 readtext 而不是 detect，更稳定)
    # EasyOCR 需要 RGB 格式
    try:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        # detail=1 返回详细坐标
        results = reader.readtext(rgb_frame)
    except Exception as exc:
        print(f"[Locate] EasyOCR 检测异常: {exc}")
        box = locate_plate_simple(frame)
        return box, _crop_plate(frame, box), _annotate_frame(frame, box)

    # 3. 解析结果
    best_box = None
    max_area = 0
    
    # results 结构: [(bbox, text, prob), ...]
    for (bbox, text, prob) in results:
        rect = _normalize_box(bbox)
        if rect is None:
            continue
        
        x1, y1, x2, y2 = rect
        
        # 简单的过滤：置信度太低或者框太小的不要
        if prob < 0.2: 
            continue
            
        area = (x2 - x1) * (y2 - y1)
        # 找最大的框，通常就是车牌
        if area > max_area and area > 1000:
            max_area = area
            best_box = (x1, y1, x2, y2)

    # 4. 如果没找到，降级处理
    if best_box is None:
        print("[Locate] EasyOCR 未检测到文字，尝试轮廓检测")
        box = locate_plate_simple(frame)
        annotated = _annotate_frame(frame, box)
        return box, _crop_plate(frame, box), annotated

    # 5. 成功找到
    x1, y1, x2, y2 = best_box
    h, w = frame.shape[:2]
    # 稍微扩大一点框 (padding)，防止切掉字符边缘
    x1 = max(0, x1 - pad)
    x2 = min(w, x2 + pad)
    y1 = max(0, y1 - pad)
    y2 = min(h, y2 + pad)

    cropped = frame[y1:y2, x1:x2]
    boxed_frame = _annotate_frame(frame, (x1, y1, x2, y2))
    print(f"[Locate] ✅ EasyOCR 成功定位: ({x1}, {y1}) - ({x2}, {y2})")

    return (x1, y1, x2, y2), cropped, boxed_frame

def segment_plate_chars(plate_img: np.ndarray) -> List[np.ndarray]:
    """Step 2：对车牌小图进行字符分割 (修复左右边框干扰版)"""

    if plate_img is None or plate_img.size == 0:
        return []

    if plate_img.ndim == 3:
        gray = cv2.cvtColor(plate_img, cv2.COLOR_BGR2GRAY)
    else:
        gray = plate_img

    # 1. 预处理：高斯模糊 + OTSU 二值化
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # 2. 形态学操作：清理微小噪点
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel, iterations=1)

    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    h_plate, w_plate = binary.shape
    
    # 基础尺寸过滤
    min_char_height = h_plate * 0.4  
    min_char_width = w_plate * 0.02  

    raw_boxes = []
    for contour in contours:
        x, y, cw, ch = cv2.boundingRect(contour)
        
        # --- 策略 A: 扩大边缘安全区 ---
        # 回退到 5 像素，避免切掉靠边的字符 (如 '1')
        if x < 5 or (x + cw) > w_plate - 5:
            continue

        # 宽高比限制 (Character Aspect Ratio)
        ratio = ch / cw
        # 这里的 10.0 可以防止极度细长的线，但有时候线本身不够细
        if ch >= min_char_height and cw >= min_char_width and 1.0 < ratio < 12.0:
            raw_boxes.append((x, y, cw, ch))

    if not raw_boxes:
        return []

    # --- 策略 B: 双重中位数过滤 (高度 + 宽度) ---
    # 计算中位数
    heights = [b[3] for b in raw_boxes]
    widths = [b[2] for b in raw_boxes]
    median_h = np.median(heights)
    median_w = np.median(widths)

    valid_boxes = []
    for (x, y, cw, ch) in raw_boxes:
        # 1. 高度一致性：不能比中位数矮太多 (排除上下杂质)
        if ch < median_h * 0.70:
            continue

        # 2. 宽度一致性：不能比中位数瘦太多 (排除左右边框的竖线)
        # 边缘区域缩小回 12%，避免误伤靠边的 '1'
        is_at_edge = (x < w_plate * 0.12) or (x + cw > w_plate * 0.88)
        # 阈值降低回 0.35 (即宽度小于中位数的 35% 且在边缘的，才视为噪声)
        is_too_thin = (cw < median_w * 0.35)

        # 如果既在边缘，又特别瘦，肯定是干扰线
        if is_at_edge and is_too_thin:
            continue

        valid_boxes.append((x, y, cw, ch))

    # 按 x 坐标排序
    valid_boxes.sort(key=lambda b: b[0])

    chars: List[np.ndarray] = []
    for x, y, cw, ch in valid_boxes:
        roi = binary[y : y + ch, x : x + cw]
        
        # 保持长宽比缩放 + 填充
        h, w = roi.shape
        target_size = 28
        
        scale = min(target_size / h, target_size / w)
        new_h, new_w = int(h * scale), int(w * scale)
        
        resized = cv2.resize(roi, (new_w, new_h))
        
        delta_h = 32 - new_h
        delta_w = 32 - new_w
        top, bottom = delta_h // 2, delta_h - (delta_h // 2)
        left, right = delta_w // 2, delta_w - (delta_w // 2)
        
        padded = cv2.copyMakeBorder(resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=0)
        chars.append(padded)

    print(f"[Segment] 优化分割：保留 {len(chars)} 个字符 (过滤前 {len(raw_boxes)})")
    return chars


def _crop_plate(frame: np.ndarray, box: Optional[Tuple[int, int, int, int]]) -> Optional[np.ndarray]:
    if box is None:
        return None
    x1, y1, x2, y2 = box
    return frame[y1:y2, x1:x2]


def _annotate_frame(
    frame: np.ndarray,
    box: Optional[Tuple[int, int, int, int]],
    color: Tuple[int, int, int] = (0, 0, 255),
    thickness: int = 3,
) -> np.ndarray:
    annotated = frame.copy()
    if box is not None:
        x1, y1, x2, y2 = box
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
    return annotated


class PlateRecognizer:
    """车牌识别器：封装定位、分割与识别"""

    def __init__(self, use_gpu: Optional[bool] = None) -> None:
        self.model = None
        self.device: Optional[torch.device] = None
        self.classes: Optional[Tuple[str, ...]] = None
        self.reader = None
        self.use_gpu = torch.cuda.is_available() if use_gpu is None else use_gpu

        self._initialize_models()

    def _initialize_models(self) -> None:
        print("[RecognizerInit] 正在加载 CNN 模型...")
        try:
            self.model, self.device, self.classes = load_cnn_model()
            print(f"[RecognizerInit] CNN 模型加载成功，设备: {self.device}")
        except Exception as exc:
            print(f"[RecognizerInit] CNN 模型加载失败: {exc}")
            return

        if not EASYOCR_AVAILABLE:
            print("[RecognizerInit] EasyOCR 不可用，将使用轮廓检测")
            return

        print("[RecognizerInit] 正在初始化 EasyOCR (首次加载可能较慢)...")
        try:
            os.makedirs(EASYOCR_MODEL_DIR, exist_ok=True)
            self.reader = easyocr.Reader(EASYOCR_LANGS, gpu=self.use_gpu, model_storage_directory=EASYOCR_MODEL_DIR)
            print("[RecognizerInit] EasyOCR 初始化完成")
        except Exception as exc:
            print(f"[RecognizerInit] EasyOCR 初始化失败: {exc}，将改用轮廓检测")
            self.reader = None

    def process_frame(
        self, frame: np.ndarray
    ) -> Tuple[Optional[str], np.ndarray, Optional[np.ndarray], List[np.ndarray]]:
        """
        处理单帧图像
        Returns:
            result_str: 识别结果字符串
            frame_with_box: 画了框的完整图
            plate_img: 裁剪出的车牌图
            char_imgs: 分割出的单个字符图列表
        """
        if self.model is None:
            return "Err:NoModel", frame, None, []

        # 1. 定位 (Step 1)
        box, plate_img, frame_with_box = locate_plate_easyocr(
            frame, reader=self.reader, use_gpu=self.use_gpu
        )
        
        if box is None or plate_img is None or plate_img.size == 0:
            return None, frame_with_box, None, []

        # 2. 分割 (Step 2)
        char_imgs = segment_plate_chars(plate_img)
        if not char_imgs:
            print("[Recognize] 定位成功但未分割到字符")
            return "NoChars", frame_with_box, plate_img, []

        # 3. 识别 (Step 3)
        try:
            result_str, confidences = predict_chars(
                self.model, char_imgs, self.classes, self.device
            )
            print(f"[Recognize] 最终结果: {result_str}")
            return result_str, frame_with_box, plate_img, char_imgs
        except Exception as exc:
            print(f"[Recognize] CNN 识别过程出错: {exc}")
            return "Err:CNN", frame_with_box, plate_img, char_imgs
