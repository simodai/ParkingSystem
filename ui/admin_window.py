from PyQt5.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QLabel, QMessageBox, QDialog, QFormLayout, QLineEdit
from PyQt5.QtCore import Qt

from database.db import DatabaseClient
from ui.monitor_window import MonitorWindow
from utils.excel_export import export_to_excel


class AdminWindow(QMainWindow):
	"""管理员主窗口"""
	
	def __init__(self):
		super().__init__()
		self.setWindowTitle("汽车系统管理界面")
		self.resize(1200, 800)
		self.db = DatabaseClient()
		self.monitor_window = None  # 监控窗口实例
		self.init_ui()
	
	def init_ui(self):
		"""初始化 UI"""
		central_widget = QWidget()
		self.setCentralWidget(central_widget)
		main_layout = QHBoxLayout(central_widget)
		
		# 左侧侧边栏
		sidebar = QVBoxLayout()
		sidebar.setSpacing(20)
		sidebar.setAlignment(Qt.AlignTop)
		
		# 侧边栏标题
		sidebar_title = QLabel("功能菜单")
		sidebar_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #4A90E2;")
		sidebar.addWidget(sidebar_title)
		
		# 启动识别系统按钮
		self.btn_monitor = QPushButton("📷 启动识别系统")
		self.btn_monitor.setMinimumHeight(50)
		self.btn_monitor.clicked.connect(self.open_monitor)
		sidebar.addWidget(self.btn_monitor)
		
		# 刷新数据按钮
		self.btn_refresh = QPushButton("🔄 刷新数据")
		self.btn_refresh.setMinimumHeight(50)
		self.btn_refresh.clicked.connect(self.load_data)
		sidebar.addWidget(self.btn_refresh)
		
		# 导出月报表按钮
		self.btn_report = QPushButton("📊 导出月报表")
		self.btn_report.setMinimumHeight(50)
		self.btn_report.clicked.connect(self.export_report)
		sidebar.addWidget(self.btn_report)
		
		# 用户管理按钮
		self.btn_users = QPushButton("👥 用户管理")
		self.btn_users.setMinimumHeight(50)
		self.btn_users.clicked.connect(self.manage_users)
		sidebar.addWidget(self.btn_users)

		self.btn_vehicles = QPushButton("🚗 车辆管理")
		self.btn_vehicles.setMinimumHeight(50)
		self.btn_vehicles.clicked.connect(self.manage_vehicles)
		sidebar.addWidget(self.btn_vehicles)
		
		# 弹性间距
		sidebar.addStretch()
		
		# 退出系统按钮
		self.btn_exit = QPushButton("🚪 退出系统")
		self.btn_exit.setMinimumHeight(50)
		self.btn_exit.setStyleSheet("background-color: #D0021B;")
		self.btn_exit.clicked.connect(self.close)
		sidebar.addWidget(self.btn_exit)
		
		# 右侧内容区域
		content_layout = QVBoxLayout()
		
		# 表头
		header_label = QLabel("当前停车场车辆信息")
		header_label.setStyleSheet("font-size: 22px; border-bottom: 2px solid #4A90E2; padding-bottom: 10px;")
		content_layout.addWidget(header_label)
		
		# 表格
		self.table = QTableWidget()
		self.table.setColumnCount(5)
		self.table.setHorizontalHeaderLabels(["车牌号", "入库时间", "停车时长", "出库时间", "应缴费用"])
		self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
		content_layout.addWidget(self.table)
		
		# 加入布局
		main_layout.addLayout(sidebar, 1)
		main_layout.addLayout(content_layout, 4)
		
		# 初始加载数据
		self.load_data()
	
	def open_monitor(self):
		"""打开监控窗口"""
		if self.monitor_window is None or not self.monitor_window.isVisible():
			self.monitor_window = MonitorWindow(self.db, self.load_data)
			self.monitor_window.show()
		else:
			self.monitor_window.raise_()
			self.monitor_window.activateWindow()
	
	def load_data(self):
		"""加载表格数据"""
		records = self.db.get_all_records()
		self.table.setRowCount(0)
		
		if records:
			for row, data in enumerate(records):
				self.table.insertRow(row)
				self.table.setItem(row, 0, QTableWidgetItem(str(data['plate'])))
				self.table.setItem(row, 1, QTableWidgetItem(str(data['entry_time'])))
				duration = str(data['duration']) if data['duration'] else "进行中"
				self.table.setItem(row, 2, QTableWidgetItem(duration))
				exit_time = str(data['exit_time']) if data['exit_time'] else "-"
				self.table.setItem(row, 3, QTableWidgetItem(exit_time))
				cost = f"{data['cost']:.1f} 元" if data['cost'] else "-"
				self.table.setItem(row, 4, QTableWidgetItem(cost))
	
	def export_report(self):
		stats = self.db.get_statistics()
		month_report = self.db.get_monthly_report()
		filepath = export_to_excel(month_report['records'], month=month_report['month'])
		if filepath:
			QMessageBox.information(self, "导出成功", f"已生成月报表:\n{filepath}\n\n本月车辆数: {month_report['total_vehicles']}\n本月总收入: ¥{month_report['total_cost']:.2f}")
		else:
			QMessageBox.warning(self, "导出失败", "无可导出的记录或导出异常")
	
	def manage_users(self):
		dlg = UsersManageDialog(self.db, self)
		dlg.exec_()

	def manage_vehicles(self):
		dlg = VehiclesManageDialog(self.db, self)
		dlg.exec_()

