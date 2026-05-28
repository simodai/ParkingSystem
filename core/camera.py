import cv2
from PyQt5.QtCore import QTimer, QObject, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap, Qt

class CameraManager(QObject):
    """摄像头管理类"""
    frame_received = pyqtSignal(object)  # 信号：收到新帧 (numpy array)

    def __init__(self, camera_id=0):
        super().__init__()
        self.camera_id = camera_id
        self.cap = cv2.VideoCapture()
        self.timer = QTimer()
        self.timer.timeout.connect(self._read_frame)
        self.is_open = False

    def open(self, width=640, height=480):
        """打开摄像头"""
        if self.cap.open(self.camera_id):
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self.timer.start(30)  # 30ms 刷新一次 (~33 FPS)
            self.is_open = True
            return True
        return False

    def close(self):
        """关闭摄像头"""
        self.timer.stop()
        if self.cap.isOpened():
            self.cap.release()
        self.is_open = False

    def _read_frame(self):
        """读取一帧"""
        if self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                self.frame_received.emit(frame)

    @staticmethod
    def frame_to_pixmap(frame, target_size=None):
        """将 OpenCV 帧转换为 QPixmap"""
        if frame is None:
            return QPixmap()
            
        img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, c = img_rgb.shape
        qimg = QImage(img_rgb.data, w, h, w * c, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg)
        
        if target_size:
            pixmap = pixmap.scaled(target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            
        return pixmap
