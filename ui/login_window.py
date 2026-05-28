from PyQt5.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox, QHBoxLayout, QWidget
from PyQt5.QtCore import Qt
import os

from database.db import DatabaseClient


class LoginWindow(QDialog):
	"""登录窗口"""
	
	def __init__(self):
		super().__init__()
		self.setWindowTitle("系统登录 - 停车场管理")
		self.setFixedSize(400, 300)
		self.setObjectName("LoginDialog")
		self.db = DatabaseClient()
		self.user_info = None  # 用于保存登录成功后的用户信息
		self.fail_count = 0
		self.init_ui()
 
	def init_ui(self):
		"""初始化 UI"""
		layout = QVBoxLayout()
		layout.setContentsMargins(30, 30, 30, 30)
		layout.setSpacing(20)
		
		base_dir = os.path.dirname(os.path.abspath(__file__))
		img_path = os.path.join(base_dir, "001.png").replace("\\", "/")
		if os.path.exists(img_path):
			self.setStyleSheet(f"#LoginDialog {{ border-image: url('{img_path}') 0 0 0 0 stretch stretch; }}")
		
		panel = QWidget()
		panel.setObjectName("LoginPanel")
		panel.setStyleSheet(
			"""
			QWidget#LoginPanel { 
				background-color: rgba(255,255,255,180); 
				border-radius: 10px; 
			}
			QWidget#LoginPanel QPushButton {
				background-color: #5B4D9D;
				color: white;
				border: 1px solid #7F73D2;
				border-radius: 8px;
				padding: 8px 16px;
				font-weight: bold;
				font-size: 16px;
			}
			QWidget#LoginPanel QPushButton:hover {
				background-color: #4A90E2;
				border: 1px solid #FFFFFF;
			}
			QWidget#LoginPanel QPushButton:pressed {
				background-color: #3A3275;
			}
			QWidget#LoginPanel QLineEdit {
				background-color: #FFFFFF;
				color: #333333;
				border: 2px solid #5B4D9D;
				border-radius: 6px;
				padding: 6px;
				font-size: 16px;
			}
			"""
		)
		panel_layout = QVBoxLayout(panel)
		panel_layout.setContentsMargins(20, 20, 20, 20)
		panel_layout.setSpacing(12)
		
		# 标题
		title = QLabel("欢迎登录")
		title.setAlignment(Qt.AlignCenter)
		title.setStyleSheet("font-size: 26px; font-weight: bold; color: #4A90E2;")
		panel_layout.addWidget(title)
		
		# 用户名输入
		self.user_input = QLineEdit()
		self.user_input.setPlaceholderText("请输入用户名")
		panel_layout.addWidget(self.user_input)
		
		# 密码输入
		self.pwd_input = QLineEdit()
		self.pwd_input.setPlaceholderText("请输入密码")
		self.pwd_input.setEchoMode(QLineEdit.Password)
		panel_layout.addWidget(self.pwd_input)
		
		# 按钮区域
		btn_layout = QHBoxLayout()
		self.btn_login = QPushButton("登录")
		self.btn_cancel = QPushButton("退出")
		btn_layout.addWidget(self.btn_login)
		btn_layout.addWidget(self.btn_cancel)
		panel_layout.addLayout(btn_layout)
		
		layout.addWidget(panel)
		
		self.setLayout(layout)
		
		# 绑定事件
		self.btn_login.clicked.connect(self.handle_login)
		self.btn_cancel.clicked.connect(self.reject)
	
	def handle_login(self):
		"""处理登录"""
		username = self.user_input.text().strip()
		password = self.pwd_input.text()
		
		if not username or not password:
			QMessageBox.warning(self, "错误", "用户名和密码不能为空")
			return
		
		# 调用数据库验证
		user_info = self.db.login(username, password)
		
		if user_info:
			self.user_info = user_info
			self.accept()  # 关闭登录窗口，返回 Accepted
		else:
			self.fail_count += 1
			if self.fail_count >= 3:
				QMessageBox.critical(self, "错误", "登录失败超过3次，系统即将退出")
				self.reject()
			else:
				QMessageBox.warning(self, "错误", "用户名或密码错误")