class UsersManageDialog(QDialog):
	def __init__(self, db: DatabaseClient, parent=None):
		super().__init__(parent)
		self.db = db
		self.setWindowTitle("用户管理")
		self.resize(600, 400)
		layout = QVBoxLayout(self)
		self.table = QTableWidget()
		self.table.setColumnCount(3)
		self.table.setHorizontalHeaderLabels(["用户名", "姓名", "角色"])
		self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
		layout.addWidget(self.table)
		btns = QHBoxLayout()
		btn_add = QPushButton("添加")
		btn_edit = QPushButton("修改")
		btn_del = QPushButton("删除")
		btn_add.clicked.connect(self.add_user)
		btn_edit.clicked.connect(self.edit_user)
		btn_del.clicked.connect(self.delete_user)
		btns.addWidget(btn_add)
		btns.addWidget(btn_edit)
		btns.addWidget(btn_del)
		layout.addLayout(btns)
		self.load_users()

	def load_users(self):
		users = self.db.get_users()
		self.table.setRowCount(0)
		for i, u in enumerate(users):
			self.table.insertRow(i)
			self.table.setItem(i, 0, QTableWidgetItem(u.get("username", "")))
			self.table.setItem(i, 1, QTableWidgetItem(u.get("name", "")))
			self.table.setItem(i, 2, QTableWidgetItem(u.get("role", "")))

	def add_user(self):
		form = QDialog(self)
		form.setWindowTitle("添加用户")
		fl = QFormLayout(form)
		le_user = QLineEdit()
		le_name = QLineEdit()
		le_pwd = QLineEdit(); le_pwd.setEchoMode(QLineEdit.Password)
		fl.addRow("用户名", le_user)
		fl.addRow("姓名", le_name)
		fl.addRow("密码", le_pwd)
		btn_ok = QPushButton("确定")
		btn_cancel = QPushButton("取消")
		btn_ok.clicked.connect(form.accept)
		btn_cancel.clicked.connect(form.reject)
		b = QHBoxLayout(); b.addWidget(btn_ok); b.addWidget(btn_cancel); fl.addRow(b)
		if form.exec_() == QDialog.Accepted:
			ok = self.db.add_user(le_user.text().strip(), le_pwd.text(), le_name.text().strip(), "user")
			if ok:
				self.load_users()
			else:
				QMessageBox.warning(self, "失败", "用户已存在或保存失败")

	def edit_user(self):
		row = self.table.currentRow()
		if row < 0:
			QMessageBox.warning(self, "提示", "请选择要修改的用户")
			return
		username = self.table.item(row, 0).text()
		form = QDialog(self)
		form.setWindowTitle("修改用户")
		fl = QFormLayout(form)
		le_name = QLineEdit(self.table.item(row, 1).text())
		le_pwd = QLineEdit(); le_pwd.setEchoMode(QLineEdit.Password)
		fl.addRow("姓名", le_name)
		fl.addRow("新密码(可选)", le_pwd)
		btn_ok = QPushButton("确定")
		btn_cancel = QPushButton("取消")
		btn_ok.clicked.connect(form.accept)
		btn_cancel.clicked.connect(form.reject)
		b = QHBoxLayout(); b.addWidget(btn_ok); b.addWidget(btn_cancel); fl.addRow(b)
		if form.exec_() == QDialog.Accepted:
			pwd = le_pwd.text() if le_pwd.text() else None
			ok = self.db.update_user(username, password=pwd, name=le_name.text().strip())
			if ok:
				self.load_users()
			else:
				QMessageBox.warning(self, "失败", "修改失败")

	def delete_user(self):
		row = self.table.currentRow()
		if row < 0:
			QMessageBox.warning(self, "提示", "请选择要删除的用户")
			return
		username = self.table.item(row, 0).text()
		if QMessageBox.question(self, "确认", f"删除用户 {username} ?") == QMessageBox.Yes:
			ok = self.db.delete_user(username)
			if ok:
				self.load_users()
			else:
				QMessageBox.warning(self, "失败", "删除失败")

