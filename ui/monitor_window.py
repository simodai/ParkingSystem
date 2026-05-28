"""
车牌识别监控窗口
流程：开启摄像头 -> 拍照识别 -> 显示结果 -> 确认入库/出库 -> 保存JSON
"""
import cv2
import sys
import os
import time
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QMessageBox, QComboBox, QSizePolicy, QGridLayout, QFrame)
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QImage, QPixmap, QFont

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db import DatabaseClient
from core.recognition import PlateRecognizer


class MonitorWindow(QMainWindow):
    """车牌识别监控窗口（改进版）"""
    
    def __init__(self, db: DatabaseClient = None, refresh_callback=None):
        super().__init__()
        self.setWindowTitle("车牌识别监控系统")
        self.resize(1200, 800)
        
        self.db = db if db else DatabaseClient()
        self.refresh_callback = refresh_callback
        
        # 识别器初始化
        self.recognizer = None
        self._init_recognizer()
        
        # 摄像头相关
        self.cap = cv2.VideoCapture()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_frame)
        self.current_frame = None
        self.is_recording = False
        
        # 识别状态
        self.last_plate = None
        self.last_frame_with_box = None
        self.last_plate_crop = None
        self.last_char_imgs = []
        self.auto_mode = True
        self.auto_confirm_secs = 2.0
        self.rec_interval_ms = 500
        self._last_rec_ts = 0.0
        self._last_plate_candidate = None
        self._plate_start_ts = 0.0
        
        self.init_ui()
    
    def _init_recognizer(self):
        """初始化识别器"""
        print("[MonitorWindow] 正在初始化车牌识别器...")
        try:
            self.recognizer = PlateRecognizer(use_gpu=True)
            print("[MonitorWindow] 识别器初始化成功")
        except Exception as e:
            print(f"[MonitorWindow] 识别器初始化失败: {e}")
            QMessageBox.warning(self, "警告", f"识别器初始化失败: {e}\n部分功能将不可用")
    
    def init_ui(self):
        """初始化UI"""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setSpacing(10)
        
        # ==================== 第一行：摄像头选择 ====================
        cam_select_layout = QHBoxLayout()
        cam_select_layout.addWidget(QLabel("选择摄像头:"))
        self.cam_combo = QComboBox()
        self.cam_combo.addItem("摄像头 0")
        self.cam_combo.addItem("摄像头 1")
        self.cam_combo.addItem("摄像头 2")
        cam_select_layout.addWidget(self.cam_combo)
        cam_select_layout.addStretch()
        main_layout.addLayout(cam_select_layout)
        
        # ==================== 第二行：左侧视频 + 右侧结果 ====================
        content_layout = QHBoxLayout()
        
        # 左侧：摄像头显示
        left_layout = QVBoxLayout()
        self.camera_label = QLabel("摄像头画面未开启")
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.camera_label.setMinimumSize(640, 480)
        self.camera_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.camera_label.setStyleSheet("background-color: black; border: 2px solid #5B4D9D;")
        left_layout.addWidget(self.camera_label)
        
        # 左下：摄像头控制按钮
        cam_btn_layout = QHBoxLayout()
        self.btn_open_cam = QPushButton("📹 打开摄像头")
        self.btn_open_cam.setMinimumHeight(40)
        self.btn_open_cam.clicked.connect(self.open_camera)
        cam_btn_layout.addWidget(self.btn_open_cam)
        
        self.btn_capture = QPushButton("📸 手动识别一次")
        self.btn_capture.setMinimumHeight(40)
        self.btn_capture.setEnabled(False)
        self.btn_capture.clicked.connect(self.do_recognize)
        self.btn_capture.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold;")
        cam_btn_layout.addWidget(self.btn_capture)
        
        self.btn_close_cam = QPushButton("🛑 关闭摄像头")
        self.btn_close_cam.setMinimumHeight(40)
        self.btn_close_cam.setEnabled(False)
        self.btn_close_cam.clicked.connect(self.close_camera)
        cam_btn_layout.addWidget(self.btn_close_cam)
        self.btn_auto = QPushButton("⚙️ 自动入库: 开")
        self.btn_auto.setMinimumHeight(40)
        self.btn_auto.setCheckable(True)
        self.btn_auto.setChecked(True)
        self.btn_auto.clicked.connect(self.toggle_auto_mode)
        cam_btn_layout.addWidget(self.btn_auto)
        
        left_layout.addLayout(cam_btn_layout)
        
        # 右侧：识别结果区
        right_layout = QVBoxLayout()
        
        # 右上：裁剪的车牌
        result_title = QLabel("识别结果")
        result_title_font = result_title.font()
        result_title_font.setPointSize(16)
        result_title_font.setBold(True)
        result_title.setFont(result_title_font)
        right_layout.addWidget(result_title)
        
        self.plate_crop_label = QLabel("车牌裁剪区")
        self.plate_crop_label.setAlignment(Qt.AlignCenter)
        self.plate_crop_label.setMinimumSize(300, 100)
        self.plate_crop_label.setStyleSheet("background-color: #f0f0f0; border: 1px solid #ccc;")
        right_layout.addWidget(self.plate_crop_label)
        
        # 识别结果文字显示
        self.result_text_label = QLabel("识别结果: 待识别")
        result_font = self.result_text_label.font()
        result_font.setPointSize(18)
        result_font.setBold(True)
        self.result_text_label.setFont(result_font)
        self.result_text_label.setStyleSheet("color: #4CAF50;")
        right_layout.addWidget(self.result_text_label)
        
        # 字符显示（动态生成）
        self.char_layout = QGridLayout()
        self.char_layout.setSpacing(5)
        self.char_labels = []
        right_layout.addLayout(self.char_layout)
        
        # 状态信息
        self.status_label = QLabel("状态: 等待识别")
        self.status_label.setStyleSheet("color: #666; font-size: 10px;")
        right_layout.addWidget(self.status_label)
        
        # 确认按钮
        self.btn_confirm = QPushButton("✅ 手动保存")
        self.btn_confirm.setMinimumHeight(40)
        self.btn_confirm.setEnabled(False)
        self.btn_confirm.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        self.btn_confirm.clicked.connect(self.save_to_database)
        right_layout.addWidget(self.btn_confirm)
        
        # 添加伸缩空间
        right_layout.addStretch()
        
        # 组合左右
        content_layout.addLayout(left_layout, 2)
        content_layout.addLayout(right_layout, 1)
        main_layout.addLayout(content_layout)
    
    def open_camera(self):
        """打开摄像头"""
        camera_index = self.cam_combo.currentIndex()
        if self.cap.open(camera_index):
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.timer.start(30)
            self.is_recording = True
            self.btn_open_cam.setEnabled(False)
            self.btn_close_cam.setEnabled(True)
            self.btn_capture.setEnabled(not self.auto_mode)
            self.camera_label.setText("摄像头已启动")
            self.status_label.setText("状态: 摄像头运行中...")
        else:
            QMessageBox.warning(self, "错误", f"无法打开摄像头 {camera_index}")
    
    def close_camera(self):
        """关闭摄像头"""
        self.timer.stop()
        self.cap.release()
        self.is_recording = False
        self._last_plate_candidate = None
        self._plate_start_ts = 0.0
        self.camera_label.clear()
        self.camera_label.setText("摄像头画面未开启")
        self.btn_open_cam.setEnabled(True)
        self.btn_close_cam.setEnabled(False)
        self.btn_capture.setEnabled(False)
        self.btn_confirm.setEnabled(False)
        self.status_label.setText("状态: 摄像头已关闭")
    
    def show_frame(self):
        """显示视频帧"""
        ret, frame = self.cap.read()
        if ret:
            self.current_frame = frame
            self._display_image_on_label(frame, self.camera_label)
            now = time.time()
            if self.auto_mode and self.recognizer and (now - self._last_rec_ts) >= (self.rec_interval_ms / 1000.0):
                self._last_rec_ts = now
                try:
                    result_text, frame_with_box, plate_crop, char_imgs = self.recognizer.process_frame(self.current_frame)
                    if result_text and plate_crop is not None and result_text not in ("Err:CNN", "Err:NoModel", "NoChars"):
                        self.last_plate = result_text
                        self.last_frame_with_box = frame_with_box
                        self.last_plate_crop = plate_crop
                        self.last_char_imgs = char_imgs
                        self._display_image_on_label(frame_with_box, self.camera_label)
                        self._display_image_on_label(plate_crop, self.plate_crop_label)
                        self.result_text_label.setText(f"识别结果: {result_text}")
                        self.btn_confirm.setEnabled(False)
                        if self._last_plate_candidate == result_text:
                            elapsed = now - self._plate_start_ts
                        else:
                            self._last_plate_candidate = result_text
                            self._plate_start_ts = now
                            elapsed = 0.0
                        self.status_label.setText(f"状态: 自动识别 {result_text} 稳定 {elapsed:.1f}/{self.auto_confirm_secs}s")
                        if elapsed >= self.auto_confirm_secs:
                            self._auto_save()
                            self._last_plate_candidate = None
                            self._plate_start_ts = 0.0
                    else:
                        self.btn_confirm.setEnabled(False)
                except Exception as e:
                    print(f"[Monitor] 自动识别出错: {e}")
    
    def _display_image_on_label(self, img, label_widget):
        """将OpenCV图像显示在QLabel上"""
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        h, w, c = img_rgb.shape
        qimg = QImage(img_rgb.data, w, h, w * c, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg)
        scaled_pixmap = pixmap.scaled(label_widget.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        label_widget.setPixmap(scaled_pixmap)
    
    def toggle_auto_mode(self):
        self.auto_mode = self.btn_auto.isChecked()
        self.btn_auto.setText("⚙️ 自动入库: 开" if self.auto_mode else "⚙️ 自动入库: 关")
        self.btn_capture.setEnabled(not self.auto_mode and self.is_recording)
        self.btn_confirm.setEnabled((self.last_plate is not None) and (not self.auto_mode))
    
    # ==================== 核心步骤1：识别 ====================
    
    def do_recognize(self):
        """拍照并识别"""
        if self.current_frame is None:
            QMessageBox.warning(self, "提示", "请先开启摄像头")
            return
        
        if self.recognizer is None:
            QMessageBox.warning(self, "错误", "识别器未初始化")
            return
        
        # 暂停摄像头
        self.timer.stop()
        self.status_label.setText("状态: 正在识别...")
        self.update()
        
        try:
            # 调用识别器
            result_text, frame_with_box, plate_crop, char_imgs = self.recognizer.process_frame(
                self.current_frame
            )
            
            if result_text and plate_crop is not None:
                # 识别成功
                self.last_plate = result_text
                self.last_frame_with_box = frame_with_box
                self.last_plate_crop = plate_crop
                self.last_char_imgs = char_imgs
                
                # 显示带红框的大图
                self._display_image_on_label(frame_with_box, self.camera_label)
                
                # 显示裁剪的车牌
                self._display_image_on_label(plate_crop, self.plate_crop_label)
                
                # 显示文字结果
                self.result_text_label.setText(f"识别结果: {result_text}")
                self.result_text_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
                
                # 显示每个字符
                self._update_char_display(result_text, char_imgs)
                
                # 启用确认按钮
                self.btn_confirm.setEnabled(True)
                self.status_label.setText(f"状态: 识别成功 - {result_text}")
                
                QMessageBox.information(
                    self, "识别成功",
                    f"车牌号: {result_text}\n\n请核对无误后，点击'确认并保存到数据库'按钮"
                )
            else:
                # 识别失败
                self.result_text_label.setText("识别结果: 未检测到车牌")
                self.result_text_label.setStyleSheet("color: #F44336;")
                self.btn_confirm.setEnabled(False)
                self.status_label.setText("状态: 未识别到车牌，请重新拍照")
                
                # 恢复摄像头
                self.timer.start(30)
                
                QMessageBox.warning(self, "识别失败", "未检测到车牌，请确保A4纸清晰可见，重新拍照")
        
        except Exception as e:
            print(f"[Monitor] 识别出错: {e}")
            QMessageBox.critical(self, "错误", f"识别过程出错: {e}")
            self.status_label.setText(f"状态: 识别出错 - {str(e)}")
            self.timer.start(30)
    
    def _update_char_display(self, result_text: str, char_imgs: list = None):
        """更新字符显示 (动态重建)"""
        # 1. 清除旧控件
        for i in reversed(range(self.char_layout.count())): 
            widget = self.char_layout.itemAt(i).widget()
            if widget is not None:
                widget.deleteLater()
        self.char_labels = []

        # 2. 根据结果数量创建新控件
        count = len(result_text)
        if count == 0:
            return

        for i in range(count):
            lbl = QLabel()
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFixedSize(50, 80)  # 固定大小，防止被拉伸过大
            lbl.setScaledContents(True) # 允许内容自适应
            
            # 如果有字符图片，优先显示图片
            if char_imgs and i < len(char_imgs):
                self._display_image_on_label(char_imgs[i], lbl)
                lbl.setStyleSheet("border: 2px solid #4CAF50; background-color: #f0f0f0;")
                lbl.setToolTip(f"识别字符: {result_text[i]}")
            else:
                # 只有文字的情况
                lbl.setText(result_text[i])
                lbl.setStyleSheet("""
                    background-color: #C8E6C9; 
                    color: black; 
                    padding: 10px; 
                    font-size: 20px; 
                    font-weight: bold; 
                    border: 2px solid #4CAF50;
                """)
            
            self.char_layout.addWidget(lbl, 0, i)
            self.char_labels.append(lbl)
    
    # ==================== 核心步骤2：保存到数据库 + JSON ====================
    
    def save_to_database(self):
        """确认并保存到数据库"""
        if not self.last_plate:
            QMessageBox.warning(self, "错误", "没有识别结果，请先拍照识别")
            return
        
        try:
            plate = self.last_plate
            
            # 调用数据库处理函数
            action, info = self.db.handle_vehicle(plate)
            
            # 显示结果
            if action == "IN":
                msg = (f"✅ 车辆入库成功！\n\n"
                       f"车牌号: {plate}\n"
                       f"入库时间: {info['entry_time']}\n\n"
                       f"JSON备份已保存至: data/records/")
                QMessageBox.information(self, "入库成功", msg)
            else:  # OUT
                msg = (f"✅ 车辆出库成功！\n\n"
                       f"车牌号: {plate}\n"
                       f"入库时间: {info['entry_time']}\n"
                       f"出库时间: {info['exit_time']}\n"
                       f"停车时长: {info['duration']}\n"
                       f"应缴费用: ¥{info['cost']:.2f}\n\n"
                       f"JSON备份已保存至: data/records/")
                QMessageBox.information(self, "出库成功", msg)
            
            # 刷新UI
            self._reset_ui()
            
            # 回调刷新其他窗口
            if self.refresh_callback:
                self.refresh_callback()
            
            # 重新启动摄像头
            self.timer.start(30)
        
        except Exception as e:
            print(f"[Monitor] 数据库保存出错: {e}")
            QMessageBox.critical(self, "错误", f"保存失败: {e}")
    
    def _auto_save(self):
        if not self.last_plate:
            return
        try:
            plate = self.last_plate
            action, info = self.db.handle_vehicle(plate)
            self._reset_ui()
            if self.refresh_callback:
                self.refresh_callback()
            self.status_label.setText(f"状态: 自动{'入库' if action == 'IN' else '出库'}完成 {plate}")
        except Exception as e:
            print(f"[Monitor] 自动保存出错: {e}")
    
    def _reset_ui(self):
        """重置UI状态"""
        self.last_plate = None
        self.last_frame_with_box = None
        self.last_plate_crop = None
        self.last_char_imgs = []
        
        self.result_text_label.setText("识别结果: 待识别")
        self.result_text_label.setStyleSheet("color: #999;")
        self.plate_crop_label.clear()
        self.plate_crop_label.setText("车牌裁剪区")
        self.btn_confirm.setEnabled(False)
        self.status_label.setText("状态: 等待下一辆...")
        
        # 清除字符显示
        for i in reversed(range(self.char_layout.count())): 
            widget = self.char_layout.itemAt(i).widget()
            if widget is not None:
                widget.deleteLater()
        self.char_labels = []

