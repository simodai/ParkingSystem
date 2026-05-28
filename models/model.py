"""CNN 模型加载与单字符推理模块"""

import os
from typing import Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np
import torch
import torch.nn as nn
import torchvision.transforms as transforms
from PIL import Image, ImageOps


# 统一的类别表，默认覆盖常见的 0-9 与 A-F
DEFAULT_CLASSES: Tuple[str, ...] = (
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "A",
    "B",
    "C",
    "D",
    "E",
    "F",
)


class SimpleCNN(nn.Module):
    """与旧工程一致的 3 层卷积分类器"""

    def __init__(self, num_classes: int = len(DEFAULT_CLASSES)) -> None:
        super().__init__()
        self.conv1 = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout(0.25),
        )
        self.conv2 = nn.Sequential(
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout(0.25),
        )
        self.conv3 = nn.Sequential(
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout(0.25),
        )
        self.classifier = nn.Sequential(
            nn.Linear(128 * 4 * 4, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(256, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.conv1(x)
        x = self.conv2(x)
        x = self.conv3(x)
        x = torch.flatten(x, 1)
        return self.classifier(x)


def _resolve_classes(custom_classes: Optional[Sequence[str]]) -> Tuple[str, ...]:
    if custom_classes:
        return tuple(custom_classes)
    return DEFAULT_CLASSES


def load_cnn_model(
    model_path: Optional[str] = None,
    classes: Optional[Sequence[str]] = None,
) -> Tuple[SimpleCNN, torch.device, Tuple[str, ...]]:
    """加载 CNN 模型并保持与原项目权重兼容"""

    if model_path is None:
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        model_path = os.path.join(project_root, "models", "best_cnn_model.pth")

    resolved_classes = _resolve_classes(classes)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[Model] 使用设备: {device}")

    model = SimpleCNN(num_classes=len(resolved_classes))

    if os.path.exists(model_path):
        try:
            checkpoint = torch.load(model_path, map_location=device)
            state_dict = checkpoint.get("state_dict") or checkpoint
            model.load_state_dict(state_dict)
            print(f"[Model] 成功加载模型: {model_path}")
        except Exception as exc:  # noqa: BLE001
            print(f"[Model] 加载失败: {exc}，使用随机初始化")
    else:
        print(f"[Model] 警告: 模型文件不存在 {model_path}，使用随机初始化")

    model.to(device)
    model.eval()

    return model, device, resolved_classes


_PREDICT_TRANSFORM = transforms.Compose(
    [
        transforms.Resize((32, 32)),
        transforms.ToTensor(),
        transforms.Normalize((0.5,), (0.5,)),
    ]
)


def preprocess_char(char_img: np.ndarray) -> torch.Tensor:
    """对单字符图像进行与旧工程一致的预处理"""

    if char_img.ndim == 3:
        char_img = cv2.cvtColor(char_img, cv2.COLOR_BGR2GRAY)

    if len(np.unique(char_img)) > 2:
        _, char_img = cv2.threshold(char_img, 128, 255, cv2.THRESH_BINARY)

    pil_img = Image.fromarray(char_img)
    pil_img = ImageOps.invert(pil_img)
    pil_img = pil_img.point(lambda x: 255 if x > 128 else 0, mode="L")

    tensor = _PREDICT_TRANSFORM(pil_img)
    return tensor.unsqueeze(0)


def predict_chars(
    model: nn.Module,
    char_imgs: Iterable[np.ndarray],
    classes: Sequence[str],
    device: torch.device,
) -> Tuple[str, List[float]]:
    """批量识别字符并返回拼接结果及置信度列表"""

    char_imgs = list(char_imgs)
    if not char_imgs:
        return "", []

    result_chars: List[str] = []
    confidences: List[float] = []

    with torch.no_grad():
        for char_img in char_imgs:
            tensor = preprocess_char(char_img).to(device)
            logits = model(tensor)
            probs = torch.softmax(logits, dim=1)
            confidence, pred_idx = torch.max(probs, dim=1)

            pred_char = classes[pred_idx.item()]
            conf_val = confidence.item()

            result_chars.append(pred_char)
            confidences.append(conf_val)

            print(f"[Predict] {pred_char} (置信度: {conf_val:.2%})")

    return "".join(result_chars), confidences
