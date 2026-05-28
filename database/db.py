"""
停车场数据库客户端 - 支持 MySQL + JSON 双重存储
当 MySQL 不可用时自动降级为纯 JSON 模式
"""
import json
import os
import config
from datetime import datetime
from core.billing import BillingSystem
from typing import Optional, Dict, List, Any, Tuple

# 尝试导入 pymysql
try:
    import pymysql
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False
    print("[DB] 提示: pymysql 未安装，系统将使用纯 JSON 模式")

# 定义费率 (元/小时)
HOURLY_RATE = 5.0


class DatabaseClient:
    """数据库客户端 - 自动降级支持"""
    
    def __init__(self, data_dir: str = None, mysql_config=None):
        """
        初始化数据库客户端
        
        Args:
            data_dir: JSON 数据存储目录
            mysql_config: MySQL 配置字典 (host, user, password, database, port)
        """
        if data_dir is None:
            data_dir = config.DATA_DIR
            
        self.data_dir = data_dir
        self.users_file = os.path.join(data_dir, "users.json")
        self.records_file = os.path.join(data_dir, "records.json")
        self.records_backup_dir = os.path.join(data_dir, "records")  # 备份目录
        self.vehicles_file = os.path.join(data_dir, "vehicles.json")
        
        # 创建目录
        os.makedirs(data_dir, exist_ok=True)
        os.makedirs(self.records_backup_dir, exist_ok=True)
        
        # MySQL 相关
        self.mysql_available = False
        self.conn = None
        cfg = mysql_config or getattr(config, 'DB_CONFIG', None) or {
            'host': 'localhost',
            'port': 3306,
            'user': 'root',
            'password': '',
            'database': 'parking_db',
            'charset': 'utf8mb4',
        }
        self.mysql_config = cfg
        
        # 尝试连接 MySQL
        if MYSQL_AVAILABLE:
            self._try_connect_mysql()
        
        # 初始化 JSON 文件
        self._init_files()
    
    def _try_connect_mysql(self):
        """尝试连接 MySQL；若数据库不存在则自动创建"""
        if not MYSQL_AVAILABLE:
            return False
        cfg = self.mysql_config
        try:
            self.conn = pymysql.connect(
                host=cfg['host'],
                user=cfg['user'],
                password=cfg['password'],
                database=cfg['database'],
                port=cfg['port'],
                charset=cfg.get('charset', 'utf8mb4'),
                autocommit=True,
                cursorclass=pymysql.cursors.DictCursor,
            )
        except Exception as e:
            msg = str(e)
            if 'Unknown database' in msg or 'does not exist' in msg:
                try:
                    tmp = pymysql.connect(
                        host=cfg['host'],
                        user=cfg['user'],
                        password=cfg['password'],
                        port=cfg['port'],
                        charset=cfg.get('charset', 'utf8mb4'),
                        autocommit=True,
                        cursorclass=pymysql.cursors.DictCursor,
                    )
                    with tmp.cursor() as cur:
                        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{cfg['database']}` DEFAULT CHARACTER SET {cfg.get('charset','utf8mb4')}")
                    tmp.close()
                    self.conn = pymysql.connect(
                        host=cfg['host'],
                        user=cfg['user'],
                        password=cfg['password'],
                        database=cfg['database'],
                        port=cfg['port'],
                        charset=cfg.get('charset', 'utf8mb4'),
                        autocommit=True,
                        cursorclass=pymysql.cursors.DictCursor,
                    )
                except Exception as ce:
                    print(f"[DB] 数据库创建失败: {ce}")
                    self.mysql_available = False
                    return False
            else:
                print(f"[DB] MySQL 连接失败: {e}，将使用纯 JSON 模式")
                self.mysql_available = False
                return False

        try:
            self._ensure_mysql_tables()
            self.mysql_available = True
            print("[DB] MySQL 连接成功")
            return True
        except Exception as e:
            print(f"[DB] MySQL 表初始化失败: {e}")
            self.mysql_available = False
            return False
    
    def _ensure_mysql_tables(self):
        """确保 MySQL 中存在必要的表"""
        if not self.mysql_available or not self.conn:
            return
        
        try:
            with self.conn.cursor() as cur:
                # 用户表
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(50) UNIQUE NOT NULL,
                        password VARCHAR(50) NOT NULL,
                        role VARCHAR(10) DEFAULT 'user',
                        name VARCHAR(50)
                    )
                """)
                # 插入默认用户
                cur.execute("INSERT IGNORE INTO users (username, password, role, name) VALUES (%s, %s, %s, %s)",
                           ("admin", "123", "admin", "管理员"))
                cur.execute("INSERT IGNORE INTO users (username, password, role, name) VALUES (%s, %s, %s, %s)",
                           ("user", "123", "user", "普通用户"))
                
                # 停车记录表
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS parking_records (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        plate VARCHAR(32) NOT NULL,
                        entry_time DATETIME NOT NULL,
                        exit_time DATETIME DEFAULT NULL,
                        duration VARCHAR(50),
                        cost FLOAT DEFAULT 0.0,
                        status VARCHAR(10) DEFAULT 'parked',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            print("[DB] MySQL 表初始化完成")
        except Exception as e:
            print(f"[DB] MySQL 表初始化失败: {e}")
    
    def _init_files(self):
        """初始化 JSON 文件"""
        # 初始化用户文件
        if not os.path.exists(self.users_file):
            default_users = {
                "admin": {
                    "password": "123",
                    "role": "admin",
                    "name": "管理员"
                },
                "user": {
                    "password": "123",
                    "role": "user",
                    "name": "普通用户"
                }
            }
            self._save_json(self.users_file, default_users)
        
        # 初始化记录文件
        if not os.path.exists(self.records_file):
            self._save_json(self.records_file, [])
        if not os.path.exists(self.vehicles_file):
            self._save_json(self.vehicles_file, {})
    
    def _load_json(self, file_path: str) -> Any:
        """加载JSON文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {} if file_path.endswith('users.json') else []
    
    def _save_json(self, file_path: str, data: Any):
        """保存JSON文件"""
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[DB] 保存 JSON 失败: {e}")
    
    # ==================== 用户认证 ====================
    
    def login(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """验证登录"""
        # 优先使用 MySQL
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    cur.execute("SELECT * FROM users WHERE username=%s AND password=%s",
                               (username, password))
                    result = cur.fetchone()
                    if result:
                        return {
                            'username': result['username'],
                            'role': result['role'],
                            'name': result['name']
                        }
            except Exception as e:
                print(f"[DB] MySQL 登录查询失败: {e}")
        
        # 降级：使用 JSON
        users = self._load_json(self.users_file)
        if username not in users:
            return None
        
        user = users[username]
        if user['password'] == password:
            return {
                'username': username,
                'role': user['role'],
                'name': user['name']
            }
        
        return None

    def get_users(self) -> List[Dict[str, Any]]:
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    cur.execute("SELECT username, role, name FROM users ORDER BY id ASC")
                    return cur.fetchall()
            except Exception:
                pass
        users = self._load_json(self.users_file)
        return [{"username": u, "role": info.get("role", "user"), "name": info.get("name", ""), "password": info.get("password", "")} for u, info in users.items()]

    def add_user(self, username: str, password: str, name: str = "", role: str = "user") -> bool:
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    cur.execute("INSERT INTO users (username, password, role, name) VALUES (%s, %s, %s, %s)", (username, password, role, name))
                    return True
            except Exception:
                pass
        users = self._load_json(self.users_file)
        if username in users:
            return False
        users[username] = {"password": password, "role": role, "name": name}
        self._save_json(self.users_file, users)
        return True

    def update_user(self, username: str, password: Optional[str] = None, name: Optional[str] = None, role: Optional[str] = None) -> bool:
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    if password is not None:
                        cur.execute("UPDATE users SET password=%s WHERE username=%s", (password, username))
                    if name is not None:
                        cur.execute("UPDATE users SET name=%s WHERE username=%s", (name, username))
                    if role is not None:
                        cur.execute("UPDATE users SET role=%s WHERE username=%s", (role, username))
                    return True
            except Exception:
                pass
        users = self._load_json(self.users_file)
        if username not in users:
            return False
        if password is not None:
            users[username]["password"] = password
        if name is not None:
            users[username]["name"] = name
        if role is not None:
            users[username]["role"] = role
        self._save_json(self.users_file, users)
        return True

    def delete_user(self, username: str) -> bool:
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    cur.execute("DELETE FROM users WHERE username=%s", (username,))
                    return True
            except Exception:
                pass
        users = self._load_json(self.users_file)
        if username in users:
            users.pop(username)
            self._save_json(self.users_file, users)
            return True
        return False

    def get_vehicles(self) -> Dict[str, Dict[str, Any]]:
        return self._load_json(self.vehicles_file)

    def add_vehicle(self, plate: str, owner: Optional[str] = None) -> bool:
        vehicles = self._load_json(self.vehicles_file)
        if plate in vehicles:
            return False
        vehicles[plate] = {"owner": owner or ""}
        self._save_json(self.vehicles_file, vehicles)
        return True

    def update_vehicle(self, plate: str, owner: Optional[str] = None) -> bool:
        vehicles = self._load_json(self.vehicles_file)
        if plate not in vehicles:
            return False
        if owner is not None:
            vehicles[plate]["owner"] = owner
        self._save_json(self.vehicles_file, vehicles)
        return True

    def delete_vehicle(self, plate: str) -> bool:
        vehicles = self._load_json(self.vehicles_file)
        if plate in vehicles:
            vehicles.pop(plate)
            self._save_json(self.vehicles_file, vehicles)
            return True
        return False
    
    # ==================== 停车记录管理（核心：三步走 + JSON 备份） ====================
    
    def handle_vehicle(self, plate: str) -> Tuple[str, Dict[str, Any]]:
        """
        处理车辆：
        1. 判断入库/出库
        2. 更新 MySQL (如果可用) 和 JSON
        3. 生成备份 JSON 文件
        
        Returns:
            (action, info) - action: "IN" 或 "OUT", info: 记录详情
        """
        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        
        # === MySQL 模式 ===
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    # 查询是否已入库
                    cur.execute("SELECT * FROM parking_records WHERE plate=%s AND status='parked'", (plate,))
                    record = cur.fetchone()
                    
                    if record:
                        entry_time = record['entry_time']
                        entry_str = entry_time.strftime("%Y-%m-%d %H:%M:%S")
                        cost, duration_str = BillingSystem().calculate_cost(entry_str, now_str)
                        
                        cur.execute(
                            "UPDATE parking_records SET exit_time=%s, duration=%s, cost=%s, status=%s WHERE id=%s",
                            (now, duration_str, cost, 'exited', record['id'])
                        )
                        
                        info = {
                            'id': record['id'],
                            'plate': plate,
                            'entry_time': entry_str,
                            'exit_time': now_str,
                            'duration': duration_str,
                            'cost': cost,
                            'status': 'exited',
                            'action': 'OUT'
                        }
                        action = 'OUT'
                    else:
                        # 入库
                        cur.execute(
                            "INSERT INTO parking_records (plate, entry_time, status) VALUES (%s, %s, %s)",
                            (plate, now, 'parked')
                        )
                        new_id = cur.lastrowid
                        
                        info = {
                            'id': new_id,
                            'plate': plate,
                            'entry_time': now_str,
                            'exit_time': None,
                            'duration': None,
                            'cost': 0.0,
                            'status': 'parked',
                            'action': 'IN'
                        }
                        action = 'IN'
                    
                    # 保存 JSON 备份
                    self._save_backup_json(plate, action, info)
                    
                    # 同时更新本地 JSON
                    self._update_local_records(info, action)
                    
                    return action, info
            
            except Exception as e:
                print(f"[DB] MySQL 操作失败: {e}，降级到 JSON 模式")
        
        # === JSON 纯模式 ===
        records = self._load_json(self.records_file)
        
        # 查询是否已入库
        existing = None
        for r in reversed(records):
            if r['plate'] == plate and r['status'] == 'parked':
                existing = r
                break
        
        if existing:
            cost, duration_str = BillingSystem().calculate_cost(existing['entry_time'], now_str)
            
            existing['exit_time'] = now_str
            existing['duration'] = duration_str
            existing['cost'] = cost
            existing['status'] = 'exited'
            
            info = existing.copy()
            info['action'] = 'OUT'
            action = 'OUT'
        else:
            # 入库
            new_record = {
                'id': len(records) + 1,
                'plate': plate,
                'entry_time': now_str,
                'exit_time': None,
                'duration': None,
                'cost': 0.0,
                'status': 'parked'
            }
            records.append(new_record)
            
            info = new_record.copy()
            info['action'] = 'IN'
            action = 'IN'
        
        # 保存本地 JSON
        self._save_json(self.records_file, records)
        
        # 保存备份
        self._save_backup_json(plate, action, info)
        
        return action, info
    
    def _update_local_records(self, info, action):
        """同步 MySQL 更新到本地 JSON"""
        records = self._load_json(self.records_file)
        
        # 找到对应的记录并更新
        for r in records:
            if r['id'] == info['id']:
                r.update(info)
                break
        else:
            # 如果不存在则新增
            records.append({k: v for k, v in info.items() if k != 'action'})
        
        self._save_json(self.records_file, records)
    
    def _save_backup_json(self, plate: str, action: str, info: Dict):
        """生成备份 JSON 文件"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{plate}_{action}_{timestamp}.json"
            filepath = os.path.join(self.records_backup_dir, filename)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(info, f, ensure_ascii=False, indent=2)
            
            print(f"[DB] 备份文件已保存: {filepath}")
        except Exception as e:
            print(f"[DB] 备份失败: {e}")
    
    def add_record(self, plate: str, entry_time: Optional[str] = None) -> Dict[str, Any]:
        """添加入库记录"""
        action, info = self.handle_vehicle(plate)
        return info
    
    def update_record(self, plate: str, exit_time: Optional[str] = None, cost: float = 0) -> Optional[Dict[str, Any]]:
        """更新出库记录"""
        action, info = self.handle_vehicle(plate)
        if action == 'OUT':
            return info
        return None
    
    def get_all_records(self) -> List[Dict[str, Any]]:
        """获取所有记录"""
        if self.mysql_available and self.conn:
            try:
                with self.conn.cursor() as cur:
                    cur.execute("SELECT * FROM parking_records ORDER BY id DESC")
                    return cur.fetchall()
            except:
                pass
        
        return self._load_json(self.records_file)
    
    def get_parked_vehicles(self) -> List[Dict[str, Any]]:
        """获取当前停车的车辆"""
        records = self.get_all_records()
        return [r for r in records if r.get('status') == 'parked']
    
    def get_record_by_plate(self, plate: str) -> Optional[Dict[str, Any]]:
        """根据车牌查找最新的记录"""
        records = self.get_all_records()
        for record in reversed(records):
            if record['plate'] == plate:
                return record
        return None
    
    def plate_exists(self, plate: str) -> bool:
        """检查车牌是否已停车"""
        records = self.get_all_records()
        for record in records:
            if record['plate'] == plate and record.get('status') == 'parked':
                return True
        return False
    
    # ==================== 统计与报表 ====================
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取停车场统计信息"""
        records = self.get_all_records()
        parked = [r for r in records if r.get('status') == 'parked']
        exited = [r for r in records if r.get('status') == 'exited']
        
        total_cost = sum(float(r.get('cost', 0)) for r in exited if r.get('cost'))
        
        return {
            'total_vehicles': len(records),
            'parked_count': len(parked),
            'exited_count': len(exited),
            'total_cost': total_cost
        }
    
    def get_monthly_report(self, month: str = None) -> Dict[str, Any]:
        """获取月度报表"""
        if month is None:
            month = datetime.now().strftime("%Y-%m")
        
        records = self.get_all_records()
        month_records = [r for r in records if r.get('exit_time') and str(r['exit_time']).startswith(month)]
        
        return {
            'month': month,
            'total_vehicles': len(month_records),
            'total_cost': sum(float(r.get('cost', 0)) for r in month_records),
            'records': month_records
        }
