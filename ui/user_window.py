from PyQt5.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QLabel, QMessageBox, QLineEdit, QDateTimeEdit
from PyQt5.QtCore import Qt, QDateTime
from datetime import datetime

from database.db import DatabaseClient


class UserWindow(QMainWindow):
	"""普通用户窗口"""
	
	def __init__(self, username: str):
		super().__init__()
		self.setWindowTitle(f"停车场系统 - 用户: {username}")
		self.resize(1000, 600)
		self.username = username
		self.db = DatabaseClient()
		self.init_ui()
	
	def init_ui(self):
		"""初始化 UI"""
		central_widget = QWidget()
		self.setCentralWidget(central_widget)
		main_layout = QVBoxLayout(central_widget)
		
		# 欢迎信息
		welcome_layout = QHBoxLayout()
		welcome_label = QLabel(f"欢迎，{self.username}！")
		welcome_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #4A90E2;")
		welcome_layout.addWidget(welcome_label)
		welcome_layout.addStretch()
		
		# 退出按钮
		btn_exit = QPushButton("退出登录")
		btn_exit.clicked.connect(self.close)
		welcome_layout.addWidget(btn_exit)
		
		main_layout.addLayout(welcome_layout)
		
		# 表头
		header_label = QLabel("我的停车记录")
		header_label.setStyleSheet("font-size: 20px; border-bottom: 2px solid #4A90E2; padding-bottom: 10px;")
		main_layout.addWidget(header_label)
		
		# 查询条件
		filter_layout = QHBoxLayout()
		self.le_plate = QLineEdit(); self.le_plate.setPlaceholderText("车牌号")
		self.dt_start = QDateTimeEdit(QDateTime.currentDateTime()); self.dt_start.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
		self.dt_end = QDateTimeEdit(QDateTime.currentDateTime()); self.dt_end.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
		btn_query = QPushButton("查询")
		btn_query.clicked.connect(self.load_records)
		filter_layout.addWidget(QLabel("车牌:"))
		filter_layout.addWidget(self.le_plate)
		filter_layout.addWidget(QLabel("开始:"))
		filter_layout.addWidget(self.dt_start)
		filter_layout.addWidget(QLabel("结束:"))
		filter_layout.addWidget(self.dt_end)
		filter_layout.addWidget(btn_query)
		main_layout.addLayout(filter_layout)

		# 表格
		self.table = QTableWidget()
		self.table.setColumnCount(5)
		self.table.setHorizontalHeaderLabels(["车牌号", "入库时间", "停车时长", "出库时间", "应缴费用"])
		self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
		main_layout.addWidget(self.table)
		
		# 功能按钮
		btn_layout = QHBoxLayout()
		
		btn_refresh = QPushButton("🔄 刷新")
		btn_refresh.clicked.connect(self.reset_filters)
		btn_layout.addWidget(btn_refresh)
		
		btn_stats = QPushButton("📊 统计信息")
		btn_stats.clicked.connect(self.show_statistics)
		btn_layout.addWidget(btn_stats)
		
		btn_layout.addStretch()
		
		main_layout.addLayout(btn_layout)
		
		# 初始加载数据
		self.load_records()

	def reset_filters(self):
		self.le_plate.clear()
		self.dt_start.setDateTime(QDateTime.currentDateTime())
		self.dt_end.setDateTime(QDateTime.currentDateTime())
		self.load_records()
	
	def load_records(self):
		"""加载停车记录"""
		records = self.db.get_all_records()
		plate = self.le_plate.text().strip()
		start_str = self.dt_start.dateTime().toString("yyyy-MM-dd HH:mm:ss")
		end_str = self.dt_end.dateTime().toString("yyyy-MM-dd HH:mm:ss")
		try:
			start_dt = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
		except Exception:
			start_dt = None
		try:
			end_dt = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
		except Exception:
			end_dt = None
		filtered = []
		for r in records:
			ok_plate = True if not plate else (r.get('plate') == plate)
			et = r.get('entry_time')
			xt = r.get('exit_time') if r.get('exit_time') else et
			ok_time = True
			try:
				et_dt = datetime.strptime(et, "%Y-%m-%d %H:%M:%S") if isinstance(et, str) else et
			except Exception:
				et_dt = None
			try:
				xt_dt = datetime.strptime(xt, "%Y-%m-%d %H:%M:%S") if isinstance(xt, str) else xt
			except Exception:
				xt_dt = None
			if et_dt and start_dt:
				ok_time = ok_time and (et_dt >= start_dt)
			if xt_dt and end_dt:
				ok_time = ok_time and (xt_dt <= end_dt)
			if ok_plate and ok_time:
				filtered.append(r)
		records = filtered
		self.table.setRowCount(0)
		
		if records:
			for row, data in enumerate(records):
				self.table.insertRow(row)
				self.table.setItem(row, 0, QTableWidgetItem(data['plate']))
				try:
					et = data.get('entry_time')
					et_str = et.strftime("%Y-%m-%d %H:%M:%S") if isinstance(et, datetime) else str(et) if et is not None else "-"
				except Exception:
					et_str = "-"
				self.table.setItem(row, 1, QTableWidgetItem(et_str))
				duration = data['duration'] if data['duration'] else "进行中"
				self.table.setItem(row, 2, QTableWidgetItem(duration))
				try:
					xt = data.get('exit_time')
					xt_str = xt.strftime("%Y-%m-%d %H:%M:%S") if isinstance(xt, datetime) else str(xt) if xt else "-"
				except Exception:
					xt_str = "-"
				self.table.setItem(row, 3, QTableWidgetItem(xt_str))
				cost = f"{data['cost']:.1f} 元" if data['cost'] else "-"
				self.table.setItem(row, 4, QTableWidgetItem(cost))
	
	def show_statistics(self):
		"""显示统计信息"""
		stats = self.db.get_statistics()
		
		stats_text = f"""
停车场统计信息
====================
总车辆数: {stats['total_vehicles']}
当前停车: {stats['parked_count']}
已出库: {stats['exited_count']}
总收入: ¥{stats['total_cost']:.2f}
		"""
		
		QMessageBox.information(self, "统计信息", stats_text)