class VehiclesManageDialog(QDialog):
	def __init__(self, db: DatabaseClient, parent=None):
		super().__init__(parent)
		self.db = db
		self.setWindowTitle("车辆管理")
		self.resize(600, 400)
		layout = QVBoxLayout(self)
		self.table = QTableWidget()
		self.table.setColumnCount(2)
		self.table.setHorizontalHeaderLabels(["车牌号", "所有者"])
		self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
		layout.addWidget(self.table)
		btns = QHBoxLayout()
		btn_add = QPushButton("添加")
		btn_edit = QPushButton("修改")
		btn_del = QPushButton("删除")
		btn_add.clicked.connect(self.add_vehicle)
		btn_edit.clicked.connect(self.edit_vehicle)
		btn_del.clicked.connect(self.delete_vehicle)
		btns.addWidget(btn_add)
		btns.addWidget(btn_edit)
		btns.addWidget(btn_del)
		layout.addLayout(btns)
		self.load_vehicles()

	def load_vehicles(self):
		vehicles = self.db.get_vehicles()
		self.table.setRowCount(0)
		for i, (plate, info) in enumerate(vehicles.items()):
			self.table.insertRow(i)
			self.table.setItem(i, 0, QTableWidgetItem(plate))
			self.table.setItem(i, 1, QTableWidgetItem(info.get("owner", "")))

	def add_vehicle(self):
		form = QDialog(self)
		form.setWindowTitle("添加车辆")
		fl = QFormLayout(form)
		le_plate = QLineEdit()
		le_owner = QLineEdit()
		fl.addRow("车牌号", le_plate)
		fl.addRow("所有者", le_owner)
		btn_ok = QPushButton("确定")
		btn_cancel = QPushButton("取消")
		btn_ok.clicked.connect(form.accept)
		btn_cancel.clicked.connect(form.reject)
		b = QHBoxLayout(); b.addWidget(btn_ok); b.addWidget(btn_cancel); fl.addRow(b)
		if form.exec_() == QDialog.Accepted:
			ok = self.db.add_vehicle(le_plate.text().strip(), le_owner.text().strip())
			if ok:
				self.load_vehicles()
			else:
				QMessageBox.warning(self, "失败", "车辆已存在或保存失败")

	def edit_vehicle(self):
		row = self.table.currentRow()
		if row < 0:
			QMessageBox.warning(self, "提示", "请选择要修改的车辆")
			return
		plate = self.table.item(row, 0).text()
		form = QDialog(self)
		form.setWindowTitle("修改车辆")
		fl = QFormLayout(form)
		le_owner = QLineEdit(self.table.item(row, 1).text())
		fl.addRow("所有者", le_owner)
		btn_ok = QPushButton("确定")
		btn_cancel = QPushButton("取消")
		btn_ok.clicked.connect(form.accept)
		btn_cancel.clicked.connect(form.reject)
		b = QHBoxLayout(); b.addWidget(btn_ok); b.addWidget(btn_cancel); fl.addRow(b)
		if form.exec_() == QDialog.Accepted:
			ok = self.db.update_vehicle(plate, owner=le_owner.text().strip())
			if ok:
				self.load_vehicles()
			else:
				QMessageBox.warning(self, "失败", "修改失败")

	def delete_vehicle(self):
		row = self.table.currentRow()
		if row < 0:
			QMessageBox.warning(self, "提示", "请选择要删除的车辆")
			return
		plate = self.table.item(row, 0).text()
		if QMessageBox.question(self, "确认", f"删除车辆 {plate} ?") == QMessageBox.Yes:
			ok = self.db.delete_vehicle(plate)
			if ok:
				self.load_vehicles()
			else:
				QMessageBox.warning(self, "失败", "删除失败")

