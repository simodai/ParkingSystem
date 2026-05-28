import sys
import os
from PyQt5.QtWidgets import QApplication, QDialog

from ui.login_window import LoginWindow
from ui.admin_window import AdminWindow
from ui.user_window import UserWindow

def load_qss(app, rel_path):
	"""加载 QSS 样式表"""
	base_dir = os.path.dirname(os.path.abspath(__file__))
	qss_path = os.path.join(base_dir, rel_path)
	if os.path.exists(qss_path):
		with open(qss_path, "r", encoding="utf-8") as f:
			app.setStyleSheet(f.read())
	else:
		# 如果没有样式表，应用基础样式
		app.setStyleSheet("QWidget { font-family: 'Microsoft YaHei'; }")


if __name__ == "__main__":
	app = QApplication(sys.argv)
	
	# 加载全局样式表
	load_qss(app, "utils/style.qss")
	
	# 启动登录窗口
	login_window = LoginWindow()
	
	# 只有登录成功才会继续
	if login_window.exec_() == QDialog.Accepted:
		# 根据用户角色跳转到对应窗口
		user_info = login_window.user_info
		
		if user_info['role'] == 'admin':
			main_window = AdminWindow()
		else:
			main_window = UserWindow(user_info['username'])
		
		main_window.show()
		sys.exit(app.exec_())
	else:
		# 用户点击取消或关闭，直接退出
		sys.exit(0)
