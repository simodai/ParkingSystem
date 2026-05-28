import os
import sys

import cv2
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.recognition import locate_plate_easyocr, segment_plate_chars
from models.model import load_cnn_model, predict_chars

if len(sys.argv) > 1:
    image_path = sys.argv[1]
else:
    image_path = os.path.join(PROJECT_ROOT, "ui", "001.png")

print(f"[Test] 使用图片: {image_path}")
if not os.path.exists(image_path):
    raise FileNotFoundError(f"未找到测试图片: {image_path}")

data = np.fromfile(image_path, dtype=np.uint8)
if data.size == 0:
    raise ValueError(f"无法读取图像字节数据: {image_path}")

frame = cv2.imdecode(data, cv2.IMREAD_COLOR)
if frame is None or frame.size == 0:
    raise ValueError(f"OpenCV 无法读取图像: {image_path}")

# Step 1：定位 + 裁剪
box, plate_img, annotated = locate_plate_easyocr(frame)

print("定位框:", box)
cv2.imshow("Whole Frame + Box", annotated)
if plate_img is not None:
    cv2.imshow("Plate Crop", plate_img)

# Step 2：分割
char_imgs = segment_plate_chars(plate_img)
print("分割出的字符数量:", len(char_imgs))

for idx, char in enumerate(char_imgs):
    cv2.imshow(f"char_{idx}", char)

if char_imgs:
    model, device, classes = load_cnn_model()
    result, confidences = predict_chars(model, char_imgs, classes, device)
    print("识别结果:", result)
    print("各字符置信度:", [f"{c:.2%}" for c in confidences])
else:
    print("未获取到可识别字符，跳过模型推理。")

cv2.waitKey(0)
cv2.destroyAllWindows()